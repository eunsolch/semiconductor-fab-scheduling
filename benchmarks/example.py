"""Records one plan before and after a breakdown, for the figure.

    python -m benchmarks.example --out docs/results     # some minutes

The problem is fixed in ``figures.SHOWN``: the Mini-Fab, scenario "combined". It is the first breakdown inside the observed window at
which at least one machine of the same group goes on.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from fab_scheduling.experiments import DYNAMIC, chosen
from fab_scheduling.rescheduling import PlanningPolicy, Solver
from fab_scheduling.scenarios import Case, make
from fab_scheduling.simulator import SimulationError, Simulator

from .figures import SHOWN
from .matrix import MAIN


class _Enough(SimulationError):
    pass


def record(factory: str = "mini-fab", kind: str = "combined") -> dict:
    seed = SHOWN[factory]
    scenario, settings, found = make(Case(factory, kind, MAIN, seed)), chosen(factory, kind), {}

    def rows(plan) -> list[dict]:
        route = {lot.name: scenario.factory.routes[lot.product] for lot in scenario.lots}
        return [{"machine": m, "tasks": [list(t) for t in r.tasks], "start": r.start, "minutes": route[r.tasks[0][0]][r.tasks[0][1]].minutes} for m, runs in plan.items() for r in runs]

    class Watch(PlanningPolicy):
        def plan(self, now, reason, old=None):
            new = super().plan(now, reason, old)
            broken = next((e.subject for e in now.news if e.kind == "breakdown"), None)
            if reason == "breakdown" and old and any(m.group == scenario.factory.machine(broken).group and m.name != broken and not now.machines[m.name].broken for m in scenario.factory.machines):
                found.update({"seed": seed, "now": now.now, "machine": broken, "expected": scenario.factory.expected_repair[broken], "machines": [m.name for m in scenario.factory.machines], "maintenance": [[w.start, w.end, w.machine] for w in scenario.maintenance if now.now - 1440 < w.start < now.now + 2880],
                              "before": rows(old), "after": rows(new), "chosen": self.log[-1].chosen})
                raise _Enough
            return new

    with Solver() as solver:
        try:
            Simulator(scenario, Watch(DYNAMIC, settings.policies(), settings.plan(), solver)).run()
        except _Enough:
            return found
    raise SystemExit("there is no such breakdown in this problem")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    (parser.parse_args().out / "example.json").write_text(json.dumps(record()) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
