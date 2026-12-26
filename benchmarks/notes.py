"""Small calculations behind some sentences in docs/results/README.md. Only rules, no solver.

    python -m benchmarks.notes     # some seconds
"""
from __future__ import annotations

from dataclasses import replace

from fab_scheduling.experiments import chosen
from fab_scheduling.metrics import measure
from fab_scheduling.model import Scenario
from fab_scheduling.rescheduling import disclosed
from fab_scheduling.rules import RULES, RulePolicy, RuleSettings
from fab_scheduling.scenarios import FACTORIES, Case, make
from fab_scheduling.simulator import simulate

from .matrix import MAIN, OTHER_SEEDS, REFERENCE_SEEDS, SEEDS


def _late(scenario: Scenario, rule: str, settings: RuleSettings, seen: Scenario | None = None, part: str = "") -> int:
    metrics = measure(scenario, simulate(seen or scenario, RulePolicy(rule, settings)))
    return (metrics[part] if part else metrics)["weighted_tardiness"]


def breakdowns_as_maintenance() -> dict[str, list[float]]:
    """How the weighted tardiness of each rule changes if breakdowns are known and no run may be interrupted by one, as in full-knowledge."""
    found = {}
    for factory in FACTORIES:
        settings, problems = chosen(factory, "breakdowns").rules, [make(Case(factory, "breakdowns", MAIN, seed)) for seed in range(1, REFERENCE_SEEDS + 1)]
        found[factory] = [sum(_late(p, rule, settings[rule], disclosed(p)) for p in problems) / sum(_late(p, rule, settings[rule]) for p in problems) - 1 for rule in RULES]
    return found


def first_breakdown(lots: int = 20) -> dict:
    """The problems that were left out: how much of a small Mini-Fab problem is left at its first breakdown."""
    hours, day, then, same = [], [], [], []
    for kind in ("breakdowns", "combined"):
        problems = [make(Case("mini-fab", kind, lots, seed)) for seed in range(1, SEEDS[lots] + 1)]
        first = [min(b.start for b in p.breakdowns) for p in problems]
        hours += [minute / 60 for minute in first]
        assert all(max(lot.release for lot in p.lots) < minute for p, minute in zip(problems, first))
        for rule, settings in chosen("mini-fab", kind).rules.items():
            left = {"day": 0.0, "then": 0.0, "same": 0}
            for p, minute in zip(problems, first):
                ends = {}
                for run in simulate(p, RulePolicy(rule, settings)).runs:
                    ends |= {name: run.end for name, _ in run.tasks}
                left["day"] += sum(e > 1440 for e in ends.values()) / len(ends) / len(problems)
                left["then"] += sum(e > minute for e in ends.values()) / len(ends) / len(problems)
                left["same"] += _late(p, rule, settings) == _late(replace(p, breakdowns=()), rule, settings)
            day.append(left["day"])
            then.append(left["then"])
            same.append(left["same"])
    return {"hours": sum(hours) / len(hours), "left after a day": day, "left at the first breakdown": then, "same result": same, "problems": SEEDS[lots]}


def settings_of_normal() -> list[float]:
    """How the weighted tardiness of the ordinary lots changes if ATC keeps the settings of "normal" in the scenarios with surprises."""
    found = []
    for factory in FACTORIES:
        for kind in ("breakdowns", "urgent", "combined"):
            problems = [make(Case(factory, kind, MAIN, seed)) for seed in range(1, SEEDS[MAIN] + 1)]
            other, usual = (sum(_late(p, "ATC", chosen(factory, k).rules["ATC"], part="ordinary") for p in problems) for k in ("normal", kind))
            found.append(other / usual - 1)
    return found


def impossible_due_dates() -> tuple[int, int]:
    """With due dates 20% earlier: ordinary lots of the synthetic fab that would be late even if they never waited, and all of them."""
    lots = [(p.factory, lot) for p in (make(Case("synthetic", "combined", MAIN, seed, tightness=0.8)) for seed in range(1, OTHER_SEEDS + 1)) for lot in p.lots if not lot.urgent]
    return sum(lot.due < lot.release + sum(s.minutes for s in factory.routes[lot.product][lot.first_step :]) for factory, lot in lots), len(lots)


if __name__ == "__main__":
    for calculate in (breakdowns_as_maintenance, first_breakdown, settings_of_normal, impossible_due_dates):
        print(calculate.__name__, calculate())
