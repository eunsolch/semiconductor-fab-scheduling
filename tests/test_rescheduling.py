import os
import time
from dataclasses import replace

import pytest
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from fab_scheduling import cpsat
from fab_scheduling.cpsat import Answer, Limits, PlannedRun, solve
from fab_scheduling.model import RESTART, Breakdown, Lot, Scenario, Window
from fab_scheduling.rescheduling import (
    FixedPlanPolicy,
    Follower,
    PlanningPolicy,
    PlanSettings,
    PriorityPolicy,
    Replan,
    Solver,
    as_plan,
    disclosed,
    planned_runs,
    problem_of,
    stability,
    value_of,
)
from fab_scheduling.rules import RULES, RulePolicy, RuleSettings
from fab_scheduling.scenarios import Case, make
from fab_scheduling.simulator import project, simulate
from fab_scheduling.validator import check, recompute

from .test_simulator import LITTLE, scenarios

SMALL = PlanSettings(window=200, interval=90, most=40, limits=Limits(work=0.3))
RULE_LIST = [RulePolicy(r, RuleSettings(30, 45)) for r in RULES]


def dynamic(solver=solve, plan=SMALL, **changes):
    return PlanningPolicy("dynamic", RULE_LIST, replace(plan, **changes), solver)


# --- Any problem ----------------------------------------------------------------------------


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(scenarios(), st.sampled_from(["dynamic", "look-ahead", "order", "priority"]))
def test_every_schedule_of_every_planning_policy_is_valid(scenario, kind):
    policy = {"dynamic": dynamic(), "look-ahead": dynamic(None, use_solver=False), "order": FixedPlanPolicy("order", dynamic()), "priority": FixedPlanPolicy("priority", dynamic(), "priority", RuleSettings(30, 45))}[kind]
    trace = simulate(scenario, policy)
    assert check(scenario, trace) == [] and recompute(scenario, trace)["finished"] == len(scenario.lots)
    assert not [r.fault for r in policy.log if r.fault]


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(scenarios(), st.integers(0, 250), st.integers(1, 80))
def test_rescheduling_does_not_know_the_future(scenario, moment, minutes):
    kept = tuple(b for b in scenario.breakdowns if b.start + b.minutes <= moment)
    new = tuple(Breakdown(m.name, max([moment, *(b.start + b.minutes for b in kept if b.machine == m.name)]) + 1, minutes) for m in LITTLE.machines)
    now = replace(scenario, breakdowns=tuple(b for b in scenario.breakdowns if b in kept or b.start > moment))
    other = replace(now, breakdowns=kept + new, lots=tuple(lot for lot in now.lots if not (lot.urgent and lot.release > moment)) + (Lot("surprise", "P", moment + 1, 0, 9, urgent=True),))
    events = simulate(now, dynamic()).events
    until = min(moment, events[-1].time)
    known = [e for e in events if e.time <= until]
    assert known == [e for e in simulate(other, dynamic()).events if e.time <= until][: len(known)]


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(scenarios(), st.integers(0, 200), st.sampled_from(sorted(RULES)), st.integers(3, 40))
def test_the_model_and_the_simulator_agree(scenario, moment, rule, most):
    """The schedule of a rule is possible in the constraint program, and has the same value there."""
    seen = []

    class Watch(RulePolicy):
        def decide(self, now):
            if now.now >= moment and not seen:
                seen.append(now)
            return super().decide(now)

    simulate(scenario, Watch(rule, RuleSettings(30, 45)))
    assume(seen)
    reference = project(seen[0], RulePolicy(rule, RuleSettings(30, 45)))
    problem = problem_of(seen[0], reference, 500, most)
    if not problem.jobs:
        return
    model = cpsat._Model(problem, Limits())
    model.model.minimize(model.first)
    solver = model.cp.CpSolver()
    solver.parameters.num_workers, solver.parameters.fix_variables_to_their_hinted_value = 1, True
    status = solver.solve(model.model)
    assert solver.status_name(status) == "OPTIMAL" and solver.objective_value == value_of(problem, reference)
    assert cpsat._Best(problem).result[0] == value_of(problem, reference)


# --- Plans ----------------------------------------------------------------------------------


def lots(*steps, product="P"):
    return tuple(Lot("abcdefg"[i], product, 0, 500, first_step=s) for i, s in enumerate(steps))


def test_a_machine_keeps_the_order_of_its_plan_and_starts_early():
    s = Scenario("order", 0, LITTLE, lots(4, 4, 3))
    plan = as_plan([PlannedRun("L", (("c", 3),), 50), PlannedRun("E1", (("b", 4),), 100), PlannedRun("E1", (("c", 4),), 200), PlannedRun("E1", (("a", 4),), 300)])
    runs = [(r.tasks[0][0], r.start) for r in simulate(s, Follower(plan)).runs if r.machine == "E1"]
    assert runs == [("b", 0), ("c", 30), ("a", 45)]  # c first has to come from lithography, and a waits for its turn


