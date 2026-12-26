"""Which experiments there are. docs/protocol.md explains why.

    python -m benchmarks.matrix planning --out artifacts/planning.jsonl     # pilot: settings of the optimization
    python -m benchmarks.matrix spread --out artifacts/spread.jsonl         # pilot: how much the differences vary
    python -m benchmarks.matrix final --out artifacts/final.jsonl           # the published results
    python -m benchmarks.matrix sensitivity --out artifacts/sensitivity.jsonl
    python -m benchmarks.matrix follow-up --out artifacts/follow-up.jsonl   # a question that came from the results

The same command continues after an interruption. ``--list`` only counts the jobs.
"""
from __future__ import annotations

import argparse
import itertools
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from fab_scheduling.experiments import DYNAMIC, LOOK_AHEAD, ORDER, PRIORITY, REFERENCE, Job, chosen, run
from fab_scheduling.model import RESTART
from fab_scheduling.rules import RULES
from fab_scheduling.scenarios import FACTORIES, KINDS, Case

CALM = ("normal", "busy", "bottleneck")  # nothing unexpected: the fixed plan, the dynamic one and full knowledge are the same
SIZES, MAIN = (20, 50, 100), 50
SEEDS = {20: 20, 50: 20, 100: 10}
REFERENCE_SEEDS = 10  # full knowledge, only for the main size
LARGE = ("normal", "combined")  # the scenarios with 100 lots
HIDDEN_SEEDS, OTHER_SEEDS = 10, 5  # of the sensitivity analysis
FOLLOW_UP_SEEDS = range(21, 31)  # used by nothing else
PILOT = range(1000, 1004)
SIMPLE = (*RULES, LOOK_AHEAD)


def cells(size: int) -> Iterator[tuple[str, str]]:
    """Factory and kind. Small Mini-Fab problems are over before the first breakdown, and large ones take the most time."""
    for factory, kind in itertools.product(FACTORIES, KINDS):
        if not (factory == "mini-fab" and size < 40 and kind in ("breakdowns", "combined")) and not (size >= 100 and kind not in LARGE):
            yield factory, kind


def repeats(method: str, lots: int) -> int:
    """The final seeds of a method are 1 to this number."""
    return SEEDS[lots] if method != REFERENCE else REFERENCE_SEEDS if lots == MAIN else 0


def jobs_of(case: Case) -> Iterator[Job]:
    settings = chosen(case.factory, case.kind)
    yield Job(case, SIMPLE, settings)
    yield Job(case, (DYNAMIC,), settings)
    if case.kind not in CALM:
        yield Job(case, (ORDER, PRIORITY), settings)
        if case.seed <= repeats(REFERENCE, case.lots):
            yield Job(case, (REFERENCE,), settings)


def final() -> Iterator[Job]:
    """The size of the main comparison first, and seed by seed, so that a stop at any time leaves complete seeds."""
    for size in sorted(SIZES, key=lambda n: n != MAIN):
        for seed in range(1, SEEDS[size] + 1):
            for factory, kind in cells(size):
                yield from jobs_of(Case(factory, kind, size, seed))


START = {"window": 1440, "most": 160, "work": 2.0, "interval": 480}  # of the pilot. settings.json contains what was chosen from it
VARIANTS = {"window960": {"window": 960}, "window2880": {"window": 2880, "most": 240}, "work1": {"work": 1.0}, "work4": {"work": 4.0}, "interval240": {"interval": 240}, "interval960": {"interval": 960}}


def planning() -> Iterator[Job]:
    for seed, (factory, kind) in itertools.product(PILOT, itertools.product(FACTORIES, ("busy", "combined"))):
        case, settings = Case(factory, kind, MAIN, seed), replace(chosen(factory, kind), **START)
        yield Job(case, SIMPLE, settings)
        yield Job(case, (DYNAMIC,), settings)
        for label, change in VARIANTS.items():
            yield Job(case, (DYNAMIC,), replace(settings, **change), label)


def spread() -> Iterator[Job]:
    for seed in range(1000, 1008):
        for factory, kind in cells(MAIN):
            yield from itertools.islice(jobs_of(Case(factory, kind, MAIN, seed)), 2)


def sensitivity() -> Iterator[Job]:
    hidden = [(kind, {"spread": s}) for kind in ("normal", "combined") for s in (0.1, 0.25)]
    others = [("combined", c) for c in ({"interruption": RESTART}, {"tightness": 0.8}, {"tightness": 1.2}, {"load": 0.7}, {"load": 0.9}, {"trouble": 2.0})]
    for seed in range(1, max(HIDDEN_SEEDS, OTHER_SEEDS) + 1):
        for factory in FACTORIES:
            for kind, change in (hidden if seed <= HIDDEN_SEEDS else []) + (others if seed <= OTHER_SEEDS else []):
                case, settings = Case(factory, kind, MAIN, seed, **change), chosen(factory, kind)
                yield Job(case, SIMPLE, settings)
                yield Job(case, (DYNAMIC,), settings)
            if seed > OTHER_SEEDS:
                continue
            case, settings = Case(factory, "combined", MAIN, seed), chosen(factory, "combined")
            for label, change in (("work/4", {"work": settings.work / 4}), ("work*4", {"work": settings.work * 4}), ("interval/2", {"interval": settings.interval // 2}), ("interval*2", {"interval": settings.interval * 2})):
                yield Job(case, (DYNAMIC,), replace(settings, **change), label)
                if "interval" in change:  # look-ahead makes its plans at the same times
                    yield Job(case, (LOOK_AHEAD,), replace(settings, **change), label)


def follow_up() -> Iterator[Job]:
    """Is the loss with hidden times the fault of plans that get old? Not in docs/protocol.md: the question came from the results.

    Written down before these runs. With real times up to 25% off, a plan every 480 minutes, as in all final runs, is compared with
    one every 60 minutes, on problems that nobody has seen. look-ahead shows it for both factories and two scenarios. dynamic takes
    more computing time and runs only where the loss was (synthetic, normal). The main question: is the hourly plan still worse
    than ATC there? 95% intervals over ten pairs, as in the other sensitivity analyses.
    """
    for seed, (factory, kind) in itertools.product(FOLLOW_UP_SEEDS, itertools.product(FACTORIES, ("normal", "combined"))):
        case, settings = Case(factory, kind, MAIN, seed, spread=0.25), chosen(factory, kind)
        yield Job(case, SIMPLE, settings)
        yield Job(case, (LOOK_AHEAD,), replace(settings, interval=60), "hourly")
        if (factory, kind) == ("synthetic", "normal"):
            yield Job(case, (DYNAMIC,), settings)
            yield Job(case, (DYNAMIC,), replace(settings, interval=60), "hourly")


PLANS = {"planning": planning, "spread": spread, "final": final, "sensitivity": sensitivity, "follow-up": follow_up}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plan", choices=PLANS)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--most", type=int, default=4, help="jobs at the same time; fewer if memory is short or the computer is hot")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    jobs = list(PLANS[args.plan]())
    print(f"{args.plan}: {len(jobs)} jobs, {sum(len(j.methods) for j in jobs)} results, {sum(any(m not in SIMPLE for m in j.methods) for j in jobs)} jobs with the solver")
    if not args.list:
        if args.out is None:
            parser.error("--out is needed")
        print(run(jobs, args.out, args.most))


if __name__ == "__main__":
    main()
