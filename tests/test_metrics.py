import pytest
from hypothesis import given, settings

from fab_scheduling.metrics import busiest, level, measure, percentile, queue, visits
from fab_scheduling.model import Breakdown, Scenario, Trace, Window
from fab_scheduling.scenarios import Case, make
from fab_scheduling.simulator import simulate
from fab_scheduling.validator import recompute

from .test_simulator import policies, scenarios
from .test_validator import LOTS, RUNS


@pytest.fixture
def by_hand(little):
    return Scenario("by hand", 0, little, LOTS, (Window("L", 100, 120), Window("F2", 0, 10)), (Breakdown("L", 85, 10), Breakdown("E1", 175, 20)), observed=200)


def test_metrics_of_a_schedule_by_hand(by_hand):
    m = measure(by_hand, Trace(RUNS, ()))
    assert (m["weighted_tardiness"], m["max_tardiness"], m["on_time"], m["makespan"]) == (2 * 55 + 13, 55, pytest.approx(1 / 3), 213)
    assert m["mean_tardiness"] == pytest.approx(68 / 3) and m["mean_cycle_time"] == pytest.approx((205 + 203 + 45) / 3) and m["p95_cycle_time"] == 205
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


def test_small_helpers():
    assert [percentile([5, 1, 3, 2, 4], s) for s in (0.01, 0.5, 0.95, 1)] == [1, 3, 5, 5]
    assert level([(0, 5), (3, 5), (4, 4), (5, 6)]) == [(0, 1), (3, 2), (5, 1), (6, 0)]


def test_the_busiest_group_follows_from_the_problem():
    assert busiest(make(Case("mini-fab", "normal", 40, 1))) == "lithography" and busiest(make(Case("mini-fab", "bottleneck", 40, 1))) == "implantation"
    assert busiest(make(Case("synthetic", "bottleneck", 40, 1))) == "lithography"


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
    assert all(0 <= g["utilization"] <= 1 and g["utilization"] + g["down_share"] <= 1 + 1e-9 for g in m["groups"].values())
