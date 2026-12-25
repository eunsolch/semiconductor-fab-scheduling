from dataclasses import replace

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from fab_scheduling.model import RESTART, RESUME, Breakdown, Lot, Run, Scenario, Window
from fab_scheduling.rules import RULES, RulePolicy, RuleSettings
from fab_scheduling.simulator import RUNNING, Decision, SimulationError, Simulator, Start, project, simulate
from fab_scheduling.validator import check, recompute

from .conftest import little as little_fixture

LITTLE = little_fixture.__wrapped__() if hasattr(little_fixture, "__wrapped__") else little_fixture._get_wrapped_function()()


def one(lots, **kwargs):
    return Scenario("test", 0, LITTLE, tuple(lots), **kwargs)


def runs(trace):
    return [(r.machine, [name for name, _ in r.tasks], r.start, r.setup, r.end) for r in trace.runs]


# --- By hand --------------------------------------------------------------------------------


def test_a_lot_visits_lithography_twice():
    trace = simulate(one([Lot("a", "P", 3, 0)]), RulePolicy("FIFO"))
    assert runs(trace) == [("F1", ["a"], 3, 0, 63), ("L", ["a"], 63, 0, 83), ("E2", ["a"], 83, 0, 93), ("L", ["a"], 93, 5, 128), ("E1", ["a"], 128, 0, 143)]


def test_two_lots_share_the_etchers_and_wait_for_lithography():
    trace = simulate(one([Lot("a", "P", 0, 0, first_step=2), Lot("b", "Q", 0, 0, first_step=2), Lot("c", "Q", 0, 0, first_step=1), Lot("d", "P", 0, 0, first_step=1)]), RulePolicy("FIFO"))
    assert runs(trace) == [("E2", ["a"], 0, 0, 10), ("E1", ["b"], 0, 0, 10), ("L", ["c"], 0, 0, 25), ("E2", ["c"], 25, 0, 35), ("L", ["d"], 25, 8, 53), ("E2", ["d"], 53, 0, 63), ("L", ["a"], 53, 5, 88),
                           ("E1", ["a"], 88, 0, 103), ("L", ["d"], 88, 0, 118), ("E1", ["d"], 118, 0, 133)]


def test_work_stands_still_during_a_breakdown_and_the_maintenance_after_it():
    s = one([Lot("a", "P", 0, 0, first_step=3)], maintenance=(Window("L", 32, 40),), breakdowns=(Breakdown("L", 10, 12), Breakdown("L", 41, 3), Breakdown("E1", 100, 5)))
    assert runs(simulate(s, RulePolicy("FIFO")))[0] == ("L", ["a"], 0, 0, 53)  # 10 + 10 minutes, then 1, then 9


def test_a_breakdown_can_destroy_the_work():
    s = one([Lot("a", "P", 0, 0, first_step=4)], breakdowns=(Breakdown("E1", 5, 20),), interruption=RESTART)
    trace = simulate(s, RulePolicy("FIFO"))
    assert trace.runs == (Run("E1", (("a", 4),), 0, 0, 5, done=False), Run("E1", (("a", 4),), 25, 0, 40)) and check(s, trace) == []


def test_after_a_destroyed_run_another_machine_can_take_the_lot():
    s = one([Lot("a", "P", 0, 0, first_step=2)], breakdowns=(Breakdown("E2", 5, 20),), interruption=RESTART)
    assert runs(simulate(s, RulePolicy("FIFO")))[:2] == [("E2", ["a"], 0, 0, 5), ("E1", ["a"], 5, 0, 15)]


@pytest.mark.parametrize("breakdown, end", [(15, 15), (14, 24)])
def test_a_run_that_ends_at_the_minute_of_a_breakdown_is_finished(breakdown, end):
    s = one([Lot("a", "P", 0, 0, first_step=4)], breakdowns=(Breakdown("E1", breakdown, 9),))
    assert simulate(s, RulePolicy("FIFO")).runs[0].end == end


def test_no_run_starts_that_would_meet_the_maintenance():
    s = one([Lot("a", "P", 0, 0, first_step=4), Lot("b", "P", 10, 0, first_step=4)], maintenance=(Window("E1", 24, 30),))
    assert runs(simulate(s, RulePolicy("FIFO"))) == [("E1", ["a"], 0, 0, 15), ("E1", ["b"], 30, 0, 45)]


