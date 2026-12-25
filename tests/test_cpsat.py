from dataclasses import replace
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from fab_scheduling.cpsat import Answer, Job, Limits, Operation, PlannedRun, Problem, Unit, solve

from .enumeration import best

ENOUGH = Limits(work=20)
STATES = ("a", "b", "c")
SETUPS = tuple(((p, q), 4 if "c" in (p, q) else 3) for p in STATES for q in STATES if p != q)


def results(problem: Problem, answer: Answer) -> tuple[int, int]:
    """Tardiness and completion times, calculated again from the runs, after a check of every rule."""
    jobs, setups = {j.lot: j for j in problem.jobs}, dict(problem.setups)
    operation = {(j.lot, o.step): o for j in problem.jobs for o in j.operations}
    ends = {}
    for unit in problem.units:
        free, state = max(problem.now, unit.free), unit.setup
        for run in sorted((r for r in answer.runs if r.machine == unit.name), key=lambda r: r.start):
            ops = [operation[t] for t in run.tasks]
            assert len(ops) <= unit.batch and len({(o.family, o.minutes, o.setup) for o in ops}) == 1 and all(unit.name in o.machines for o in ops)
            setup = 0 if not state or not ops[0].setup or state == ops[0].setup else setups[state, ops[0].setup]
            end = run.start + setup + ops[0].minutes
            assert run.start >= free and not any(a < end and b > run.start for a, b in unit.stops)
            free, state = end, ops[0].setup or state
            ends.update(dict.fromkeys(run.tasks, end) | {("start", *t): run.start for t in run.tasks})
    for j in problem.jobs:
        ready = max(problem.now, j.ready)
        for o in j.operations:
            assert ends["start", j.lot, o.step] >= ready
            ready = ends[j.lot, o.step]
    last = {j.lot: ends[j.lot, j.operations[-1].step] for j in problem.jobs}
    assert sum(len(r.tasks) for r in answer.runs) == problem.operations
    return sum(j.weight * max(0, last[j.lot] + j.tail - j.due) for j in jobs.values()), sum(last.values())


@st.composite
def tiny_problems(draw):
    """Up to four lots with up to three steps on a furnace pair, a machine with setups, and two plain machines."""
    minutes = st.integers(1, 9)
    furnace, plain = {f: draw(minutes) for f in "xy"}, ("M1", "M2")
    jobs = []
    for i in range(draw(st.integers(2, 4))):
        operations = []
        for step in range(draw(st.integers(1, 3 if i < 3 else 2))):
            kind = draw(st.sampled_from(["batch", "setup", "plain"]))
            family = draw(st.sampled_from("xy"))
            operations.append(Operation(step, furnace[family], ("F1", "F2"), family=family) if kind == "batch" else Operation(step, draw(minutes), ("S",), setup=draw(st.sampled_from(STATES))) if kind == "setup"
                              else Operation(step, draw(minutes), draw(st.sampled_from([plain, plain[:1], plain[1:]]))))
        jobs.append(Job(f"j{i}", draw(st.integers(0, 12)), draw(st.integers(0, 30)), draw(st.integers(1, 4)), tuple(operations), draw(st.integers(0, 3))))

    def unit(name, batch=1, setup=""):
        at = draw(st.integers(0, 20))
        return Unit(name, batch, draw(st.integers(0, 8)), setup, ((at, at + draw(st.integers(1, 6))),) if draw(st.booleans()) else ())

    return Problem(draw(st.integers(0, 5)), tuple(jobs), (unit("F1", 2), unit("F2", 2), unit("S", 1, draw(st.sampled_from(["", *STATES]))), unit("M1"), unit("M2")), SETUPS)


@settings(max_examples=120, deadline=None)
@given(tiny_problems())
def test_the_optimum_is_the_one_of_a_complete_enumeration(problem):
    late, total, _ = best(problem)
    answer = solve(problem, ENOUGH)
    assert (answer.status, answer.completion_status) == ("OPTIMAL", "OPTIMAL") and answer.gap == 0
    assert (answer.value, answer.completion) == (late, total) == results(problem, answer)


def test_a_known_optimum_by_hand():
    """Weighted tardiness on one machine: 1 | | sum w T with an optimum that no simple order by due date or time finds."""
    data = ((4, 1, 1), (3, 5, 2), (7, 6, 3), (2, 9, 2))  # minutes, due, weight
    jobs = tuple(Job(f"j{i}", 0, d, w, (Operation(0, p, ("M",)),)) for i, (p, d, w) in enumerate(data))
    # 2, 3, 1, 0: ends at 7, 9, 12, 16, late by 1, 0, 7, 15, costs 3 + 0 + 14 + 15
    answer = solve(Problem(0, jobs, (Unit("M"),)), ENOUGH)
    assert answer.status == "OPTIMAL" and answer.value == 32 == best(Problem(0, jobs, (Unit("M"),)))[0]


