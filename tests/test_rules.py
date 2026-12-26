import math

import pytest

from fab_scheduling.model import Lot, Scenario, Window
from fab_scheduling.rules import RULES, RulePolicy, RuleSettings, atc, cr, remaining_minutes
from fab_scheduling.simulator import WAITING, LotView, simulate


def order(factory, lots, rule, settings=None, machine="E1"):
    """The order in which one machine takes waiting lots."""
    trace = simulate(Scenario("order", 0, factory, tuple(lots)), RulePolicy(rule, settings))
    return "".join(name for r in trace.runs if r.machine == machine for name, _ in r.tasks)


def test_rules_rank_as_defined(little):
    lots = [Lot("a", "P", 0, 400, first_step=3), Lot("b", "P", 0, 100, first_step=1), Lot("c", "Q", 0, 300, first_step=1), Lot("d", "P", 0, 90, first_step=3)]
    first = {rule: simulate(Scenario("first", 0, little, tuple(lots)), RulePolicy(rule)).runs for rule in RULES}
    taken = {rule: next(r.tasks[0][0] for r in sorted(runs, key=lambda r: r.start) if r.machine == "L") for rule, runs in first.items()}
    # FIFO: a tie, by name. SPT: 20 minutes. EDD: 90. CR: b (101 / 76) before d (91 / 46). ATC: see the test of the formula
    assert taken == {"FIFO": "a", "SPT": "b", "EDD": "d", "CR": "b", "ATC": "b"}


class Now:
    def __init__(self, factory, now):
        self.factory, self.now = factory, now


def test_critical_ratio_by_hand(little):
    def value(due, step, now=100):
        return cr(Now(little, now), LotView(Lot("a", "P", 0, due), step, WAITING, 0), RuleSettings())

    assert remaining_minutes(little, LotView(Lot("a", "P", 0, 0), 1, WAITING, 0)) == 20 + 10 + 30 + 15
    assert value(199, 3) == pytest.approx(100 / 46)
    # Late lots come before all others; more lateness and more remaining work make them more urgent
    assert value(90, 3) < value(99, 3) < 0 < value(101, 1) < value(101, 3)
    assert value(90, 1) < value(90, 3)


def test_apparent_tardiness_cost_by_hand(little):
    settings = RuleSettings(look_ahead=2, flow_factor=1.5)

    def index(due, weight=1, step=3):
        return -atc(Now(little, 100), LotView(Lot("a", "P", 0, due, weight), step, WAITING, 0), settings)

    average = (60 + 20 + 10 + 30 + 15) / 5
    assert math.exp(index(200)) == pytest.approx(1 / 30 * math.exp(-(200 - 100 - 30 - 1.5 * 15) / (2 * average)))
    assert math.exp(index(100, weight=3)) == pytest.approx(3 / 30)  # late: weight / minutes


def test_urgent_lots_come_first_with_every_rule(little):
    lots = [Lot(n, "P", 0, 50, 9, first_step=4) for n in "abc"] + [Lot("u", "P", 5, 10**6, 1, urgent=True, first_step=4)]
    assert all(order(little, lots, rule)[1] == "u" for rule in RULES)


def test_weight_can_come_before_the_rule(little):
    lots = [Lot("a", "P", 0, 50, 1, first_step=4), Lot("b", "P", 0, 60, 2, first_step=4), Lot("c", "P", 0, 70, 3, first_step=4)]
    assert order(little, lots, "EDD") == "abc" and order(little, lots, "EDD", RuleSettings(by_weight=True)) == "cba"


def test_ties_are_broken_by_arrival_release_and_name(little):
    lots = [Lot("b", "P", 0, 50, first_step=4), Lot("a", "P", 0, 50, first_step=4), Lot("c", "P", 0, 50, first_step=4)]
    assert order(little, lots, "EDD") == "abc"


def test_setups_are_avoided_until_a_lot_has_waited_too_long(little):
    lots = [Lot("a", "P", 0, 9, first_step=1), Lot("b", "P", 1, 9, first_step=3), Lot("c", "P", 2, 9, first_step=1), Lot("d", "P", 3, 9, first_step=1)]
    litho = {patience: order(little, lots, "FIFO", RuleSettings(setup_patience=patience), "L")[:4] for patience in (0, 30, 10**6)}
    assert litho == {0: "abcd", 30: "acbd", 10**6: "acdb"}  # b has waited longer than a, which is back for the same layer


def test_a_furnace_waits_for_a_fuller_batch(little):
    lots = [Lot("a", "P", 0, 999), Lot("b", "P", 20, 999), Lot("c", "P", 30, 999), Lot("d", "P", 50, 999)]

    def furnaces(patience, extra=()):
        trace = simulate(Scenario("batch", 0, little, (*lots, *extra)), RulePolicy("FIFO", RuleSettings(batch_patience=patience)))
        return [("".join(n for n, _ in r.tasks), r.start) for r in trace.runs if r.machine[0] == "F"]

    assert furnaces(0) == [("a", 0), ("b", 20), ("cd", 60)]
    assert furnaces(25) == [("ab", 25), ("cd", 50)]  # nobody else can join d any more
    assert furnaces(10**6) == [("abc", 30), ("d", 50)]
    assert furnaces(10**6, [Lot("u", "P", 10, 999, urgent=True)])[0] == ("ua", 10)  # an urgent lot does not wait


def test_a_furnace_does_not_wait_for_lots_that_another_one_has_just_taken(little):
    """Four lots at the last step of their family: F1 takes three. Nobody can join the fourth one, so F2 starts it at once."""
    lots = [Lot(f"q{i}", "Q", 0, 500) for i in range(4)]
    runs = simulate(Scenario("four", 0, little, tuple(lots), observed=100), RulePolicy("FIFO", RuleSettings(batch_patience=480))).runs
    assert sorted((r.machine, r.start, len(r.tasks)) for r in runs if r.machine[0] == "F") == [("F1", 0, 3), ("F2", 0, 1)]


def test_a_furnace_does_not_wait_until_the_batch_no_longer_fits(little):
    """60 minutes of work, maintenance at 90: the batch has to start at 30, although it is not full."""
    lots = (Lot("a", "P", 0, 999), Lot("b", "P", 10, 999), Lot("c", "P", 500, 999))
    s = Scenario("fits", 0, little, lots, tuple(Window(f, 90, 200) for f in ("F1", "F2")))
    trace = simulate(s, RulePolicy("FIFO", RuleSettings(batch_patience=10**6)))
    assert next((r.start, len(r.tasks)) for r in trace.runs if r.machine[0] == "F") == (30, 2)
