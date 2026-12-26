"""Problems at any size, made from a seed. Nothing here is data of a real factory.

Two factories: the adaptation of Intel's Mini-Fab (minifab.py), and an invented fab with six equipment groups and 14 machines. Six
kinds of scenario for each. Lots, breakdowns and urgent orders have random numbers of their own, so that "breakdowns", "urgent" and
"combined" contain exactly the lots of "normal" with the same seed, and every policy meets exactly the same events.
"""
from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, replace

from . import minifab
from .minifab import DAY
from .model import RESUME, Breakdown, Factory, Lot, Machine, Scenario, Step, Window

KINDS = ("normal", "busy", "bottleneck", "breakdowns", "urgent", "combined")
FACTORIES = ("mini-fab", "synthetic")
WEIGHTS = ((0.6, 1), (0.9, 2), (1.0, 4))  # 60% of the lots, 30%, 10%
URGENT_WEIGHT, URGENT_SHARE, URGENT_FLOW = 10, 0.08, (1.2, 1.5)
INSIDE = {"mini-fab": 12, "synthetic": 18}  # lots that are in the factory at minute 0, but at most half of all
LOAD = {"normal": 0.80, "busy": 0.92, "bottleneck": 0.92}  # of the busiest group, with full batches and without setups
FLOW = {"mini-fab": (1.4, 3.0), "synthetic": (1.2, 2.0)}  # due date = release + factor x pure processing time


@dataclass(frozen=True)
class Case:
    """Which problem? The last five values are for sensitivity analyses."""

    factory: str
    kind: str
    lots: int
    seed: int
    load: float | None = None
    tightness: float = 1.0  # below 1: earlier due dates
    interruption: str = RESUME
    trouble: float = 1.0  # above 1: more breakdowns
    spread: float = 0.0  # 0.1: real processing times differ by up to 10% from the planned ones, and nobody knows

    @property
    def name(self) -> str:
        extra = "".join(f"-{key}{value}" for key, value, usual in (("load", self.load, None), ("due", self.tightness, 1.0), ("", self.interruption, RESUME), ("trouble", self.trouble, 1.0), ("spread", self.spread, 0.0)) if value != usual)
        return f"{self.factory}-{self.kind}-{self.lots}-{self.seed}{extra}"


class Numbers:
    """Random numbers for one purpose. Only ``random()`` is used, whose values are the same in every version of Python."""

    def __init__(self, *purpose):
        self._source = random.Random("/".join(map(str, purpose)))

    def uniform(self, low: float, high: float) -> float:
        return low + (high - low) * self._source.random()

    def whole(self, low: int, high: int) -> int:
        return low + int(self._source.random() * (high - low + 1))

    def exponential(self, mean: float) -> float:
        return -mean * math.log(1 - self._source.random())

    def one_of(self, shares) -> object:
        """``shares`` are pairs (cumulated share, value)."""
        value = self._source.random()
        return next(v for share, v in shares if value < share)


# --- The invented fab -----------------------------------------------------------------------

GROUPS = {"cleaning": ("CL1", "CL2"), "deposition": ("DE1", "DE2"), "thermal": ("TH1", "TH2"), "lithography": ("LI1", "LI2", "LI3"), "etching": ("ET1", "ET2", "ET3"), "inspection": ("IN1", "IN2")}
MIX = {"logic": 0.40, "memory": 0.35, "sensor": 0.25}
# For each layer: the step that makes the film, and whether the layer is critical. Critical layers need the better machines.
LAYERS = {"logic": (("oxide", False), ("metal", True), ("metal", True)), "memory": (("oxide", False), ("nitride", True), ("metal", False)), "sensor": (("nitride", False), ("metal", True))}
FILM = {"oxide": 180, "nitride": 210, "metal": 60}
RETICLE, PRODUCT = 8, 14  # setups in lithography: another layer of the same product, another product
SYNTHETIC_FAILURE, SYNTHETIC_REPAIR = 2880, 120  # mean minutes between breakdowns, and of a repair


def synthetic_factory(lithography: float = 1.0) -> Factory:
    """Every layer: cleaning, film (deposition or furnace), lithography, etching, inspection."""
    def route(product: str) -> tuple[Step, ...]:
        steps = []
        for number, (film, critical) in enumerate(LAYERS[product], 1):
            better = slice(0, 2) if critical else slice(None)
            steps += [
                Step("cleaning", 35, GROUPS["cleaning"]),
                Step("deposition", FILM[film], GROUPS["deposition"]) if film == "metal" else Step("thermal", FILM[film], GROUPS["thermal"], family=film),
                Step("lithography", round((65 if critical else 50) * lithography), GROUPS["lithography"][better], setup=f"{product}/{number}"),
                Step("etching", 60 if critical else 45, GROUPS["etching"][better]),
                Step("inspection", 25, GROUPS["inspection"])]
        return tuple(steps)

    states = [(product, number) for product in LAYERS for number in range(1, len(LAYERS[product]) + 1)]
    setups = {(f"{p}/{a}", f"{q}/{b}"): RETICLE if p == q else PRODUCT for p, a in states for q, b in states if (p, a) != (q, b)}
    machines = tuple(Machine(name, group, 3 if group == "thermal" else 1) for group, names in GROUPS.items() for name in names)
    return Factory("synthetic", machines, {p: route(p) for p in LAYERS}, setups, {m.name: SYNTHETIC_REPAIR for m in machines})


# --- Load -----------------------------------------------------------------------------------


