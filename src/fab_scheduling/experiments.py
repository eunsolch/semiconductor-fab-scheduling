"""Many simulations, each in a process of its own, with limits of time and memory. The order of the results plays no role.

A job is one problem and the methods that share work: all rules, or the two recoveries of one plan. Every result is written at once,
so the same command continues after an interruption. Nothing is left out: a run that fails, takes too long, needs too much memory or
breaks a rule of the validator is a result, too.

How many jobs run at the same time follows the free memory and the thermal state (``machine.capacity``). This cannot change a result:
the solver has one worker and a limit of work, not of time.
"""
from __future__ import annotations

import json
import multiprocessing
import time
import traceback
from collections.abc import Iterable
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from . import machine
from .cpsat import Limits
from .metrics import measure
from .model import Run, Scenario, Trace
from .rescheduling import FixedPlanPolicy, PlanningPolicy, PlanSettings, Solver, as_records, disclosed, stability
from .rules import RULES, RulePolicy, RuleSettings
from .scenarios import Case, make
from .simulator import simulate
from .validator import check, recompute

LOOK_AHEAD, ORDER, PRIORITY, DYNAMIC, REFERENCE = "look-ahead", "plan-order", "plan-priority", "dynamic", "full-knowledge"
METHODS = (*RULES, LOOK_AHEAD, ORDER, PRIORITY, DYNAMIC, REFERENCE)
MEMORY_MB, SECONDS = 3000, 3600  # a job that needs more is stopped


@dataclass(frozen=True)
class Settings:
    """What the pilot has chosen for one kind of scenario."""

    rules: dict[str, RuleSettings]
    window: int = 1440
    interval: int = 480
    most: int = 160
    work: float = 2.0
    workers: int = 1

    def plan(self, use_solver: bool = True) -> PlanSettings:
        return PlanSettings(self.window, self.interval, self.most, Limits(work=self.work, workers=self.workers), use_solver)

    def policies(self) -> list[RulePolicy]:
        return [RulePolicy(name, self.rules.get(name)) for name in RULES]


def chosen(factory: str, kind: str) -> Settings:
    """The settings from the pilot, which are part of the package (``settings.json``, written by ``benchmarks.pilot``)."""
    found = json.loads((Path(__file__).parent / "settings.json").read_text(encoding="utf-8"))
    return Settings({name: RuleSettings(**values) for name, values in found["rules"][factory][kind].items()}, **found["planning"][factory])


@dataclass(frozen=True)
class Job:
    case: Case
    methods: tuple[str, ...]
    settings: Settings
    label: str = ""  # names a change of the settings in a sensitivity analysis

    def key(self, method: str) -> str:
        return f"{self.case.name}/{method}" + (f"/{self.label}" if self.label else "")


def compact(trace: Trace) -> list:
    """A schedule as short lists: machine, start, setup, end, done, and the tasks."""
    return [[r.machine, r.start, r.setup, r.end, int(r.done), [list(t) for t in r.tasks]] for r in trace.runs]


def expand(rows: list) -> Trace:
    return Trace(tuple(Run(m, tuple((name, step) for name, step in tasks), start, setup, end, bool(done)) for m, start, setup, end, done, tasks in rows), ())


def outcome(scenario: Scenario, method: str, settings: Settings, solver: Solver | None, plan: dict) -> tuple[Trace, list]:
    """Simulates one method. ``plan`` carries the first plan from one recovery to the other."""
    if method in RULES:
        return simulate(scenario, RulePolicy(method, settings.rules.get(method))), []
    rules = settings.policies()
    if method == LOOK_AHEAD:
        policy = PlanningPolicy(method, rules, settings.plan(use_solver=False))
        return simulate(scenario, policy), policy.log
    planner = PlanningPolicy(method, rules, settings.plan(), solver)
    if method == DYNAMIC:
        return simulate(scenario, planner), planner.log
    if method == REFERENCE:
        return simulate(disclosed(scenario), planner), planner.log
    if method not in (ORDER, PRIORITY):
        raise ValueError(f"unknown method {method}")
    policy = FixedPlanPolicy(method, planner, "order" if method == ORDER else "priority", settings.rules.get("ATC"))
    policy.first = plan.get("first")
    trace = simulate(scenario, policy)
    plan.setdefault("first", policy.first)
    plan.setdefault("log", planner.log)
    return trace, plan["log"]


def work_on(job: Job) -> list[dict]:
    """All methods of a job on the same problem, checked by the validator, with their metrics."""
    scenario, found, plan = make(job.case), [], {}
    needs_solver = any(m in (ORDER, PRIORITY, DYNAMIC, REFERENCE) for m in job.methods)
    with Solver() as solver:
        for method in job.methods:
            began = time.perf_counter()
            record = {"key": job.key(method), "case": asdict(job.case), "method": method, "label": job.label}
            try:
                trace, log = outcome(scenario, method, job.settings, solver if needs_solver else None, plan)
            except Exception as error:
                found.append({**record, "status": "failed", "error": f"{type(error).__name__}: {error}", "where": traceback.format_exc().splitlines()[-3:-1]})
                continue
            seconds = time.perf_counter() - began
            problems = check(scenario, trace)
            record |= {"status": "invalid" if problems else "completed", "violations": problems[:20], "seconds": round(seconds, 3), "schedule": compact(trace)}
            if not problems:
                record |= {"metrics": measure(scenario, trace), "makespan_validator": recompute(scenario, trace)["makespan"], "tardiness_validator": recompute(scenario, trace)["weighted_tardiness"]}
            if log:
                record |= {"stability": stability(log), "plans": as_records(log)}
            found.append(record)
    return found


