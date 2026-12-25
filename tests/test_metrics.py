from dataclasses import replace

import pytest
from hypothesis import given, settings

from fab_scheduling.metrics import busiest, level, measure, percentile, queue, visits
from fab_scheduling.model import RESTART, Breakdown, Lot, Run, Scenario, Trace, Window
from fab_scheduling.rules import RulePolicy
from fab_scheduling.scenarios import Case, make
from fab_scheduling.simulator import simulate
from fab_scheduling.validator import check, recompute

from .test_simulator import policies, scenarios
from .test_validator import LOTS, RUNS


@pytest.fixture
def by_hand(little):
    return Scenario("by hand", 0, little, LOTS, (Window("L", 100, 120), Window("F2", 0, 10)), (Breakdown("L", 85, 10), Breakdown("E1", 175, 20)), observed=200)


def test_metrics_of_a_schedule_by_hand(by_hand):
    m = measure(by_hand, Trace(RUNS, ()))
    assert (m["weighted_tardiness"], m["max_tardiness"], m["on_time"], m["makespan"]) == (2 * 55 + 13, 55, pytest.approx(1 / 3), 213)
    assert m["mean_tardiness"] == pytest.approx(68 / 3) and m["p95_cycle_time"] == 205
    # Cycle time and flow factor only of a and b, because w was already inside
    assert (m["whole_routes"], m["mean_cycle_time"], m["flow_factor"]) == (2, pytest.approx((205 + 203) / 2), pytest.approx((205 / 135 + 203 / 95) / 2))
    # From 0 to 200: one lot is finished, two are not. a is inside for 200 minutes, b for 190, w for 45
    assert (m["finished_in_window"], m["unfinished_at_end"], m["throughput_per_day"]) == (1, 2, pytest.approx(7.2)) and m["mean_wip"] == pytest.approx(435 / 200)
    litho, etch, furnace = (m["groups"][g] for g in ("litho", "etch", "furnace"))
    assert litho["utilization"] == pytest.approx((30 + 25 + 35 + 30) / 200) and litho["setup_share"] == pytest.approx((5 + 5 + 8) / 200) and litho["down_share"] == pytest.approx(30 / 200)
    assert etch["utilization"] == pytest.approx((15 + 10 + 5 + 5) / 400) and furnace["batch"] == 2 and furnace["mean_queue"] == pytest.approx(10 / 200)
    assert litho["mean_queue"] == pytest.approx(100 / 200) and litho["mean_wait"] == pytest.approx(100 / 4)  # only b waits, from 70 to 170
    assert (m["setups"], m["setup_minutes"], m["runs"], m["destroyed"], m["urgent"]) == (3, 18, 9, 0, None)


def test_the_queue_and_the_recovery_by_hand(by_hand):
    assert [s for s in queue(by_hand, Trace(RUNS, ()), "litho")] == [(70, 1), (170, 0)]
    # Lithography: one lot waited before the breakdown and one afterwards: recovered with the end of the repair. Etching: the same with none
    assert measure(by_hand, Trace(RUNS, ()))["recovery"] == {"breakdowns": 2, "mean_minutes": 15, "longest": 20}


def test_a_lot_does_not_wait_inside_a_machine(little):
    """A breakdown destroys the first run. The lot waits from 5 to 25, and not from 0 on."""
    s = Scenario("restart", 0, little, (Lot("a", "P", 0, 99, first_step=4),), breakdowns=(Breakdown("E1", 5, 20),), observed=40, interruption=RESTART)
    trace = Trace((Run("E1", (("a", 4),), 0, 0, 5, done=False), Run("E1", (("a", 4),), 25, 0, 40)), ())
    m = measure(s, trace)
    assert queue(s, trace, "etch") == [(5, 1), (25, 0)] and m["groups"]["etch"]["mean_wait"] == 20 and m["groups"]["etch"]["mean_queue"] == 0.5
    assert m["destroyed"] == 1 and m["recovery"] == {"breakdowns": 1, "mean_minutes": 20, "longest": 20} and m["mean_cycle_time"] is None


