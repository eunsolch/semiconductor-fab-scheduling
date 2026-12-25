"""Many simulations, each in a process of its own, with limits of time and memory. The order of the results plays no role.

A job is one problem and the methods that share work: all rules, or the two recoveries of one plan. The result of each method is
written at once, so the same command continues after an interruption. The limits hold for each method. Nothing is left out: a run that fails, takes too long, needs too much memory or
breaks a rule of the validator is a result, too.

How many jobs run at the same time follows the free memory and the thermal state (``machine.capacity``). This cannot change a result:
the solver has one worker and a limit of work, not of time.
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing
import os
import signal
import sys
import time
import traceback
from collections.abc import Iterable, Iterator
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

    @property
    def mark(self) -> str:
        """A short name for exactly these settings. Results with different marks never stand in one file under the same key."""
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()[:12]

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


def _record(job: Job, method: str) -> dict:
    return {"key": job.key(method), "case": asdict(job.case), "method": method, "label": job.label, "settings": job.settings.mark}


def results(job: Job) -> Iterator[dict]:
    """One method after the other on the same problem, each checked by the validator, with its metrics."""
    scenario, plan = make(job.case), {}
    needs_solver = any(m in (ORDER, PRIORITY, DYNAMIC, REFERENCE) for m in job.methods)
    with Solver() as solver:
        for method in job.methods:
            began = time.perf_counter()
            record = _record(job, method)
            try:
                trace, log = outcome(scenario, method, job.settings, solver if needs_solver else None, plan)
            except Exception as error:
                yield {**record, "status": "failed", "error": f"{type(error).__name__}: {error}", "where": [line.strip().replace(str(Path(__file__).parent), "") for line in traceback.format_exc().splitlines()[-3:-1]]}
                continue
            seconds = time.perf_counter() - began
            problems = check(scenario, trace)
            record |= {"status": "invalid" if problems else "completed", "violations": problems[:20], "seconds": round(seconds, 3), "schedule": compact(trace)}
            if not problems:
                record |= {"metrics": measure(scenario, trace), "makespan_validator": recompute(scenario, trace)["makespan"], "tardiness_validator": recompute(scenario, trace)["weighted_tardiness"]}
            if log:
                never = method in (ORDER, PRIORITY)  # their log belongs to the calculation of the first plan, which nothing replaces
                record |= {"stability": {"plans": 1, "moved_share": None, "mean_shift": None} if never else stability(log), "plans": as_records(log)}
            yield record


def work_on(job: Job) -> list[dict]:
    return list(results(job))


def _child(job: Job, connection) -> None:
    for record in results(job):
        connection.send(record)


def _raise(number, frame) -> None:
    raise SystemExit(f"stopped by signal {number}")


def finished(path: Path) -> dict[str, str]:
    """{key: mark of the settings} of all results in the file. A line that was cut off by an interruption is removed."""
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines.pop()
        path.write_text("".join(lines), encoding="utf-8")
    return {r["key"]: r["settings"] for r in map(json.loads, lines)}


@dataclass
class _Active:
    job: Job
    process: multiprocessing.Process
    connection: object
    since: float  # start of the present method
    looked: float
    number: int = 0  # of the present method
    peak: float = 0.0


def run(jobs: Iterable[Job], out: Path, most: int = 4, *, seconds: float = SECONDS, memory: float = MEMORY_MB, say=print, look=None) -> dict:
    """Runs what is missing in ``out`` and returns how the results are distributed over the states."""
    look = look or (lambda: (machine.free_memory(), machine.thermal_state()))
    out.parent.mkdir(parents=True, exist_ok=True)
    known, waiting, version = finished(out), [], machine.commit()
    for job in jobs:
        for method in job.methods:
            if known.get(job.key(method), job.settings.mark) != job.settings.mark:
                raise ValueError(f"{out.name} contains {job.key(method)} with other settings. Use another file")
        if missing := tuple(m for m in job.methods if job.key(m) not in known):
            waiting.append(replace(job, methods=missing))
    context, active, total, done = multiprocessing.get_context("spawn"), [], len(waiting), 0
    notes, history, last, began = out.with_suffix(".environment.jsonl"), [], None, time.monotonic()
    now = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")  # noqa: E731
    with notes.open("a", encoding="utf-8") as file:
        used = {j.settings.mark: asdict(j.settings) for j in waiting}
        file.write(json.dumps({"time": now(), "commit": version, "environment": machine.environment(), "jobs": total, "most": most, "settings": used}) + "\n")
    waiting.reverse()
    ends = [s for s in (signal.SIGTERM, signal.SIGHUP) if s == signal.SIGTERM or signal.getsignal(s) != signal.SIG_IGN]  # nohup ignores SIGHUP
    before = {s: signal.signal(s, _raise) for s in ends}  # so that no job is left behind
    if sys.platform == "darwin":  # the Mac stays awake as long as this process lives
        os.spawnlp(os.P_NOWAIT, "caffeinate", "caffeinate", "-i", "-w", str(os.getpid()))
    try:
        with out.open("a", encoding="utf-8") as file:

            def write(entry: _Active, record: dict) -> None:
                file.write(json.dumps({**record, "commit": version, "peak_mb": round(entry.peak)}, ensure_ascii=False) + "\n")
                file.flush()

            while waiting or active:
                free, heat = look()
                allowed = machine.capacity(most, free, heat)
                if not active and waiting:
                    allowed = max(allowed, 1)  # it always goes on, if only with one
                if allowed != last:
                    history.append({"seconds": round(time.monotonic() - began), "allowed": allowed, "free_memory": free, "thermal": heat, "swap_mb": machine.swap_mb()})
                    last = allowed
                while waiting and len(active) < allowed:
                    job = waiting.pop()
                    mine, other = context.Pipe(duplex=False)
                    process = context.Process(target=_child, args=(job, other))
                    process.start()
                    other.close()
                    active.append(_Active(job, process, mine, time.monotonic(), time.monotonic()))
                time.sleep(0.02)
                for entry in list(active):
                    alive, failure = entry.process.is_alive(), None  # before the pipe is read, so that no last result is missed
                    while entry.number < len(entry.job.methods) and entry.connection.poll():
                        try:
                            write(entry, entry.connection.recv())
                        except (EOFError, OSError):  # OSError: it ended in the middle of a message
                            break
                        entry.number, entry.since = entry.number + 1, time.monotonic()
                    if entry.number < len(entry.job.methods):
                        if time.monotonic() - entry.looked > 1:
                            entry.looked = time.monotonic()
                            entry.peak = max(entry.peak, machine.memory_of(entry.process.pid))
                        if not alive:
                            failure = "failed", f"the process ended with code {entry.process.exitcode}"
                        elif time.monotonic() - entry.since > seconds:
                            failure = "timed out", f"more than {seconds:.0f} seconds"
                        elif entry.peak > memory:
                            failure = "out of memory", f"more than {memory:.0f} MB"
                        if failure is None:
                            continue
                        write(entry, {**_record(entry.job, entry.job.methods[entry.number]), "status": failure[0], "error": failure[1]})
                        if rest := entry.job.methods[entry.number + 1 :]:  # the others get a process of their own
                            waiting.append(replace(entry.job, methods=rest))
                            total += 1
                    _end(entry.process)
                    entry.connection.close()
                    active.remove(entry)
                    done += 1
                    if done % 25 == 0 or done == total:
                        say(f"{done} of {total} jobs, {time.monotonic() - began:.0f} s, {len(active)} running, free memory {free}%, thermal {heat}", flush=True)
    finally:
        for entry in active:
            _end(entry.process)
        for number, handler in before.items():
            signal.signal(number, handler)
        with notes.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"ended": now(), "seconds": round(time.monotonic() - began), "jobs_done": done, "concurrency": history}) + "\n")
    states: dict[str, int] = {}
    for record in load(out):
        states[record["status"]] = states.get(record["status"], 0) + 1
    return states


def _end(process) -> None:
    """Stops a job together with its solver."""
    table = [tuple(map(int, line.split())) for line in machine.output("ps", "-axo", "pid=,ppid=").splitlines()] if process.is_alive() else []
    for child in [pid for pid, parent in table if parent == process.pid]:
        try:
            os.kill(child, signal.SIGKILL)
        except OSError:
            pass
    process.kill()
    process.join()


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