def test_events_of_one_minute_have_a_fixed_order():
    s = one([Lot("a", "P", 0, 0, first_step=4), Lot("b", "P", 15, 0, first_step=4)], maintenance=(Window("E2", 5, 15),), breakdowns=(Breakdown("E1", 15, 5),))
    assert [(e.kind, e.subject) for e in simulate(s, RulePolicy("FIFO")).events if e.time == 15] == [("complete", "a"), ("finish", "E1"), ("maintained", "E2"), ("breakdown", "E1"), ("release", "b")]


# --- What a policy may do and know ----------------------------------------------------------


class Script:
    """Answers with the same starts at every decision."""

    name = "script"

    def __init__(self, *starts, wake=None):
        self.starts, self.wake, self.seen = starts, wake, []

    def decide(self, now):
        self.seen.append(now)
        return Decision(self.starts if len(self.seen) == 1 else (), self.wake if len(self.seen) == 1 else None)


@pytest.mark.parametrize("start, message", [
    (Start("X", (("a", 4),)), "not idle"), (Start("L", (("a", 4),)), "not eligible"), (Start("E1", (("a", 3),)), "does not wait for step 3"), (Start("E1", (("z", 4),)), "does not wait"),
    (Start("E1", ()), "not a possible batch"), (Start("E1", (("a", 4), ("b", 4))), "not a possible batch"), (Start("E1", (("c", 4),)), "does not wait"),
])
def test_impossible_decisions_are_refused(start, message):
    s = one([Lot("a", "P", 0, 0, first_step=4), Lot("b", "P", 0, 0, first_step=4), Lot("c", "P", 9, 0, first_step=4)])
    with pytest.raises(SimulationError, match=message):
        simulate(s, Script(start))


def test_a_decision_that_meets_the_maintenance_is_refused():
    with pytest.raises(SimulationError, match="maintenance"):
        simulate(one([Lot("a", "P", 0, 0, first_step=4)], maintenance=(Window("E1", 14, 20),)), Script(Start("E1", (("a", 4),))))


def test_a_policy_that_does_nothing_is_noticed():
    with pytest.raises(SimulationError, match="nothing will happen"):
        simulate(one([Lot("a", "P", 0, 0)]), Script())
    with pytest.raises(SimulationError, match="time limit"):
        simulate(one([Lot("a", "P", 0, 0)], limit=50, maintenance=(Window("F1", 60, 70),)), Script())


def test_an_old_wake_up_call_starts_nothing():
    policy = Script(wake=40)
    with pytest.raises(SimulationError, match="nothing will happen"):
        simulate(one([Lot("a", "P", 0, 0)]), policy)
    assert [o.now for o in policy.seen] == [0, 40]


def test_the_observation_contains_what_is_known_and_nothing_else(problem):
    policy = RulePolicy("FIFO")
    seen = []

    class Watch:
        name = "watch"

        def decide(self, now):
            seen.append(now)
            return policy.decide(now)

    simulate(problem, Watch())
    first, during = seen[0], next(o for o in seen if o.now == 60)
    assert "hot" not in first.lots and first.lots["a4"].state == "planned" and first.lots["a4"].lot.due == problem.lots[4].due
    assert not hasattr(first, "breakdowns") and "breakdown" not in str(first)
    assert during.machines["L"].broken and during.machines["L"].until == 60 + 40 + 30 + 5  # a repair of 40 (the mean, although this one takes 25), the maintenance, and the rest of the run
    later = next(o for o in seen if 70 <= o.now < 85)
    assert "hot" in later.lots and later.machines["L"].until == 135


def test_a_repair_that_takes_longer_than_the_mean_gets_a_new_estimate():
    seen = []

    class Watch(RulePolicy):
        def decide(self, now):
            seen.append((now.now, now.machines["L"].until))
            return super().decide(now)

    s = one([Lot("a", "P", 0, 0, first_step=2), Lot("b", "Q", 55, 0)], breakdowns=(Breakdown("L", 5, 100),))
    simulate(s, Watch("FIFO"))
    assert (5, 45) in seen and (10, 45) in seen and (55, 65) in seen