def test_an_unplanned_urgent_lot_takes_the_next_free_machine():
    s = Scenario("urgent", 0, LITTLE, (*lots(4, 4), Lot("u", "P", 5, 60, 9, urgent=True, first_step=4)))
    plan = as_plan([PlannedRun("E1", (("a", 4),), 0), PlannedRun("E1", (("b", 4),), 15)])
    assert [r.tasks[0][0] for r in simulate(s, Follower(plan)).runs] == ["a", "u", "b"]


def test_the_two_recoveries_differ_when_a_machine_breaks():
    """a, b and d are planned on E2 and c on E1. E2 breaks during a."""
    s = Scenario("recovery", 0, LITTLE, lots(2, 2, 2, 2, product="Q"), breakdowns=(Breakdown("E2", 5, 100),))
    plan = as_plan([PlannedRun("E2", (("a", 2),), 0), PlannedRun("E2", (("b", 2),), 10), PlannedRun("E2", (("d", 2),), 20), PlannedRun("E1", (("c", 2),), 0)])

    def starts(recovery):
        policy = FixedPlanPolicy("fixed", dynamic(None, use_solver=False), recovery)
        policy.planner.plan = lambda now, reason, old=None: plan
        return {r.tasks[0][0]: (r.machine, r.start) for r in simulate(s, policy).runs}

    assert starts("order") == {"a": ("E2", 0), "c": ("E1", 0), "b": ("E2", 110), "d": ("E2", 120)}
    assert starts("priority")["b"] == ("E1", 10) and starts("priority")["d"] == ("E1", 20)


def test_a_destroyed_run_is_the_next_one_of_its_machine():
    s = Scenario("restart", 0, LITTLE, lots(4, 4), breakdowns=(Breakdown("E1", 5, 20),), interruption=RESTART)
    plan = as_plan([PlannedRun("E1", (("a", 4),), 0), PlannedRun("E1", (("b", 4),), 15)])
    assert [(r.tasks[0][0], r.start, r.done) for r in simulate(s, Follower(plan)).runs] == [("a", 0, False), ("a", 25, True), ("b", 40, True)]


def test_nothing_of_an_old_plan_starts_after_a_new_one():
    """The first plan wants a, then b. A breakdown of another machine brings a new plan, which wants c."""
    s = Scenario("stale", 0, LITTLE, lots(4, 4, 4), breakdowns=(Breakdown("F1", 10, 30),))
    plans = iter([["a", "b", "c"], ["c", "b"], ["b"]])
    policy = dynamic(None, use_solver=False, interval=10**6)
    policy.plan = lambda now, reason, old=None: policy.log.append(Replan(now.now, reason)) or as_plan([PlannedRun("E1", ((n, 4),), 20 * i) for i, n in enumerate(next(plans))])
    assert [r.tasks[0][0] for r in simulate(s, policy).runs] == ["a", "c", "b"]
    assert [(r.time, r.reason) for r in policy.log] == [(0, "start"), (10, "breakdown"), (40, "repaired")]


def test_running_and_finished_steps_are_not_planned_again(problem):
    seen = []

    class Watch(RulePolicy):
        def decide(self, now):
            seen.append(now)
            return super().decide(now)

    simulate(problem, Watch("EDD"))
    now = next(o for o in seen if o.now == 60)
    reference = project(now, RulePolicy("EDD"))
    found = problem_of(now, reference, 10**4, 10**4)
    planned = {(j.lot, o.step) for j in found.jobs for o in j.operations}
    running = {t for m in now.machines.values() for t in m.tasks}
    assert running and not planned & running and planned == {(n, k) for n, v in now.lots.items() for k in range(v.step, len(LITTLE.routes[v.lot.product]))} - running
    assert {j.lot: j.ready for j in found.jobs if j.lot == "w"} == {"w": now.machines["L"].until}  # it is in the broken machine
    assert next(u.free for u in found.units if u.name == "L") == 135 and "hot" not in {j.lot for j in found.jobs}
    assert planned_runs(now, reference) == list(found.hint) and all(j.tail == 0 for j in found.jobs)


def test_the_window_cuts_the_problem_and_keeps_the_rest_as_tail(problem):
    seen = []

    class Watch(RulePolicy):
        def decide(self, now):
            seen.append(now)
            return super().decide(now)

    simulate(problem, Watch("EDD"))
    reference = project(seen[0], RulePolicy("EDD"))
    cut, few = problem_of(seen[0], reference, 60, 10**4), problem_of(seen[0], reference, 10**4, 5)
    assert max(r.start for r in cut.hint) <= 60 and 0 < cut.operations and few.operations <= 5
    end = {t: r.end for r in reference.runs for t in r.tasks}
    assert all(end[j.lot, j.operations[-1].step] + j.tail == end[j.lot, len(LITTLE.routes[next(v.lot.product for n, v in seen[0].lots.items() if n == j.lot)]) - 1] for j in cut.jobs)