def maintenance_plan(factory: Factory) -> dict[str, tuple[int, int, int]]:
    """For each machine: first start, repeated after, minutes."""
    if factory.name == "mini-fab":
        return minifab.MAINTENANCE
    return {m.name: (90 + i * 1320 // len(factory.machines), DAY, 60) for i, m in enumerate(factory.machines)}


def minutes_per_lot(factory: Factory, mix: Mapping[str, float]) -> dict[str, float]:
    """Work of an average lot for each group, divided by the machines of the group. Full batches, no setups."""
    machines, work = defaultdict(int), defaultdict(float)
    for m in factory.machines:
        machines[m.group] += 1
    for product, share in mix.items():
        for step in factory.routes[product]:
            work[step.group] += share * step.minutes / factory.machine(step.machines[0]).batch
    return {group: work[group] / machines[group] for group in machines}


def loads(factory: Factory, mix: Mapping[str, float], interval: float) -> dict[str, float]:
    """Share of the available time that each group needs, if one lot comes every ``interval`` minutes. Maintenance is not available time."""
    plan = maintenance_plan(factory)
    lost = {g: sum(plan[m.name][2] / plan[m.name][1] for m in factory.machines if m.group == g) / sum(m.group == g for m in factory.machines) for g in {m.group for m in factory.machines}}
    return {group: minutes / interval / (1 - lost[group]) for group, minutes in minutes_per_lot(factory, mix).items()}


# --- Scenarios ------------------------------------------------------------------------------


def _due(factory: Factory, product: str, first: int, release: int, flow: float) -> int:
    return release + round(flow * sum(s.minutes for s in factory.routes[product][first:]))


def make(case: Case) -> Scenario:
    if case.factory not in FACTORIES or case.kind not in KINDS or case.lots < 1:
        raise ValueError(f"unknown factory or kind, or no lots: {case}")
    if not all(math.isfinite(v) and v > 0 for v in (1.0 if case.load is None else case.load, case.tightness, case.trouble)):
        raise ValueError(f"load, tightness and trouble have to be above 0: {case}")
    mini = case.factory == "mini-fab"
    narrow = case.kind == "bottleneck"
    if mini:
        factory, mix = minifab.factory(), {p: n / sum(minifab.STARTS.values()) for p, n in minifab.STARTS.items()}
        if narrow:  # one implanter less, which makes the other one the bottleneck
            factory = replace(factory, machines=tuple(m for m in factory.machines if m.name != "D"), routes={p: tuple(replace(s, machines=tuple(m for m in s.machines if m != "D")) for s in route) for p, route in factory.routes.items()})
    else:
        factory, mix = synthetic_factory(1.4 if narrow else 1.0), MIX
    target = case.load or LOAD.get(case.kind, LOAD["normal"])
    interval = max(loads(factory, mix, 1.0).values()) / target
    low, high = (case.tightness * f for f in FLOW[case.factory])

    # Lots. A part of them is already in the factory, so that it does not start empty
    draw, lots = Numbers(case.seed, case.factory, "lots"), []
    shares, total = [], 0.0
    for product, share in mix.items():
        total += share
        shares.append((total if product != list(mix)[-1] else 1.0, product))
    inside = min(case.lots // 2, INSIDE[case.factory])
    for i in range(case.lots):
        product, weight, flow = draw.one_of(shares), draw.one_of(WEIGHTS), draw.uniform(low, high)
        first = draw.whole(0, len(factory.routes[product]) - 2)
        release = round((i - inside) * interval + draw.uniform(0, 0.5 * interval))
        first, release = (first, 0) if i < inside else (0, max(0, release))
        lots.append(Lot(f"L{i:03}", product, release, _due(factory, product, first, release, flow), weight, first_step=first, inside=i < inside))
    last = max(lot.release for lot in lots)
    if case.kind in ("urgent", "combined"):
        draw = Numbers(case.seed, case.factory, "urgent")
        for i in range(max(1, round(URGENT_SHARE * case.lots))):
            product, release = draw.one_of(shares), draw.whole(1, max(1, last))
            lots.append(Lot(f"U{i:03}", product, release, _due(factory, product, 0, release, draw.uniform(*URGENT_FLOW)), URGENT_WEIGHT, urgent=True))

    # Long enough for every policy: a simulation that reaches the limit has failed
    limit = 6 * last + 40 * DAY
    windows = tuple(Window(m.name, start, start + minutes) for m in factory.machines for first, every, minutes in [maintenance_plan(factory)[m.name]] for start in range(first, limit, every))
    breakdowns = []
    if case.kind in ("breakdowns", "combined"):
        for m in factory.machines:
            if mini and m.group != "implantation":
                continue
            draw, at = Numbers(case.seed, case.factory, "breakdowns", m.name), 0
            while True:
                if mini:
                    at += round(60 * draw.uniform(*minifab.FAILURE_HOURS) / case.trouble)
                    minutes = draw.whole(*minifab.REPAIR_MINUTES)
                else:
                    at += max(1, round(draw.exponential(SYNTHETIC_FAILURE / case.trouble)))
                    minutes = draw.whole(SYNTHETIC_REPAIR // 4, 7 * SYNTHETIC_REPAIR // 4)
                if at >= limit:
                    break
                breakdowns.append(Breakdown(m.name, at, minutes))
                at += minutes
    factors = {}
    if case.spread:
        draw = Numbers(case.seed, case.factory, "times")
        factors = {(lot.name, number): draw.uniform(1 - case.spread, 1 + case.spread) for lot in lots for number in range(len(factory.routes[lot.product]))}
    return Scenario(case.name, case.seed, factory, tuple(lots), windows, tuple(breakdowns), last, limit, case.interruption, factors=factors)