# --- Any problem ----------------------------------------------------------------------------


@st.composite
def scenarios(draw):
    lots = []
    for i in range(draw(st.integers(1, 9))):
        product = draw(st.sampled_from("PQ"))
        release = draw(st.integers(0, 200))
        lots.append(Lot(f"l{i}", product, release, release + draw(st.integers(0, 500)), draw(st.integers(1, 5)), draw(st.booleans()) and i > 0, draw(st.integers(0, len(LITTLE.routes[product]) - 1))))
    spans = {Window: [], Breakdown: []}
    for kind in spans:
        for m in LITTLE.machines:
            at = 0
            for _ in range(draw(st.integers(0, 3))):
                at += draw(st.integers(1, 200))
                length = draw(st.integers(1, 80))
                spans[kind].append(kind(m.name, at, at + length if kind is Window else length))
                at += length
    factors = {(lot.name, k): draw(st.floats(0.7, 1.4)) for lot in lots for k in range(len(LITTLE.routes[lot.product]))} if draw(st.booleans()) else {}
    return Scenario("random", 0, LITTLE, tuple(lots), tuple(spans[Window]), tuple(spans[Breakdown]), 300, interruption=draw(st.sampled_from([RESUME, RESTART])), factors=factors)


policies = st.builds(RulePolicy, st.sampled_from(sorted(RULES)), st.builds(RuleSettings, st.sampled_from([0, 30, 10**6]), st.sampled_from([0, 45, 10**6]), st.booleans()))


@settings(max_examples=300, deadline=None)
@given(scenarios(), policies)
def test_every_schedule_is_valid_and_no_lot_is_lost(scenario, policy):
    trace = simulate(scenario, policy)
    assert check(scenario, trace) == []
    assert recompute(scenario, trace)["finished"] == len(scenario.lots)
    assert trace == simulate(scenario, policy)


@settings(max_examples=150, deadline=None)
@given(scenarios(), policies, st.integers(0, 300), st.data())
def test_no_decision_depends_on_the_future(scenario, policy, moment, data):
    """Everything unexpected after a moment is changed. Until then, the same must happen."""
    kept = [b for b in scenario.breakdowns if b.start <= moment]
    longer = tuple(replace(b, minutes=b.minutes + data.draw(st.integers(0, 50))) if b.start + b.minutes > moment else b for b in kept)
    last = {b.machine: b.start + b.minutes for b in longer}
    new = tuple(Breakdown(m.name, max(last.get(m.name, 0), moment) + data.draw(st.integers(1, 100)), data.draw(st.integers(1, 90))) for m in LITTLE.machines)
    lots = tuple(lot for lot in scenario.lots if not (lot.urgent and lot.release > moment)) + (Lot("surprise", "P", moment + 1, 0, 9, urgent=True),)
    trace = simulate(scenario, policy)
    later = {t for r in trace.runs if r.start > moment for t in r.tasks} - {t for r in trace.runs if r.start <= moment for t in r.tasks}
    factors = {t: 2.5 - f if t in later else f for t, f in scenario.factors.items()}
    other = replace(scenario, breakdowns=longer + new, lots=lots, factors=factors)
    events = trace.events
    until = min(moment, events[-1].time)  # the other one goes on, because it has another lot
    known = [e for e in events if e.time <= until]
    assert known == [e for e in simulate(other, policy).events if e.time <= until][: len(known)]


@settings(max_examples=150, deadline=None)
@given(scenarios(), policies, st.integers(0, 200))
def test_a_projection_is_right_if_nothing_unexpected_happens(scenario, policy, moment):
    calm = replace(scenario, breakdowns=(), factors={}, lots=tuple(replace(lot, urgent=False) for lot in scenario.lots))
    found = []

    class Projecting:
        name = "projecting"

        def decide(self, now):
            if now.now >= moment and not found:
                found.append((now.now, now, project(now, policy)))
            return policy.decide(now)

    real = simulate(calm, Projecting())
    if found:
        start, _, future = found[0]
        assert {(r.machine, r.tasks, r.end) for r in future.runs} == {(r.machine, r.tasks, r.end) for r in real.runs if r.end > start or r.start == start}


