"""What a factory is, what it has to make, what can go wrong, and what was done. All times are whole minutes.

Everything here is plain data. Simulator, rules, optimization and validator share these classes and nothing else, so that a
mistake in one of them cannot hide in another.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

RESUME, RESTART = "resume", "restart"
Task = tuple[str, int]  # name of a lot, and the number of the step in its route


@dataclass(frozen=True)
class Machine:
    name: str
    group: str
    batch: int = 1  # lots that it can process together


@dataclass(frozen=True)
class Step:
    """One operation of a route. ``minutes`` is the time on the machine with loading and unloading, but without setup."""

    group: str
    minutes: int
    machines: tuple[str, ...]  # the eligible ones
    family: str = ""  # on batch machines: only lots of the same family can run together
    setup: str = ""  # the state that the machine needs; "" on machines without setups


@dataclass(frozen=True)
class Lot:
    """``inside`` marks the lots that are already in the factory at the start, before the step ``first_step``."""

    name: str
    product: str
    release: int
    due: int
    weight: int = 1
    urgent: bool = False  # nobody knows of an urgent lot before its release
    first_step: int = 0
    inside: bool = False


@dataclass(frozen=True)
class Window:
    """Planned maintenance, known from the beginning."""

    machine: str
    start: int
    end: int


@dataclass(frozen=True)
class Breakdown:
    """Nobody knows of it before ``start``, and nobody knows ``minutes`` before the repair is finished."""

    machine: str
    start: int
    minutes: int


@dataclass(frozen=True)
class Factory:
    name: str
    machines: tuple[Machine, ...]
    routes: Mapping[str, tuple[Step, ...]]  # for each product
    setups: Mapping[tuple[str, str], int] = field(default_factory=dict)  # (state before, state needed) -> minutes
    expected_repair: Mapping[str, int] = field(default_factory=dict)  # machine -> mean minutes, the only thing known during a repair

    def __post_init__(self):
        known = {m.name: m for m in self.machines}
        if len(known) != len(self.machines):
            raise ValueError("two machines have the same name")
        families: dict[str, tuple] = {}
        stateful: dict[str, bool] = {}
        for product, route in self.routes.items():
            if not route:
                raise ValueError(f"product {product} has no steps")
            for i, step in enumerate(route):
                where = f"product {product}, step {i}"
                if step.minutes < 1 or not step.machines:
                    raise ValueError(f"{where}: at least one minute and one machine are needed")
                for name in step.machines:
                    if name not in known or known[name].group != step.group:
                        raise ValueError(f"{where}: {name} is not a machine of the group {step.group}")
                batching = {known[name].batch > 1 for name in step.machines}
                if len(batching) > 1 or batching != {bool(step.family)}:
                    raise ValueError(f"{where}: a family belongs to steps on batch machines, and only to them")
                if any(stateful.setdefault(name, bool(step.setup)) != bool(step.setup) for name in step.machines):
                    raise ValueError(f"{where}: a machine cannot have steps with and without a setup state")
                if step.family and step.setup:
                    raise ValueError(f"{where}: batch machines with setups are not supported")
                if step.family and families.setdefault(step.family, (step.minutes, step.machines)) != (step.minutes, step.machines):
                    raise ValueError(f"{where}: all steps of the family {step.family} need the same time and the same machines")

    def machine(self, name: str) -> Machine:
        return next(m for m in self.machines if m.name == name)

    def setup_minutes(self, before: str, needed: str) -> int:
        """A machine without a state, at the very beginning, needs no setup for its first run."""
        if not before or not needed or before == needed:
            return 0
        return self.setups[before, needed]


@dataclass(frozen=True)
class Scenario:
    """One complete problem with everything that will happen. Only the simulator and the validator may see it."""

    name: str
    seed: int
    factory: Factory
    lots: tuple[Lot, ...]
    maintenance: tuple[Window, ...] = ()
    breakdowns: tuple[Breakdown, ...] = ()
    observed: int = 0  # throughput, work in progress and utilization are measured from 0 to here
    limit: int = 10**7  # a simulation that gets here has failed
    interruption: str = RESUME
    known: bool = False  # nothing is a surprise: urgent lots are visible from the beginning
    factors: Mapping[Task, float] = field(default_factory=dict)  # hidden: real processing time of a step / planned time, 1 if missing

    def minutes(self, tasks: tuple[Task, ...], step: Step) -> int:
        """The real processing time of a run. A batch has the mean factor of its lots. Nobody knows it before the run has ended."""
        if not self.factors:
            return step.minutes
        return max(1, round(step.minutes * sum(self.factors.get(t, 1.0) for t in tasks) / len(tasks)))

    def __post_init__(self):
        if self.interruption not in (RESUME, RESTART):
            raise ValueError(f"unknown rule for interrupted runs: {self.interruption}")
        if len({lot.name for lot in self.lots}) != len(self.lots):
            raise ValueError("two lots have the same name")
        for lot in self.lots:
            if lot.product not in self.factory.routes or not 0 <= lot.first_step < len(self.factory.routes[lot.product]) or lot.release < 0 or lot.weight < 1:
                raise ValueError(f"lot {lot.name}: unknown product, or impossible first step, release or weight")
        names = {m.name for m in self.factory.machines}
        for name, spans in (("maintenance", [(w.machine, w.start, w.end) for w in self.maintenance]), ("breakdowns", [(b.machine, b.start, b.start + b.minutes) for b in self.breakdowns])):
            last: dict[str, int] = {}
            for machine, start, end in sorted(spans, key=lambda s: (s[0], s[1])):
                if machine not in names or start < 0 or end <= start or start < last.get(machine, 0):
                    raise ValueError(f"{name} of {machine} at {start}: unknown machine, empty, or overlapping")
                last[machine] = end


@dataclass(frozen=True)
class Run:
    """One use of a machine: setup, then processing of one or more lots. ``done`` is False if a breakdown destroyed the work."""

    machine: str
    tasks: tuple[Task, ...]
    start: int
    setup: int
    end: int
    done: bool = True


@dataclass(frozen=True)
class Event:
    time: int
    kind: str
    subject: str


@dataclass(frozen=True)
class Trace:
    """What really happened, in the order in which it happened."""

    runs: tuple[Run, ...]
    events: tuple[Event, ...]


def unavailable(windows: Iterable[tuple[int, int]]) -> list[tuple[int, int]]:
    """Overlapping or touching times (start, end) joined, in order."""
    joined: list[tuple[int, int]] = []
    for start, end in sorted(windows):
        if joined and start <= joined[-1][1]:
            joined[-1] = joined[-1][0], max(end, joined[-1][1])
        else:
            joined.append((start, end))
    return joined
