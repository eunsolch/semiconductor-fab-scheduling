from dataclasses import replace

import pytest

from fab_scheduling.model import RESTART, Breakdown, Lot, Run, Scenario, Trace, Window
from fab_scheduling.rules import RulePolicy
from fab_scheduling.simulator import simulate
from fab_scheduling.validator import check, recompute

LOTS = (Lot("a", "P", 0, 150, 2), Lot("b", "Q", 10, 200), Lot("w", "P", 0, 90, first_step=3))
# By hand. L is in maintenance from 100 to 120 and breaks at 85 for 10 minutes. E1 breaks at 175 for 20 minutes.
RUNS = (
    Run("L", (("w", 3),), 0, 0, 30),
    Run("F1", (("a", 0), ("b", 0)), 10, 0, 70),
    Run("E1", (("w", 4),), 30, 0, 45),
    Run("L", (("a", 1),), 70, 5, 105 + 20),  # 25 minutes of work: 70 to 85, 95 to 100, and 120 to 125
    Run("E2", (("a", 2),), 125, 0, 135),
    Run("L", (("a", 3),), 135, 5, 170),
    Run("E1", (("a", 4),), 170, 0, 205),  # 5 minutes before the breakdown, 10 after the repair
    Run("L", (("b", 1),), 170, 8, 203),
    Run("E2", (("b", 2),), 203, 0, 213),
)


@pytest.fixture
def scenario(little):
    return Scenario("by hand", 0, little, LOTS, (Window("L", 100, 120), Window("F2", 0, 10)), (Breakdown("L", 85, 10), Breakdown("E1", 175, 20)), observed=200)


def test_a_right_schedule_is_accepted(scenario):
    assert check(scenario, Trace(RUNS, ())) == []


def test_results_are_recomputed_from_the_schedule(scenario):
    assert recompute(scenario, Trace(RUNS, ())) == {"finished": 3, "completion": {"a": 205, "b": 213, "w": 45}, "makespan": 213, "tardiness": {"a": 55, "b": 13, "w": 0}, "weighted_tardiness": 123}


def changed(number, **values):
    return tuple(replace(r, **values) if i == number else r for i, r in enumerate(RUNS))


@pytest.mark.parametrize("name, runs, message", [
    ("a missing step", RUNS[:-1], "b: step 2 is missing"),
    ("a missing lot", tuple(r for r in RUNS if "w" not in dict(r.tasks)), "w: step 3 is missing"),
    ("a step done twice", (*RUNS, Run("E2", (("w", 4),), 300, 0, 315)), "not eligible"),
    ("a step done twice on a right machine", (*RUNS, Run("E1", (("w", 4),), 300, 0, 315)), "w: step 4 is done twice"),
    ("a step before the first one", (*RUNS, Run("E1", (("w", 2),), 300, 0, 310)), "w: step 2 is not part"),
    ("a step that does not exist", (*RUNS, Run("E1", (("b", 7),), 300, 0, 310)), "b: there is no step 7"),
    ("an unknown lot", (*RUNS, Run("E1", (("z", 1),), 300, 0, 310)), "unknown lot z"),
    ("an unknown machine", changed(8, machine="X"), "unknown machine X"),
    ("the wrong machine", changed(6, machine="E2"), "E2 is not eligible"),
    ("before the release", changed(1, start=5, end=65), "b: starts at 5, before its release"),
    ("before the step before", changed(4, start=120, end=130), "a: step 2 starts at 120, before step 1 has ended"),
    ("two lots on one machine", changed(7, start=160, end=193), "L: the runs at 135 and 160 overlap"),
    ("a wrong setup", changed(5, setup=0, end=165), "setup of 0 instead of 5"),
    ("too short", changed(0, end=29), "ends at 29 instead of 30"),
    ("too long", changed(8, end=214), "ends at 214 instead of 213"),
    ("a breakdown without effect", changed(6, end=185), "ends at 185 instead of 205"),
    ("destroyed without a reason", changed(0, done=False), "counts as destroyed"),
    ("too many lots in a batch", changed(1, tasks=(("a", 0), ("b", 0), ("a", 0), ("b", 0))), "4 lots, but there is room for 3"),
    ("one minute before the release", changed(1, start=9, end=69), "b: starts at 9, before its release"),
    ("one minute before the end of the step before", changed(4, start=124, end=134), "a: step 2 starts at 124, before step 1 has ended"),
    ("one minute of overlap", changed(7, start=169, end=202), "L: the runs at 135 and 169 overlap"),
    ("two steps in the wrong order", (*RUNS[:7], Run("E2", (("b", 2),), 80, 0, 90), RUNS[7]), "b: step 2 follows step 0"),
    ("the same lot twice in a batch", changed(1, tasks=(("a", 0), ("a", 0), ("b", 0))), "the same lot twice"),
    ("an empty run", (*RUNS, Run("E1", (), 300, 0, 310)), "no lots"),
    ("time that is not whole", changed(0, start=0.5), "whole minutes"),
])
def test_a_wrong_schedule_is_rejected(scenario, name, runs, message):
    found = check(scenario, Trace(runs, ()))
    assert any(message in problem for problem in found), found


