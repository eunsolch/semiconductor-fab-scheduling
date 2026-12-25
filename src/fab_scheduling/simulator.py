"""Discrete-event simulation of a fab. The simulator owns the truth; a policy sees an observation and answers with starts.

Events at the same minute are handled in a fixed order: finished runs, machines that come back, machines that stop, new lots,
wake-up calls. Only then the policy decides, once, with everything that happened. A run that ends at the minute of a breakdown is
finished. The simulator keeps no planned starts, so a plan that is out of date cannot start anything.

A stop (breakdown or maintenance) during a run: work stands still, the lots stay in the machine, and it continues afterwards. With
``RESTART``, a breakdown destroys the work of the run, and its lots wait again for the same step on any eligible machine. A setup
counts as done as soon as its run has started. No lot is ever lost.

If a scenario has hidden factors, a run takes longer or shorter than planned. The observation always shows the planned end.
"""
from __future__ import annotations

import heapq
from collections.abc import Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import NamedTuple, Protocol

from .model import RESTART, Event, Factory, Lot, Run, Scenario, Task, Trace, Window, unavailable

WAITING, RUNNING, PLANNED = "waiting", "running", "planned"
FINISHED, BACK, STOP, RELEASE, WAKE = range(5)  # the order of events at the same minute


class SimulationError(RuntimeError):
    """The simulation cannot go on: an impossible decision, no more events, or the time limit."""


@dataclass(frozen=True)
class LotView:
    lot: Lot
    step: int  # the one that it waits for, or that is running
    state: str
    since: int  # when it arrived at this step; for planned lots their release


@dataclass(frozen=True)
class MachineView:
    """``until`` is the expected end of the present run or stop, and the present minute for a machine that can start."""

    idle: bool
    until: int
    setup: str
    tasks: tuple[Task, ...] = ()
    broken: bool = False


@dataclass(frozen=True)
class Observation:
    """Everything that is known now. Breakdowns and urgent lots of the future are not part of it, and neither is the end of a repair."""

    now: int
    factory: Factory
    maintenance: tuple[Window, ...]  # the whole calendar
    machines: Mapping[str, MachineView]
    lots: Mapping[str, LotView]  # without finished ones, and without urgent lots that nobody knows of yet
    news: tuple[Event, ...]  # since the last decision
    coming: Mapping[str, int]  # when the next maintenance of each machine starts, if there is one

    def fits(self, machine: str, minutes: int) -> bool:
        """Would a run of this length end before the next maintenance?"""
        return machine not in self.coming or self.now + minutes <= self.coming[machine]


class Start(NamedTuple):
    machine: str
    tasks: tuple[Task, ...]


@dataclass(frozen=True)
class Decision:
    starts: tuple[Start, ...] = ()
    wake: int | None = None  # ask again at this minute, even if nothing happens


class Policy(Protocol):
    name: str

    def decide(self, now: Observation) -> Decision: ...


@dataclass
class _Unit:
    """The real state of one machine."""

    name: str
    setup: str = ""
    tasks: tuple[Task, ...] = ()
    started: int = 0
    setup_minutes: int = 0
    left: int = 0  # work that is still to do
    hidden: int = 0  # real minus planned work of this run, which nobody knows
    since: int = 0  # working since; only if nothing stops it
    maintained: bool = False
    broken_since: int | None = None
    back: int = 0  # only for a projection: the machine is unavailable until then
    token: int = 0  # an event with another number is out of date

    @property
    def stopped(self) -> bool:
        return self.maintained or self.broken_since is not None or self.back > 0


def end_of_work(start: int, minutes: int, stops: list[tuple[int, int]]) -> int:
    """When the work is done, if it stands still during the stops (joined and in order)."""
    now = start
    for a, b in stops:
        if b <= now:
            continue
        if now + minutes <= a:
            return now + minutes
        minutes -= max(0, a - now)
        now = b
    return now + minutes


