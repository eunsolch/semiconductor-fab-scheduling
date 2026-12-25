import json
import os
import time

import pytest

from fab_scheduling import experiments
from fab_scheduling.experiments import (
    DYNAMIC,
    LOOK_AHEAD,
    ORDER,
    PRIORITY,
    REFERENCE,
    Job,
    Settings,
    expand,
    finished,
    load,
    run,
    work_on,
)
from fab_scheduling.machine import capacity, environment, free_memory, memory_of
from fab_scheduling.metrics import measure
from fab_scheduling.rules import RULES, RuleSettings
from fab_scheduling.scenarios import Case, make
from fab_scheduling.validator import check

FEW = Settings({r: RuleSettings(60, 120) for r in RULES}, work=0.3)
CASE = Case("mini-fab", "combined", 6, 1007)
CALM = {"look": lambda: (80, 0), "say": lambda *_, **__: None}


def test_every_method_gives_a_checked_result_with_its_schedule():
    records = {r["method"]: r for r in work_on(Job(CASE, experiments.METHODS, FEW))}
    assert set(records) == {*RULES, LOOK_AHEAD, ORDER, PRIORITY, DYNAMIC, REFERENCE} and {r["status"] for r in records.values()} == {"completed"}
    s = make(CASE)
    for r in records.values():
        trace = expand(json.loads(json.dumps(r["schedule"])))
        assert check(s, trace) == [] and json.loads(json.dumps(measure(s, trace))) == json.loads(json.dumps(r["metrics"]))
        assert (r["metrics"]["makespan"], r["metrics"]["weighted_tardiness"]) == (r["makespan_validator"], r["tardiness_validator"])
    assert records[ORDER]["plans"] == records[PRIORITY]["plans"] and "plans" not in records["FIFO"] and records[DYNAMIC]["plans"][0]["reason"] == "start"


def test_without_disruptions_the_fixed_plan_is_the_dynamic_one():
    """So these runs are not repeated in the experiments."""
    records = {r["method"]: r["schedule"] for r in work_on(Job(Case("synthetic", "normal", 8, 1007), (ORDER, DYNAMIC, REFERENCE), FEW))}
    assert records[ORDER] == records[DYNAMIC] == records[REFERENCE]


def test_an_interrupted_run_continues_with_what_is_missing(tmp_path):
    out, jobs = tmp_path / "results.jsonl", [Job(Case("mini-fab", "normal", 5, seed), ("FIFO", "EDD"), FEW) for seed in (1001, 1002, 1003)]
    assert run(jobs[:2], out, 2, **CALM) == {"completed": 4}
    lines = out.read_text().splitlines(keepends=True)
    out.write_text("".join(lines[:-1]) + lines[-1][:50])  # as if the power had failed while writing
    assert len(finished(out)) == 3
    assert run(jobs, out, 2, **CALM) == {"completed": 6} and len({r["key"] for r in load(out)}) == 6
    again = out.read_text()
    run(jobs, out, 2, **CALM)
    assert out.read_text() == again
    notes = load(out.with_suffix(".environment.jsonl"))
    assert [n["jobs"] for n in notes if "jobs" in n] == [2, 2, 0] and "concurrency" in notes[1]


def _hang(job, connection):
    time.sleep(60)


def _greedy(job, connection):
    keep = bytearray(os.urandom(1) * 300_000_000)
    time.sleep(60 + len(keep) * 0)


def _die(job, connection):
    os._exit(3)


@pytest.mark.parametrize("child, limits, status", [(_hang, {"seconds": 1.0}, "timed out"), (_greedy, {"memory": 200}, "out of memory"), (_die, {}, "failed")])
def test_failures_are_results_too(tmp_path, monkeypatch, child, limits, status):
    monkeypatch.setattr(experiments, "_child", child)
    assert run([Job(CASE, ("FIFO", "EDD"), FEW)], tmp_path / "r.jsonl", 1, **CALM, **limits) == {status: 2}


def test_an_exception_of_one_method_does_not_stop_the_others(monkeypatch):
    real = experiments.simulate
    monkeypatch.setattr(experiments, "simulate", lambda s, p: (_ for _ in ()).throw(RuntimeError("broken")) if p.name == "SPT" else real(s, p))
    assert [r["status"] for r in work_on(Job(CASE, ("FIFO", "SPT", "EDD"), FEW))] == ["completed", "failed", "completed"]


def test_an_invalid_schedule_is_reported_and_has_no_metrics(monkeypatch):
    monkeypatch.setattr(experiments, "check", lambda s, t: ["something is wrong"])
    record = work_on(Job(CASE, ("FIFO",), FEW))[0]
    assert record["status"] == "invalid" and record["violations"] == ["something is wrong"] and "metrics" not in record


def test_the_number_of_parallel_runs_follows_memory_and_heat():
    assert [capacity(4, m, 0) for m in (80, 30, 22, 12, 5)] == [4, 3, 2, 1, 0]
    assert [capacity(4, 80, h) for h in (None, 0, 1, 2, 3)] == [4, 4, 4, 2, 1] and capacity(2, 80, 0) == 2 and capacity(4, 22, 3) == 1


def test_facts_about_this_computer():
    assert free_memory() is None or 0 <= free_memory() <= 100
    assert memory_of(os.getpid()) > 10 and "ortools" in environment() and not any("/" in str(v) for v in environment().values())