@pytest.mark.parametrize("start, message", [(105, "starts while the machine is unavailable"), (90, "starts while the machine is unavailable"), (77, "does not fit before the maintenance at 100")])
def test_a_machine_that_is_not_available_cannot_start(little, start, message):
    s = Scenario("one lot", 0, little, (Lot("a", "P", 0, 99, first_step=3),), (Window("L", 100, 120),), (Breakdown("L", 85, 10),))
    ends = {105: 135, 90: 140, 77: 137}
    found = check(s, Trace((Run("L", (("a", 3),), start, 0, ends[start]), Run("E1", (("a", 4),), 200, 0, 215)), ()))
    assert any(message in p for p in found), found


def test_different_families_do_not_share_a_furnace(little):
    from fab_scheduling.model import Factory, Step
    other = Factory("two families", little.machines, {**little.routes, "R": (Step("furnace", 60, ("F1", "F2"), family="nitride"),)}, little.setups)
    s = Scenario("mixed", 0, other, (Lot("a", "R", 0, 99), Lot("b", "P", 0, 99)))
    assert any("different families" in p for p in check(s, Trace((Run("F1", (("a", 0), ("b", 0)), 0, 0, 60),), ())))


def test_a_destroyed_run_is_repeated(little):
    s = Scenario("restart", 0, little, (Lot("a", "P", 0, 99, first_step=4),), breakdowns=(Breakdown("E1", 5, 20),), interruption=RESTART)
    right = (Run("E1", (("a", 4),), 0, 0, 5, done=False), Run("E1", (("a", 4),), 25, 0, 40))
    assert check(s, Trace(right, ())) == []
    assert any("ends at 35 instead of 5" in p for p in check(s, Trace((Run("E1", (("a", 4),), 0, 0, 35),), ())))
    assert any("a: step 4 is missing" in p for p in check(s, Trace(right[:1], ())))
    twice = replace(s, breakdowns=(Breakdown("E1", 12, 2), Breakdown("E1", 5, 5)))  # the order of the list plays no role
    assert check(twice, Trace((right[0], Run("E1", (("a", 4),), 14, 0, 29)), ())) == []


def test_real_times_can_differ_from_the_planned_ones(little):
    s = Scenario("hidden", 0, little, (Lot("a", "P", 0, 99), Lot("b", "P", 0, 99)), factors={("a", 0): 1.2, ("b", 0): 0.9, ("a", 1): 1.25})
    batch = Run("F1", (("a", 0), ("b", 0)), 0, 0, 63)  # the mean factor of a batch is 1.05
    found = check(s, Trace((batch, Run("L", (("a", 1),), 63, 0, 88)), ()))
    assert not any("ends at" in p for p in found) and any("ends at 60 instead of 63" in p for p in check(s, Trace((replace(batch, end=60),), ())))


def test_a_scenario_without_a_schedule_is_not_accepted(scenario):
    assert len(check(scenario, Trace((), ()))) == 5 + 3 + 2


def test_a_breakdown_after_a_pause_for_maintenance_destroys_the_run(little):
    """Planned from 0 to 15, but it really needs 18 minutes. Maintenance from 16 to 20 delays the end to 22, so the breakdown at 21 still hits it."""
    lot = Lot("a", "P", 0, 99, first_step=4)
    s = Scenario("both", 0, little, (lot,), (Window("E1", 16, 20),), (Breakdown("E1", 21, 9),), observed=60, interruption=RESTART, factors={("a", 4): 1.2})
    hit = (Run("E1", (("a", 4),), 0, 0, 21, done=False), Run("E1", (("a", 4),), 30, 0, 48))
    assert check(s, Trace(hit, ())) == [] and simulate(s, RulePolicy("FIFO")).runs == hit
    assert check(s, Trace((Run("E1", (("a", 4),), 0, 0, 22),), ())) != []
    harmless = replace(s, breakdowns=(Breakdown("E1", 22, 9),))
    assert check(harmless, Trace((Run("E1", (("a", 4),), 0, 0, 22),), ())) == []
