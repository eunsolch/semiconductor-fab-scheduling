"""How long does the solver need, and how good are its answers, by the size of the problem?

    python -m benchmarks.timing --out artifacts/timing.json     # about half an hour; mains power, and no other programs

The problems are planning problems of the pilot seeds at minute 0, cut to a number of operations. One after the other, each is solved
with one worker (as in the experiments, with several limits of work), with one worker but without the search in neighbourhoods of this
project, and with eight workers for the time of "work 2". Only here time is a result, so only here the computer has to be quiet.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from fab_scheduling import machine
from fab_scheduling.cpsat import Limits, Problem
from fab_scheduling.experiments import chosen
from fab_scheduling.rescheduling import Solver, problem_of, results, value_of
from fab_scheduling.scenarios import FACTORIES, Case, make
from fab_scheduling.simulator import Observation, SimulationError, Simulator, project

SIZES, SEEDS = (10, 25, 50, 100, 200, 400), (1000, 1001, 1002)
SETTINGS = ("work 0.5", "work 2", "work 8", "CP-SAT alone, work 2", "eight workers")
KIND, LOTS = "busy", 100


def limits_of(setting: str, seconds: float = 1.0) -> Limits:
    """``seconds`` counts only for eight workers, whose work cannot be repeated exactly."""
    if setting == "eight workers":
        return Limits(work=10**6, seconds=max(1.0, seconds), workers=8)
    work = float(setting.split()[-1])
    return Limits(work=work, complete=1.0) if "alone" in setting else Limits(work=work)


class _Stop:
    """Keeps the first observation and ends the simulation."""

    name = "stop"

    def decide(self, now: Observation):
        self.seen = now
        raise SimulationError("enough")


def first_problem(factory: str, seed: int, operations: int) -> tuple[Problem, int]:
    """The planning problem at minute 0 with the value of the best rule."""
    stop, settings = _Stop(), chosen(factory, KIND)
    try:
        Simulator(make(Case(factory, KIND, LOTS, seed)), stop).run()
    except SimulationError:
        pass
    now, lots = stop.seen, [v.lot for v in stop.seen.lots.values()]
    reference = min((project(now, rule) for rule in settings.policies()), key=lambda t: results(lots, t, now.factory))
    problem = problem_of(now, reference, 10**6, operations)
    return problem, value_of(problem, reference)


def measure(out: Path, wait: float = 5.0) -> None:
    if machine.on_mains() is False:
        sys.exit("connect the computer to mains power first")
    found = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": machine.commit(), "environment": machine.environment(), "kind": KIND, "rows": []}
    with Solver() as solver:
        solver(first_problem("mini-fab", SEEDS[0], 10)[0], Limits(work=0.1))  # loads the library, not recorded
        for operations in SIZES:
            for factory in FACTORIES:
                for seed in SEEDS:
                    problem, rule = first_problem(factory, seed, operations)
                    seconds = {}
                    for setting in SETTINGS:
                        limit = limits_of(setting, seconds.get("work 2", 1.0))
                        time.sleep(wait)
                        heat = machine.thermal_state()
                        answer = solver(problem, limit)
                        seconds[setting] = answer.seconds
                        found["rows"].append({"factory": factory, "seed": seed, "operations": problem.operations, "asked": operations, "setting": setting, "rule": rule, "value": answer.value, "bound": answer.bound,
                                              "gap": answer.gap, "status": answer.status, "seconds": round(answer.seconds, 3), "work": round(answer.work, 3), "steps": answer.steps, "fault": answer.fault, "thermal": heat, "memory_mb": round(machine.memory_of(solver._process.pid))})
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")
                    print(f"{operations} {factory} {seed}: " + ", ".join(f"{r['value']} in {r['seconds']:.1f} s" for r in found["rows"][-len(SETTINGS):]), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True)
    measure(parser.parse_args().out)


if __name__ == "__main__":
    main()
