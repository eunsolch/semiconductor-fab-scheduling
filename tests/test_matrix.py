from collections import Counter

from benchmarks.matrix import CALM, MAIN, PLANS, SEEDS, final, sensitivity
from fab_scheduling.experiments import DYNAMIC, METHODS, REFERENCE
from fab_scheduling.scenarios import FACTORIES, KINDS, make


def test_the_final_experiments_are_complete_and_paired():
    jobs = list(final())
    keys = [j.key(m) for j in jobs for m in j.methods]
    assert len(keys) == len(set(keys))
    found = Counter((j.case.factory, j.case.kind, j.case.lots, m) for j in jobs for m in j.methods)
    for factory in FACTORIES:
        for kind in KINDS:
            for method in METHODS:
                missing = kind in CALM and method in METHODS[-1:] + ("plan-order", "plan-priority")
                assert found[factory, kind, MAIN, method] == (0 if missing else SEEDS[MAIN])
    assert found["mini-fab", "breakdowns", 20, DYNAMIC] == 0 < found["synthetic", "breakdowns", 20, REFERENCE]


def test_pilot_and_final_seeds_never_meet():
    seeds = {name: {j.case.seed for j in plan()} for name, plan in PLANS.items()}
    assert max(seeds["final"] | seeds["sensitivity"]) < 1000 <= min(seeds["planning"] | seeds["spread"]) and seeds["sensitivity"] <= seeds["final"]


def test_a_sensitivity_analysis_changes_one_thing_and_can_be_made():
    usual = {j.key(m): j for j in final() for m in j.methods}
    for j in {j.key(j.methods[-1]): j for j in sensitivity() if j.case.seed == 1}.values():
        assert j.key(j.methods[-1]) not in usual
        base = next(u for u in usual.values() if (u.case.factory, u.case.kind, u.case.lots, u.case.seed) == (j.case.factory, j.case.kind, j.case.lots, 1) and DYNAMIC in u.methods)
        changed = [f for f in vars(base.case) if getattr(base.case, f) != getattr(j.case, f)] + [f for f in vars(base.settings) if getattr(base.settings, f) != getattr(j.settings, f)]
        assert len(changed) == 1, changed
        assert make(j.case).lots