def test_recovery_and_lots_of_both_kinds_by_hand(little):
    """E1 breaks at 10 for 20 minutes, with one lot waiting. Two more come, and the queue is short again at 60. The second breakdown is harmless."""
    lots = (Lot("a", "P", 0, 100, first_step=4), Lot("b", "P", 5, 100, 2, first_step=4), Lot("c", "P", 12, 80, 3, first_step=4), Lot("u", "P", 15, 50, 10, urgent=True, first_step=4))
    s = Scenario("recovery", 0, little, lots, breakdowns=(Breakdown("E1", 10, 20), Breakdown("E1", 100, 7)), observed=80)
    trace = simulate(s, RulePolicy("FIFO"))
    assert [(r.tasks[0][0], r.start, r.end) for r in trace.runs] == [("a", 0, 35), ("u", 35, 50), ("b", 50, 65), ("c", 65, 80)]
    m = measure(s, trace)
    assert queue(s, trace, "etch") == [(5, 1), (12, 2), (15, 3), (35, 2), (50, 1), (65, 0)]
    assert m["recovery"] == {"breakdowns": 1, "mean_minutes": 40, "longest": 40}  # from 10 to 50; the other one is outside of the window
    assert measure(replace(s, observed=110), trace)["recovery"] == {"breakdowns": 2, "mean_minutes": 23.5, "longest": 40}
    assert (m["urgent"]["lots"], m["urgent"]["max_tardiness"], m["ordinary"]["lots"], m["ordinary"]["max_tardiness"], m["max_tardiness"]) == (1, 0, 3, 0, 0)
    late = measure(replace(s, lots=(*lots[:3], replace(lots[3], due=20))), trace)
    assert (late["urgent"]["weighted_tardiness"], late["ordinary"]["weighted_tardiness"], late["urgent"]["on_time"]) == (300, 0, 0)
    assert m["finished_in_window"] == 4 and m["unfinished_at_end"] == 0  # c ends exactly at the end of the window


def test_small_helpers():
    assert (percentile(list(range(1, 21)), 0.95), percentile(list(range(1, 21)), 0.90)) == (19, 18)
    assert [percentile([5, 1, 3, 2, 4], s) for s in (0.01, 0.5, 0.95, 1)] == [1, 3, 5, 5]
    assert level([(0, 5), (3, 5), (4, 4), (5, 6)]) == [(0, 1), (3, 2), (5, 1), (6, 0)]


def test_the_busiest_group_follows_from_the_problem():
    assert busiest(make(Case("mini-fab", "normal", 40, 1))) == "lithography" and busiest(make(Case("mini-fab", "bottleneck", 40, 1))) == "implantation"
    assert busiest(make(Case("synthetic", "bottleneck", 40, 1))) == "lithography"


@pytest.mark.parametrize("factory, inside", [("mini-fab", 12), ("synthetic", 18)])
def test_lots_that_were_inside_at_minute_0_have_no_cycle_time(factory, inside):
    """Also those that stand before their first step."""
    scenario = make(Case(factory, "urgent", 50, 1000))
    assert any(lot.inside and lot.first_step == 0 for lot in scenario.lots) and sum(lot.inside for lot in scenario.lots) == inside
    trace = simulate(scenario, RulePolicy("FIFO"))
    m, ends = measure(scenario, trace), recompute(scenario, trace)["completion"]
    times = [ends[lot.name] - lot.release for lot in scenario.lots[inside:]]
    assert m["whole_routes"] == len(times) == len(scenario.lots) - inside and m["mean_cycle_time"] == pytest.approx(sum(times) / len(times))