def test_stability_by_hand():
    policy = dynamic(None, use_solver=False)
    policy.log = [Replan(0, "start")]
    old = as_plan([PlannedRun("E1", (("a", 4),), 0), PlannedRun("E1", (("b", 4),), 20), PlannedRun("E2", (("c", 2),), 5)])
    new = as_plan([PlannedRun("E1", (("b", 4),), 10), PlannedRun("E1", (("c", 2),), 35), PlannedRun("L", (("d", 1),), 0)])
    policy._compare(old, new)
    assert (policy.log[0].compared, policy.log[0].moved, policy.log[0].shift) == (2, 1, (10 + 30) / 2)
    assert stability(policy.log) == {"plans": 1, "moved_share": 0.5, "mean_shift": 20}


# --- When the solver fails ------------------------------------------------------------------


def _die(connection):
    connection.recv()
    os._exit(1)


def _hang(connection):
    connection.recv()
    time.sleep(60)


@pytest.mark.parametrize("serve, status", [(_die, "CRASHED"), (_hang, "TIMEOUT")])
def test_a_rule_takes_over_when_the_solver_crashes_or_hangs(problem, serve, status):
    with Solver(serve, patience=0.5) as solver:
        policy = dynamic(solver, plan=replace(SMALL, interval=10**6, limits=Limits(work=0.1, seconds=0.5)))
        calm = replace(problem, breakdowns=(), lots=tuple(lot for lot in problem.lots if not lot.urgent))
        trace = simulate(calm, policy)
    assert check(calm, trace) == [] and {r.status for r in policy.log} == {status} and {r.chosen for r in policy.log} <= set(RULES)


@pytest.mark.parametrize("answer, fault", [
    (Answer("INFEASIBLE"), "INFEASIBLE, although"), (Answer("UNKNOWN"), ""), (Answer("ERROR ValueError"), ""), (Answer("FEASIBLE", (), 10**9, 10**8), "a proven bound of 100000000"), (Answer("FEASIBLE", fault="strange"), "strange, although"),
])
def test_wrong_or_missing_answers_are_noticed_and_replaced(problem, answer, fault):
    policy = dynamic(lambda problem, limits: answer)
    trace = simulate(problem, policy)
    assert check(problem, trace) == [] and all(r.fault.startswith(fault) and bool(r.fault) == bool(fault) for r in policy.log) and "solver" not in {r.chosen for r in policy.log}


def test_a_wrong_proof_of_the_real_solver_is_noticed(problem):
    """The solver gets a harder problem: every lot is ready 500 minutes later. Its proof cannot be right for the real one."""
    def wrong(p, limits):
        return solve(replace(p, jobs=tuple(replace(j, ready=j.ready + 500) for j in p.jobs), hint=()), Limits(work=3))

    policy = dynamic(wrong)
    trace = simulate(problem, policy)
    assert check(problem, trace) == [] and "a proven bound" in policy.log[0].fault


def test_a_plan_that_is_not_better_is_not_used(problem):
    policy = dynamic(lambda problem, limits: Answer("FEASIBLE", problem.hint, 10**9))  # says that it is perfect, but it is the reference
    simulate(problem, policy)
    assert "solver" not in {r.chosen for r in policy.log}


def test_the_solver_in_its_own_process_gives_the_same_answer(problem):
    with Solver() as solver:
        policies = dynamic(solver), dynamic(solve)
        traces = [simulate(problem, p) for p in policies]
    assert traces[0] == traces[1] and any(r.status == "OPTIMAL" for r in policies[0].log)


# --- Full knowledge -------------------------------------------------------------------------


@pytest.mark.parametrize("case", [Case("mini-fab", "combined", 10, 1005), Case("synthetic", "combined", 10, 1005)])
def test_a_schedule_with_full_knowledge_is_possible_in_the_real_scenario(case):
    s = make(case)
    known = disclosed(s)
    seen = []

    class Watch(RulePolicy):
        def decide(self, now):
            seen.append(now)
            return super().decide(now)

    trace = simulate(known, Watch("EDD"))
    urgent = {lot.name for lot in s.lots if lot.urgent}
    assert not known.breakdowns and known.lots == s.lots and urgent and urgent <= set(seen[0].lots) and not any(e.kind == "urgent" for e in trace.events)
    assert check(s, trace) == [] and recompute(s, trace)["weighted_tardiness"] == recompute(known, trace)["weighted_tardiness"]


def test_overlapping_maintenance_and_breakdown_are_one_window():
    s = Scenario("overlap", 0, LITTLE, lots(4), (Window("E1", 10, 30),), (Breakdown("E1", 20, 25), Breakdown("E1", 60, 5)))
    assert disclosed(s).maintenance == (Window("E1", 10, 45), Window("E1", 60, 65))


def test_the_weight_of_a_lot_does_not_change_a_plan_of_priorities():
    s = Scenario("weights", 0, LITTLE, (Lot("a", "P", 0, 500, 1, first_step=4), Lot("b", "P", 0, 500, 9, first_step=4)))
    plan = as_plan([PlannedRun("E1", (("a", 4),), 0), PlannedRun("E1", (("b", 4),), 15)])
    assert [r.tasks[0][0] for r in simulate(s, PriorityPolicy(plan, RuleSettings(by_weight=True))).runs] == ["a", "b"]
