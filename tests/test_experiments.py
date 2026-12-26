import json
import multiprocessing
import os
import signal
import time
from pathlib import Path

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


def _second_hangs(job, connection):
    for record in experiments.results(job):
        if record["method"] == "EDD":
            time.sleep(60)
        connection.send(record)


def test_only_the_method_that_fails_is_a_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(experiments, "_child", _second_hangs)
    out = tmp_path / "r.jsonl"
    assert run([Job(CASE, ("FIFO", "EDD", "CR"), FEW)], out, 1, seconds=2.0, **CALM) == {"completed": 2, "timed out": 1}
    assert {r["method"]: r["status"] for r in load(out)} == {"FIFO": "completed", "EDD": "timed out", "CR": "completed"}


def test_the_time_limit_does_not_count_the_sleep_of_the_computer(tmp_path, monkeypatch):
    jump = iter(range(0, 10**9, 7200))
    monkeypatch.setattr(experiments.time, "time", lambda: float(next(jump)))
    assert run([Job(CASE, ("FIFO",), FEW)], tmp_path / "r.jsonl", 1, **CALM) == {"completed": 1}


def test_results_with_other_settings_are_not_mixed(tmp_path):
    out = tmp_path / "r.jsonl"
    run([Job(CASE, ("FIFO",), FEW)], out, 1, **CALM)
    other = Settings({**FEW.rules, "FIFO": RuleSettings(0, 0)}, work=0.3)
    with pytest.raises(ValueError, match="other settings"):
        run([Job(CASE, ("FIFO",), other)], out, 1, **CALM)
    assert load(out)[0]["settings"] == FEW.mark != other.mark and load(out)[0]["commit"]


def test_a_fixed_plan_has_no_changes_to_report():
    records = {r["method"]: r["stability"] for r in work_on(Job(CASE, (ORDER, LOOK_AHEAD), FEW))}
    assert records[ORDER] == {"plans": 1, "moved_share": None, "mean_shift": None} and records[LOOK_AHEAD]["plans"] > 1


def _write_and_wait(job, connection):
    Path(job.label).write_text(str(os.getpid()))
    time.sleep(60)


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _runner(folder):
    experiments._child = _write_and_wait
    run([Job(CASE, ("FIFO",), FEW, label=str(folder / "pid"))], folder / "r.jsonl", 1, **CALM)


def test_nothing_goes_on_after_the_end_of_the_program(tmp_path):
    runner = multiprocessing.get_context("spawn").Process(target=_runner, args=(tmp_path,))
    runner.start()
    until = time.monotonic() + 20
    while not (tmp_path / "pid").exists() and time.monotonic() < until:
        time.sleep(0.05)
    time.sleep(0.1)
    child = int((tmp_path / "pid").read_text())
    assert _alive(child)
    runner.terminate()
    runner.join(10)
    assert not _alive(child) and not runner.is_alive()


def _half_a_message(job, connection):
    os.write(connection.fileno(), (100_000).to_bytes(4, "big") + b"x" * 1000)
    os._exit(9)


def test_a_job_that_dies_while_it_sends_is_one_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(experiments, "_child", _half_a_message)
    assert run([Job(CASE, ("FIFO", "EDD"), FEW)], tmp_path / "r.jsonl", 1, **CALM) == {"failed": 2}


def _runner_without_nohup(folder):
    signal.signal(signal.SIGHUP, signal.SIG_DFL)  # also if the tests themselves were started with nohup
    _runner(folder)


def _runner_with_nohup(folder):
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    _runner(folder)


@pytest.mark.parametrize("start, goes_on", [(_runner_without_nohup, False), (_runner_with_nohup, True)])
def test_a_closed_terminal_ends_a_run_unless_nohup_forbids_it(tmp_path, start, goes_on):
    runner = multiprocessing.get_context("spawn").Process(target=start, args=(tmp_path,))
    runner.start()
    until = time.monotonic() + 20
    while not (tmp_path / "pid").exists() and time.monotonic() < until:
        time.sleep(0.05)
    os.kill(runner.pid, signal.SIGHUP)
    runner.join(3)
    assert runner.is_alive() == goes_on
    runner.terminate()
    runner.join(10)
    assert not runner.is_alive() and not _alive(int((tmp_path / "pid").read_text()))