class Simulator:
    """One simulation. With ``begin``, it starts from an observation instead of an empty factory: a projection into the future."""

    def __init__(self, scenario: Scenario, policy: Policy, begin: Observation | None = None):
        self.scenario, self.policy, self.factory = scenario, policy, scenario.factory
        self.now = begin.now if begin else 0
        self.units = {m.name: _Unit(m.name) for m in self.factory.machines}
        self.lots: dict[str, LotView] = {}
        self.unknown = {lot.name: lot for lot in scenario.lots if lot.urgent and lot.release > self.now} if not begin and not scenario.known else {}
        self.runs: list[Run] = []
        self.events: list[Event] = []
        self._told = 0
        self._heap: list[tuple[int, int, int, str, str, int]] = []
        self._count = 0
        # The expected end of a run that is taken over already contains the maintenance before it
        contained = {name: view.until for name, view in begin.machines.items() if view.tasks} if begin else {}
        maintenance = [w for w in scenario.maintenance if w.end > self.now and w.start >= contained.get(w.machine, 0)]
        self.windows: dict[str, list[tuple[int, int]]] = {m.name: [] for m in self.factory.machines}  # without those that are over
        for w in sorted(maintenance, key=lambda w: w.start):
            self.windows[w.machine].append((w.start, w.end))
        for windows in self.windows.values():
            windows.reverse()  # the next one is at the end
        self.left = len(scenario.lots)
        for lot in scenario.lots:
            if begin and lot.name in begin.lots and begin.lots[lot.name].state != PLANNED:
                self.lots[lot.name] = begin.lots[lot.name]
                continue
            if lot.name not in self.unknown:
                self.lots[lot.name] = LotView(lot, lot.first_step, PLANNED, lot.release)
            self._push(max(lot.release, self.now), RELEASE, "release", lot.name)
        for w in maintenance:
            if w.start >= self.now:
                self._push(w.start, STOP, "maintenance", w.machine)
                self._push(w.end, BACK, "maintained", w.machine)
        for b in scenario.breakdowns:
            self._push(b.start, STOP, "breakdown", b.machine)
            self._push(b.start + b.minutes, BACK, "repaired", b.machine)
        if begin:
            self._push(self.now, WAKE, "wake")  # the first decision is due now, not at the next event
        for name, view in (begin.machines.items() if begin else ()):
            unit = self.units[name]
            unit.setup = view.setup
            if view.tasks:  # its expected end already contains every stop that is known
                unit.tasks, unit.started, unit.left, unit.since = view.tasks, self.now, view.until - self.now, self.now
                self._push(view.until, FINISHED, "finish", name, unit.token)
            elif not view.idle:
                unit.back = view.until
                self._push(view.until, BACK, "back", name)

    def _push(self, time: int, rank: int, kind: str, subject: str = "", token: int = 0) -> None:
        self._count += 1
        heapq.heappush(self._heap, (time, rank, self._count, kind, subject, token))

    def _note(self, kind: str, subject: str) -> None:
        self.events.append(Event(self.now, kind, subject))

    # --- What happens ---------------------------------------------------------------------

    def _release(self, name: str) -> None:
        surprise = name in self.unknown
        lot = self.unknown.pop(name) if surprise else self.lots[name].lot
        self.lots[name] = LotView(lot, lot.first_step if name not in self.lots else self.lots[name].step, WAITING, self.now)
        self._note("urgent" if surprise else "release", name)

    def _finish(self, unit: _Unit) -> None:
        self.runs.append(Run(unit.name, unit.tasks, unit.started, unit.setup_minutes, self.now))
        for name, step in unit.tasks:
            view = self.lots[name]
            if step + 1 == len(self.factory.routes[view.lot.product]):
                del self.lots[name]
                self.left -= 1
                self._note("complete", name)
            else:
                self.lots[name] = LotView(view.lot, step + 1, WAITING, self.now)
        unit.tasks = ()
        unit.token += 1
        self._note("finish", unit.name)

    def _pause(self, unit: _Unit) -> None:
        unit.left -= self.now - unit.since
        unit.token += 1

    def _continue(self, unit: _Unit) -> None:
        unit.since = self.now
        self._push(self.now + unit.left, FINISHED, "finish", unit.name, unit.token)

    def _stop(self, unit: _Unit, kind: str) -> None:
        if unit.tasks and not unit.stopped:
            self._pause(unit)
        if kind == "maintenance":
            unit.maintained = True
        else:
            unit.broken_since = self.now
            if unit.tasks and self.scenario.interruption == RESTART:
                self.runs.append(Run(unit.name, unit.tasks, unit.started, unit.setup_minutes, self.now, done=False))
                for name, step in unit.tasks:
                    self.lots[name] = LotView(self.lots[name].lot, step, WAITING, self.now)
                unit.tasks = ()
                self._note("destroyed", unit.name)
        self._note(kind, unit.name)

    def _back(self, unit: _Unit, kind: str) -> None:
        if kind == "maintained":
            unit.maintained = False
        elif kind == "repaired":
            unit.broken_since = None
        else:
            unit.back = 0
        self._note(kind, unit.name)
        if unit.tasks and not unit.stopped:
            self._continue(unit)

    # --- What the policy sees and does ----------------------------------------------------

    def _view(self, unit: _Unit) -> MachineView:
        if not unit.tasks and not unit.stopped:
            return MachineView(True, self.now, unit.setup)
        if unit.tasks and not unit.stopped:  # it was only started because it ends before the next maintenance, unless a breakdown came
            until = self.now + max(1, unit.left - unit.hidden - (self.now - unit.since))
            if not self.windows[unit.name] or until <= self.windows[unit.name][-1][0]:
                return MachineView(False, until, unit.setup, unit.tasks)
        stops = self.windows[unit.name][::-1][:20]  # no run or repair lasts longer than that
        if unit.broken_since is not None:  # only the mean is known, and a repair that takes longer is expected to need another quarter
            mean = self.factory.expected_repair[unit.name]
            stops.append((self.now, self.now + max(mean - (self.now - unit.broken_since), -(-mean // 4))))
        if unit.back:
            stops.append((self.now, unit.back))
        stops = unavailable(stops)
        if unit.tasks:
            left = max(1, unit.left - unit.hidden - (0 if unit.stopped else self.now - unit.since))
            return MachineView(False, end_of_work(self.now, left, stops), unit.setup, unit.tasks, unit.broken_since is not None)
        return MachineView(False, stops[0][1], unit.setup, (), unit.broken_since is not None)

    def observe(self) -> Observation:
        news, self._told = tuple(self.events[self._told :]), len(self.events)
        coming = {}
        for name, windows in self.windows.items():
            while windows and windows[-1][1] <= self.now:
                windows.pop()
            following = next((a for a, _ in reversed(windows[-2:]) if a >= self.now), None)
            if following is not None:
                coming[name] = following
        return Observation(self.now, self.factory, self.scenario.maintenance, MappingProxyType({n: self._view(u) for n, u in self.units.items()}), MappingProxyType(dict(self.lots)), news, coming)

    def _start(self, start: Start, now: Observation) -> None:
        def refuse(reason: str):
            raise SimulationError(f"{self.policy.name} at {self.now}: {start.machine} cannot start {start.tasks}: {reason}")

        unit = self.units.get(start.machine)
        if unit is None or unit.tasks or unit.stopped:
            refuse("the machine is not idle")
        steps = []
        for name, step in start.tasks:
            view = self.lots.get(name)
            if view is None or view.state != WAITING or view.step != step:
                refuse(f"{name} does not wait for step {step}")
            steps.append(self.factory.routes[view.lot.product][step])
            if start.machine not in steps[-1].machines:
                refuse(f"it is not eligible for step {step} of {name}")
        if not steps or len(steps) > self.factory.machine(start.machine).batch or len({n for n, _ in start.tasks}) < len(steps) or len({s.family for s in steps}) > 1:
            refuse("not a possible batch")
        unit.setup_minutes = self.factory.setup_minutes(unit.setup, steps[0].setup)
        work = unit.setup_minutes + steps[0].minutes
        if not now.fits(start.machine, work):
            refuse("it would run into the maintenance")
        unit.setup, unit.tasks, unit.started = steps[0].setup or unit.setup, tuple(start.tasks), self.now
        unit.left = unit.setup_minutes + self.scenario.minutes(unit.tasks, steps[0])
        unit.hidden = unit.left - work
        for name, _ in start.tasks:
            self.lots[name] = replace(self.lots[name], state=RUNNING)
        self._note("start", start.machine)
        self._continue(unit)

    def run(self) -> Trace:
        while self.left:
            if not self._heap:
                raise SimulationError(f"{self.policy.name} at {self.now}: nothing will happen any more, but {self.left} lots are not finished")
            self.now = self._heap[0][0]
            if self.now > self.scenario.limit:
                raise SimulationError(f"{self.policy.name}: {self.left} lots are not finished at the time limit of {self.scenario.limit}")
            changed = False
            while self._heap and self._heap[0][0] == self.now:
                _, rank, _, kind, subject, token = heapq.heappop(self._heap)
                if rank == FINISHED:
                    if token != self.units[subject].token:
                        continue
                    self._finish(self.units[subject])
                elif rank == BACK:
                    self._back(self.units[subject], kind)
                elif rank == STOP:
                    self._stop(self.units[subject], kind)
                elif rank == RELEASE:
                    self._release(subject)
                changed = True
            if changed and self.left:
                seen = self.observe()
                decision = self.policy.decide(seen)
                for start in decision.starts:
                    self._start(start, seen)
                if decision.wake is not None and decision.wake > self.now:
                    self._push(decision.wake, WAKE, "wake")
        return Trace(tuple(self.runs), tuple(self.events))


def simulate(scenario: Scenario, policy: Policy) -> Trace:
    return Simulator(scenario, policy).run()


def project(now: Observation, policy: Policy, limit: int = 10**7) -> Trace:
    """What the policy would do from now on, if nothing unexpected happened any more. Uses only what the observation contains."""
    lots = tuple(replace(v.lot, first_step=v.step) for v in now.lots.values())
    future = Scenario("projection", 0, now.factory, lots, now.maintenance, limit=limit)
    return Simulator(future, policy, begin=now).run()