def test_a_batch_waits_for_a_late_lot_only_if_it_pays():
    def furnace(ready):
        jobs = tuple(Job(f"j{i}", r, 0, 1, (Operation(0, 60, ("F",), family="x"),)) for i, r in enumerate(ready))
        return [(len(r.tasks), r.start) for r in solve(Problem(0, jobs, (Unit("F", 3),)), ENOUGH).runs]

    assert furnace((0, 0, 10)) == [(3, 10)] and furnace((0, 0, 200)) == [(2, 0), (1, 200)]


def test_the_result_does_not_depend_on_the_run_and_the_brake_is_reported():
    jobs = tuple(Job(f"j{i}", i, 20 + 3 * i, 1 + i % 3, tuple(Operation(s, 5 + (i * s) % 7, ("M1", "M2")) for s in range(3))) for i in range(10))
    problem = Problem(0, jobs, (Unit("M1"), Unit("M2")))
    first, second = (solve(problem, Limits(work=0.3)) for _ in range(2))
    assert first.runs == second.runs and first.value == second.value and not first.braked and results(problem, first)[0] == first.value
    assert 0 <= first.bound <= first.value and first.status in ("FEASIBLE", "OPTIMAL")


def test_a_hint_is_used(monkeypatch):
    jobs = tuple(Job(f"j{i}", 0, 5 * i, 1, (Operation(0, 5, ("M",)),)) for i in range(6))
    runs = tuple(PlannedRun("M", ((f"j{i}", 0),), 5 * i) for i in range(6))
    answer = solve(Problem(0, jobs, (Unit("M"),), hint=runs), ENOUGH)
    assert (answer.status, answer.value) == ("OPTIMAL", 30)


def test_an_empty_problem_and_an_impossible_one():
    assert solve(Problem(0, (), (Unit("M"),))).status == "OPTIMAL"
    after = Problem(0, (Job("a", 0, 0, 1, (Operation(0, 5, ("M",)),)),), (Unit("M", stops=((3, 100),)),))
    assert solve(after).value == 105


def test_the_answer_is_never_worse_than_the_hint():
    jobs = tuple(Job(f"j{i}", 0, 10, 1 + i % 4, tuple(Operation(s, 5 + (i * s) % 7, ("M1", "M2")) for s in range(4))) for i in range(12))
    problem = Problem(0, jobs, (Unit("M1"), Unit("M2")))
    good = solve(problem, Limits(work=3))
    again = solve(replace(problem, hint=good.runs), Limits(work=0.02))
    assert again.value <= good.value and again.runs


def public(name: str) -> Problem:
    """Files of OR-Library (machine, minutes) or of SchedulingLab (number of machines, then machine and minutes for each)."""
    lines = [[int(v) for v in line.split()] for line in (Path(__file__).parent / "data" / f"{name}.txt").read_text().splitlines()]
    (count, machines, *_), rows, flexible = lines[0], lines[1:], "data" in name
    jobs = []
    for i, row in enumerate(rows):
        operations, values = [], iter(row)
        if flexible:
            for step in range(next(values)):
                able = [(next(values), next(values)) for _ in range(next(values))]
                assert len({m for _, m in able}) == 1  # my steps take the same time on every machine
                operations.append(Operation(step, able[0][1], tuple(f"M{m}" for m, _ in able)))
        else:
            operations = [Operation(step, minutes, (f"M{machine}",)) for step, (machine, minutes) in enumerate(zip(values, values))]
        jobs.append(Job(f"j{i}", 0, 0, 1, tuple(operations)))
    assert len(jobs) == count
    return Problem(0, tuple(jobs), tuple(Unit(f"M{m}") for m in range(machines + 1)), makespan=True)


@pytest.mark.parametrize("name, optimum", [("ft06", 55), ("mt06-edata", 55), ("mt06-rdata", 47), ("mt06-vdata", 47)])
def test_public_problems_have_the_published_makespan(name, optimum):
    answer = solve(public(name), Limits(work=60))
    assert (answer.status, answer.value) == ("OPTIMAL", optimum)
    assert results(public(name), answer)[1] == answer.completion