@settings(max_examples=200, deadline=None)
@given(scenarios(), policies, st.data())
def test_a_projection_is_right_during_a_repair_of_the_expected_length(scenario, policy, data):
    """One breakdown for each machine, which lasts exactly the mean. After all of them have begun, the projection is the future."""
    breakdowns = tuple(Breakdown(m.name, data.draw(st.integers(1, 150)), 40) for m in LITTLE.machines)
    s = replace(scenario, breakdowns=breakdowns, factors={}, interruption=RESUME, lots=tuple(replace(lot, urgent=False) for lot in scenario.lots))
    last, found = max(b.start for b in breakdowns), []

    class Projecting:
        name = "projecting"

        def decide(self, now):
            late_in_a_repair = any(b.start + 30 < now.now < b.start + 40 for b in breakdowns)  # then the estimate is another quarter
            if now.now >= last and not late_in_a_repair and not found:
                found.append((now.now, now, project(now, policy)))
            return policy.decide(now)

    real = simulate(s, Projecting())
    if found:
        start, now, future = found[0]
        assert {(r.machine, r.tasks, r.end) for r in future.runs} == {(r.machine, r.tasks, r.end) for r in real.runs if r.end > start or r.start == start}
        assert all(r.end == now.machines[r.machine].until for r in future.runs if r.tasks == now.machines[r.machine].tasks)


def test_the_expected_end_contains_the_maintenance_only_once():
    s = one([Lot("a", "P", 0, 0, first_step=4)], maintenance=(Window("E1", 50, 60),), breakdowns=(Breakdown("E1", 5, 40),))
    seen = {}

    class Watch(RulePolicy):
        def decide(self, now):
            if now.now:
                seen[now.now] = now.machines["E1"].until, project(now, RulePolicy("FIFO")).runs[-1].end
            return super().decide(now)

    assert simulate(s, Watch("FIFO")).runs[0].end == 65 and seen == {5: (65, 65), 45: (65, 65), 50: (65, 65), 60: (65, 65)}


def test_hidden_times_are_not_shown():
    """The run of 15 minutes takes 21. The observation says 15, and then always one more minute."""
    s = one([Lot("a", "P", 0, 0, first_step=4), Lot("b", "P", 10, 0, first_step=4), Lot("c", "P", 18, 0, first_step=4)], factors={("a", 4): 1.4, ("b", 4): 0.6})
    seen = {}

    class Watch(RulePolicy):
        def decide(self, now):
            seen[now.now] = now.machines["E1"].until
            return super().decide(now)

    assert [(r.start, r.end) for r in simulate(s, Watch("FIFO")).runs] == [(0, 21), (21, 30), (30, 45)]
    assert seen == {0: 0, 10: 15, 18: 19, 21: 21, 30: 30}


def test_a_run_may_end_exactly_when_the_maintenance_starts():
    s = one([Lot("a", "P", 0, 0, first_step=4)], maintenance=(Window("E1", 15, 20),))
    assert simulate(s, RulePolicy("FIFO")).runs[0].start == 0


def test_after_a_destroyed_run_a_lot_is_at_the_end_of_the_queue():
    s = one([Lot("a", "P", 0, 0, first_step=4), Lot("b", "P", 3, 0, first_step=4)], breakdowns=(Breakdown("E1", 5, 20),), interruption=RESTART)
    assert [r.tasks[0][0] for r in simulate(s, RulePolicy("FIFO")).runs] == ["a", "b", "a"]


def test_a_projection_knows_nothing_of_the_breakdown(problem):
    seen = []

    class Watch(RulePolicy):
        def decide(self, now):
            if any(v.state == RUNNING for v in now.lots.values()) and not seen:
                seen.append(project(now, RulePolicy("FIFO")))
            return super().decide(now)

    simulate(problem, Watch("FIFO"))
    assert not any(e.kind in ("breakdown", "urgent") for e in seen[0].events)


def test_the_simulator_and_the_validator_share_no_code():
    import ast
    import inspect

    from fab_scheduling import validator
    used = {n.module for n in ast.walk(ast.parse(inspect.getsource(validator))) if isinstance(n, ast.ImportFrom)}
    assert used <= {"__future__", "collections", "model"} and "unavailable" not in inspect.getsource(validator).split("import")[2:]
    assert Simulator is not None