def _child(job: Job, connection) -> None:
    try:
        connection.send(work_on(job))
    except Exception as error:
        connection.send(f"{type(error).__name__}: {error}")


def _failure(job: Job, status: str, error: str) -> list[dict]:
    return [{"key": job.key(m), "case": asdict(job.case), "method": m, "label": job.label, "status": status, "error": error} for m in job.methods]


def finished(path: Path) -> set[str]:
    """Keys of all results in the file. A line that was cut off by an interruption is removed."""
    if not path.exists():
        return set()
    lines, keys = path.read_text(encoding="utf-8").splitlines(keepends=True), set()
    if lines and not lines[-1].endswith("\n"):
        path.write_text("".join(lines[:-1]), encoding="utf-8")
        lines.pop()
    for line in lines:
        keys.add(json.loads(line)["key"])
    return keys


def run(jobs: Iterable[Job], out: Path, most: int = 4, *, seconds: float = SECONDS, memory: float = MEMORY_MB, say=print, look=None) -> dict:
    """Runs what is missing in ``out`` and returns how the results are distributed over the states."""
    look = look or (lambda: (machine.free_memory(), machine.thermal_state()))
    out.parent.mkdir(parents=True, exist_ok=True)
    known = finished(out)
    waiting = [j for j in jobs if any(j.key(m) not in known for m in j.methods)]
    waiting = [replace(j, methods=tuple(m for m in j.methods if j.key(m) not in known)) for j in waiting]
    context, active, total, done = multiprocessing.get_context("spawn"), {}, len(waiting), 0
    starts, history, last, began = out.with_suffix(".environment.jsonl"), [], None, time.time()
    with starts.open("a", encoding="utf-8") as file:
        file.write(json.dumps({"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": machine.commit(), "environment": machine.environment(), "jobs": total, "most": most}) + "\n")
    waiting.reverse()
    try:
        with out.open("a", encoding="utf-8") as file:
            while waiting or active:
                free, heat = look()
                allowed = machine.capacity(most, free, heat)
                if not active and waiting:
                    allowed = max(allowed, 1)  # it always goes on, if only with one
                if allowed != last:
                    history.append({"seconds": round(time.time() - began), "allowed": allowed, "free_memory": free, "thermal": heat, "swap_mb": machine.swap_mb()})
                    last = allowed
                while waiting and len(active) < allowed:
                    job = waiting.pop()
                    mine, other = context.Pipe(duplex=False)
                    process = context.Process(target=_child, args=(job, other))
                    process.start()
                    other.close()
                    active[process.pid] = [job, process, mine, time.time(), 0.0]
                time.sleep(0.05)
                for pid, entry in list(active.items()):
                    job, process, connection, started, peak = entry
                    found = None
                    if connection.poll():
                        try:
                            found = connection.recv()
                        except EOFError:
                            found = "the process ended without a result"
                        if isinstance(found, str):
                            found = _failure(job, "failed", found)
                    elif not process.is_alive():
                        found = _failure(job, "failed", f"the process ended with code {process.exitcode}")
                    elif time.time() - started > seconds:
                        found = _failure(job, "timed out", f"more than {seconds:.0f} seconds")
                    elif int(20 * (time.time() - started)) % 20 == 0:  # about once in a second
                        entry[4] = peak = max(peak, machine.memory_of(pid))
                        if peak > memory:
                            found = _failure(job, "out of memory", f"more than {memory:.0f} MB")
                    if found is None:
                        continue
                    for child in _family(pid):
                        _stop(child)
                    process.kill()
                    process.join()
                    connection.close()
                    del active[pid]
                    done += 1
                    for record in found:
                        file.write(json.dumps({**record, "peak_mb": round(peak)}, ensure_ascii=False) + "\n")
                    file.flush()
                    if done % 25 == 0 or done == total:
                        say(f"{done} of {total} jobs, {time.time() - began:.0f} s, {len(active)} running, free memory {free}%, thermal {heat}", flush=True)
    finally:
        for pid, (_, process, *_) in active.items():
            for child in _family(pid):
                _stop(child)
            process.kill()
        with starts.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"ended": datetime.now(timezone.utc).isoformat(timespec="seconds"), "seconds": round(time.time() - began), "jobs_done": done, "concurrency": history}) + "\n")
    states: dict[str, int] = {}
    for line in out.read_text(encoding="utf-8").splitlines():
        status = json.loads(line)["status"]
        states[status] = states.get(status, 0) + 1
    return states


def _family(pid: int) -> list[int]:
    """The children of a process: its solver."""
    table = [tuple(map(int, line.split())) for line in machine.output("ps", "-axo", "pid=,ppid=").splitlines()]
    return [child for child, parent in table if parent == pid]


def _stop(pid: int) -> None:
    import os
    import signal

    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
