from collections import defaultdict

from benchmarks.collect import read_rows
from benchmarks.matrix import CALM, MAIN, PLANS, SIZES, cells, final, follow_up, planning, repeats, sensitivity, spread
from benchmarks.report import RESULTS
from fab_scheduling.experiments import DYNAMIC, LOOK_AHEAD, METHODS, ORDER, PRIORITY, REFERENCE
from fab_scheduling.scenarios import FACTORIES, KINDS, make


def test_the_final_experiments_are_complete_and_paired():
    jobs = list(final())
    keys = [j.key(m) for j in jobs for m in j.methods]
    assert len(keys) == len(set(keys))
    found = defaultdict(set)
    for j in jobs:
        for m in j.methods:
            found[j.case.factory, j.case.kind, j.case.lots, m].add(j.case.seed)
    for factory in FACTORIES:
        for kind in KINDS:
            for lots in SIZES:
                for method in METHODS:
                    left_out = (factory, kind) not in list(cells(lots)) or (kind in CALM and method in (ORDER, PRIORITY, REFERENCE))
                    assert found[factory, kind, lots, method] == (set() if left_out else set(range(1, repeats(method, lots) + 1)))


def test_the_sizes_of_the_protocol():
    assert [repeats(DYNAMIC, n) for n in (20, 50, 100)] == [20, 20, 10] and [repeats(REFERENCE, n) for n in (20, 50, 100)] == [0, 10, 0]
    assert len(list(cells(MAIN))) == 12 and ("mini-fab", "breakdowns") not in list(cells(20)) and len(list(cells(20))) == 10
    assert list(cells(100)) == [(f, k) for f in FACTORIES for k in ("normal", "combined")]
    seeds = defaultdict(set)
    for j in sensitivity():
        seeds["hidden" if j.case.spread else "other"].add(j.case.seed)
    assert seeds == {"hidden": set(range(1, 11)), "other": set(range(1, 6))}


def test_the_main_comparison_is_finished_first():
    lots = [j.case.lots for j in final()]
    assert lots == sorted(lots, key=[MAIN, 20, 100].index)


def test_pilot_and_final_seeds_never_meet():
    seeds = {name: {j.case.seed for j in plan()} for name, plan in PLANS.items()}
    assert max(seeds["final"] | seeds["sensitivity"]) < 1000 <= min(seeds["planning"] | seeds["spread"]) and seeds["sensitivity"] <= seeds["final"]
    assert not seeds["follow-up"] & set.union(*(found for name, found in seeds.items() if name != "follow-up"))


def test_a_sensitivity_analysis_changes_one_thing_and_can_be_made():
    usual = {j.key(m): j for j in final() for m in j.methods}
    for j in {j.key(j.methods[-1]): j for j in sensitivity() if j.case.seed == 1}.values():
        assert j.key(j.methods[-1]) not in usual
        base = next(u for u in usual.values() if (u.case.factory, u.case.kind, u.case.lots, u.case.seed) == (j.case.factory, j.case.kind, j.case.lots, 1) and DYNAMIC in u.methods)
        changed = [f for f in vars(base.case) if getattr(base.case, f) != getattr(j.case, f)] + [f for f in vars(base.settings) if getattr(base.settings, f) != getattr(j.settings, f)]
        assert len(changed) == 1, changed
        assert make(j.case).lots


def test_look_ahead_gets_another_interval_together_with_dynamic():
    """Otherwise the solver would be blamed or praised for the interval."""
    found = defaultdict(set)
    for j in sensitivity():
        if j.label:
            for m in j.methods:
                found[j.label, m].add((j.case.factory, j.case.seed, j.settings.interval))
    for label in ("interval/2", "interval*2"):
        assert len(found[label, DYNAMIC]) == 10 and found[label, LOOK_AHEAD] == found[label, DYNAMIC]
    assert not found["work/4", LOOK_AHEAD] and not found["work*4", LOOK_AHEAD]  # it has no solver


def test_the_follow_up_changes_only_the_interval():
    found = defaultdict(set)
    for j in follow_up():
        assert j.case.spread == 0.25 and j.case.lots == MAIN and (j.settings.interval == 60) == (j.label == "hourly")
        for m in j.methods:
            found[j.case.factory, j.case.kind, m, j.label].add(j.case.seed)
    assert set(map(frozenset, found.values())) == {frozenset(range(21, 31))}
    assert {k for k in found if k[2] == DYNAMIC} == {("synthetic", "normal", DYNAMIC, ""), ("synthetic", "normal", DYNAMIC, "hourly")}
    assert {(f, k) for f, k, m, label in found if m == LOOK_AHEAD and label} == {(f, k) for f in FACTORIES for k in ("normal", "combined")}


def test_the_pilots_can_be_repeated_with_the_settings_of_that_time():
    for name, plan in (("planning", planning), ("spread", spread)):
        assert {r["key"]: r["settings"] for r in read_rows(RESULTS / f"pilot_{name}.csv")} == {j.key(m): j.settings.mark for j in plan() for m in j.methods}
