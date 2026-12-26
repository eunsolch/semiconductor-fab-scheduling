"""Dispatching rules: whenever a machine is free, which waiting lots does it take?

All rules share the same frame, so that they differ only in how they rank lots:

1. Urgent lots first (or every class of weight, if ``by_weight`` is set).
2. On machines with setups, lots that need no setup come first, until another lot has waited longer than ``setup_patience``.
3. A batch machine fills a batch for each family, in the order of the rule. Of the batches that may start, a full one goes before one
   that is not full, and then the rank of the best lot decides. A batch that is not full waits until its oldest lot has waited
   ``batch_patience`` minutes, but not if it holds an urgent lot, not if no other lot can join it any more, and not longer than until
   the last minute at which it still fits before the next maintenance.
4. The rule itself. Ties are broken by arrival at the machine, release, and name.

A lot is not started if the run would not end before the next maintenance. ``RuleSettings`` are chosen on pilot seeds.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from .model import Factory, Machine
from .simulator import PLANNED, WAITING, Decision, LotView, Observation, Start


@dataclass(frozen=True)
class RuleSettings:
    setup_patience: int = 0  # 0: setups play no role
    batch_patience: int = 0  # 0: start at once, however small the batch is
    by_weight: bool = False
    look_ahead: float = 2.0  # ATC: k
    flow_factor: float = 1.5  # ATC: expected time in the factory / work that is left


def remaining_minutes(factory: Factory, view: LotView) -> int:
    """Pure processing time of this step and all later ones."""
    return sum(s.minutes for s in factory.routes[view.lot.product][view.step :])


def fifo(now: Observation, view: LotView, settings: RuleSettings) -> float:
    """First in, first out: arrival at the queue of this step."""
    return view.since


def spt(now: Observation, view: LotView, settings: RuleSettings) -> float:
    """Shortest processing time of the next step."""
    return now.factory.routes[view.lot.product][view.step].minutes


def edd(now: Observation, view: LotView, settings: RuleSettings) -> float:
    """Earliest due date."""
    return view.lot.due


def cr(now: Observation, view: LotView, settings: RuleSettings) -> float:
    """Critical ratio: time until the due date / remaining processing time. The smallest goes first.

    For late lots the second form of Rose (2002) is used, so that more lateness and more remaining work both make a lot more urgent.
    """
    work, slack = 1 + remaining_minutes(now.factory, view), view.lot.due - now.now
    return (1 + slack) / work if slack > 0 else 1 / ((1 - slack) * work) - 1  # - 1 puts every late lot before every other one


def atc(now: Observation, view: LotView, settings: RuleSettings) -> float:
    """Apparent tardiness cost (Vepsalainen and Morton): weight / minutes, reduced for lots with time to spare. The largest goes first."""
    route = now.factory.routes[view.lot.product]
    minutes = route[view.step].minutes
    later = settings.flow_factor * sum(s.minutes for s in route[view.step + 1 :])
    slack = max(0.0, view.lot.due - now.now - minutes - later)
    average = sum(s.minutes for s in route) / len(route)
    return -(math.log(view.lot.weight / minutes) - slack / (settings.look_ahead * average))


RULES: dict[str, Callable[[Observation, LotView, RuleSettings], float]] = {"FIFO": fifo, "SPT": spt, "EDD": edd, "CR": cr, "ATC": atc}


class RulePolicy:
    def __init__(self, rule: str, settings: RuleSettings | None = None):
        self.name, self.rank, self.settings = rule, RULES[rule], settings or RuleSettings()
        self._factory: Factory | None = None
        self._order: list[Machine] = []

    def _machines(self, factory: Factory) -> list[Machine]:
        """Machines that can do fewer kinds of steps choose first, so that the flexible ones stay free for the others."""
        if factory is not self._factory:
            kinds = {m.name: sum(m.name in s.machines for route in factory.routes.values() for s in route) for m in factory.machines}
            self._factory, self._order = factory, sorted(factory.machines, key=lambda m: (kinds[m.name], m.name))
        return self._order

    def _key(self, now: Observation, view: LotView) -> tuple:
        lot = view.lot
        return (-lot.weight if self.settings.by_weight else -lot.urgent, self.rank(now, view, self.settings), view.since, lot.release, lot.name)

    def decide(self, now: Observation) -> Decision:
        factory, routes = now.factory, now.factory.routes
        waiting = {name: view for name, view in now.lots.items() if view.state == WAITING}
        keys = {name: self._key(now, view) for name, view in waiting.items()}
        starts, wake = [], []
        for machine in self._machines(factory):
            if not now.machines[machine.name].idle:
                continue
            setup = now.machines[machine.name].setup
            able = []
            for name, view in waiting.items():
                step = routes[view.lot.product][view.step]
                if machine.name in step.machines:
                    change = factory.setup_minutes(setup, step.setup)
                    if now.fits(machine.name, change + step.minutes):
                        able.append((name, view, step, change))
            if not able:
                continue
            if machine.batch == 1:
                patient = self.settings.setup_patience

                def order(entry, patient=patient):
                    name, view, _, change = entry
                    key = keys[name]
                    return (key[0], bool(change) and now.now - view.since < patient, *key[1:])

                name, view, _, _ = min(able, key=order)
                starts.append(Start(machine.name, ((name, view.step),)))
                del waiting[name]
                continue
            families: dict[str, list] = {}
            for entry in sorted(able, key=lambda e: keys[e[0]]):
                families.setdefault(entry[2].family, []).append(entry)
            ready = []
            for family, entries in families.items():
                batch = entries[: machine.batch]
                oldest, minutes = min(view.since for _, view, _, _ in entries), entries[0][2].minutes
                if len(batch) == machine.batch or any(v.lot.urgent for _, v, _, _ in batch) or now.now - oldest >= self.settings.batch_patience or not now.fits(machine.name, minutes + 1) or not self._more_can_come(now, family):
                    ready.append((keys[batch[0][0]][0], len(batch) < machine.batch, keys[batch[0][0]], batch))
                else:
                    wake.append(min(oldest + self.settings.batch_patience, now.coming.get(machine.name, 10**9) - minutes))
            if ready:
                batch = min(ready, key=lambda r: r[:3])[3]
                starts.append(Start(machine.name, tuple((name, view.step) for name, view, _, _ in batch)))
                for name, *_ in batch:
                    del waiting[name]
        return Decision(tuple(starts), min(wake, default=None))

    @staticmethod
    def _more_can_come(now: Observation, family: str) -> bool:
        """Is there a known lot on its way to this family? The present step of a lot does not count: it waits already, or runs."""
        for view in now.lots.values():
            if any(s.family == family for s in now.factory.routes[view.lot.product][view.step + (view.state != PLANNED) :]):
                return True
        return False