def test_a_setup_ends_with_the_breakdown_that_destroys_it(little):
    """L needs 5 minutes of setup from P1 to P2 and breaks after 2 of them. In the model, the change counts as made."""
    s = Scenario("setup", 0, little, (Lot("a", "P", 0, 99, first_step=3), Lot("w", "P", 0, 99, first_step=1)), breakdowns=(Breakdown("L", 22, 8),), observed=100, interruption=RESTART)
    runs = (Run("L", (("w", 1),), 0, 0, 20), Run("E2", (("w", 2),), 20, 0, 30), Run("L", (("a", 3),), 20, 5, 22, done=False), Run("L", (("a", 3),), 30, 0, 60), Run("L", (("w", 3),), 60, 0, 90), Run("E1", (("a", 4),), 60, 0, 75), Run("E1", (("w", 4),), 90, 0, 105))
    assert check(s, Trace(runs, ())) == []
    m = measure(s, Trace(runs, ()))
    assert m["groups"]["litho"]["setup_share"] == pytest.approx(2 / 100) and m["setup_minutes"] == 2 and m["setups"] == 1


def test_both_classes_of_lots_have_their_own_measures(little):
    lots = (Lot("a", "P", 0, 20, first_step=4), Lot("b", "P", 5, 100, 2, first_step=4), Lot("u", "P", 10, 25, 10, urgent=True, first_step=4))
    s = Scenario("classes", 0, little, lots, observed=50)
    m = measure(s, simulate(s, RulePolicy("FIFO")))  # a from 0 to 15, u from 15 to 30, b from 30 to 45; all at the only group with work
    assert (m["bottleneck"], m["bottleneck_wait"]) == ("etch", 10)
    assert (m["ordinary"]["makespan"], m["ordinary"]["bottleneck_wait"], m["ordinary"]["max_tardiness"]) == (45, 12.5, 0)
    assert (m["urgent"]["makespan"], m["urgent"]["bottleneck_wait"], m["urgent"]["mean_tardiness"]) == (30, 5, 5)


def test_an_unfinished_schedule_has_no_metrics(by_hand):
    with pytest.raises(ValueError, match="not every lot"):
        measure(by_hand, Trace(RUNS[:-1], ()))


@settings(max_examples=100, deadline=None)
@given(scenarios(), policies)
def test_little_s_law_and_other_sums_are_exact(scenario, policy):
    trace = simulate(scenario, policy)
    m, found, end = measure(scenario, trace), recompute(scenario, trace), scenario.observed
    assert (m["weighted_tardiness"], m["makespan"]) == (found["weighted_tardiness"], found["makespan"])  # the validator has its own calculation
    # Little: mean number inside = arrivals per minute x mean time inside, over any window
    inside = [max(0, min(found["completion"][lot.name], end) - lot.release) for lot in scenario.lots if lot.release < end]
    assert m["mean_wip"] == pytest.approx(len(inside) / end * (sum(inside) / len(inside)) if inside else 0)
    # Every minute in the factory is waiting or being in a machine
    every = visits(scenario, trace)
    assert m["total_cycle_time"] == sum(v["end"] - v["arrived"] for v in every)
    assert all(v["waits"][0][0] == v["arrived"] and v["waits"][-1][1] == v["start"] and all(a <= b for a, b in v["waits"]) for v in every)
    assert all(0 <= g["utilization"] <= 1 and g["utilization"] + g["down_share"] <= 1 + 1e-9 for g in m["groups"].values())


def test_the_95th_percentile_of_twenty_lots(little):
    """They follow each other on one machine: 10, 20, ... 200 minutes."""
    from fab_scheduling.model import Factory, Step

    short = Factory("one step", little.machines, {"S": (Step("etch", 10, ("E1",)),)})
    s = Scenario("twenty", 0, short, tuple(Lot(f"l{i:02}", "S", 0, 999) for i in range(20)), observed=200)
    m = measure(s, simulate(s, RulePolicy("FIFO")))
    assert (m["p95_cycle_time"], m["mean_cycle_time"], m["flow_factor"]) == (190, 105, 10.5)
