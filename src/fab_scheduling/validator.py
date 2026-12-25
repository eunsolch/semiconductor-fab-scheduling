"""Is a schedule possible, and what are its results? Written without a look at how schedules are made.

This module knows only the data classes. It does not use the simulator, the rules or the optimization, and it recalculates the end
of every run, every setup and every result by itself. An empty list from ``check`` means that no violation was found.
"""
from __future__ import annotations

from collections import defaultdict

from .model import RESTART, Run, Scenario, Trace


def _joined(times: list[tuple[int, int]]) -> list[tuple[int, int]]:
    found: list[list[int]] = []
    for start, end in sorted(times):
        if found and start <= found[-1][1]:
            found[-1][1] = max(found[-1][1], end)
        else:
            found.append([start, end])
    return [(a, b) for a, b in found]


def _end_of_work(start: int, minutes: int, stops: list[tuple[int, int]]) -> int:
    """When ``minutes`` of work are done, if work stands still during every stop."""
    now, left = start, minutes
    for a, b in stops:
        if b <= now:
            continue
        if now + left <= a:
            break
        left -= max(0, a - now)
        now = b
    return now + left


def check(scenario: Scenario, trace: Trace) -> list[str]:
    """Every violated rule in words."""
    factory, problems = scenario.factory, []
    lots, machines = {lot.name: lot for lot in scenario.lots}, {m.name: m for m in factory.machines}
    maintenance, broken = defaultdict(list), defaultdict(list)
    for w in scenario.maintenance:
        maintenance[w.machine].append((w.start, w.end))
    for b in scenario.breakdowns:
        broken[b.machine].append((b.start, b.start + b.minutes))

    # Each run by itself
    possible: list[Run] = []
    for run in trace.runs:
        where = f"{run.machine} at {run.start}"
        if not all(isinstance(v, int) for v in (run.start, run.setup, run.end)):
            problems.append(f"{where}: times must be whole minutes")
            continue
        if run.machine not in machines:
            problems.append(f"{where}: unknown machine {run.machine}")
            continue
        if not run.tasks:
            problems.append(f"{where}: no lots")
            continue
        steps = []
        for name, number in run.tasks:
            if name not in lots:
                problems.append(f"{where}: unknown lot {name}")
            elif not 0 <= number < len(factory.routes[lots[name].product]):
                problems.append(f"{name}: there is no step {number}")
            else:
                steps.append(factory.routes[lots[name].product][number])
                if number < lots[name].first_step:
                    problems.append(f"{name}: step {number} is not part of this problem")
                if run.start < lots[name].release:
                    problems.append(f"{name}: starts at {run.start}, before its release at {lots[name].release}")
                if run.machine not in steps[-1].machines:
                    problems.append(f"{where}: {run.machine} is not eligible for step {number} of {name}")
        if len(steps) < len(run.tasks):
            continue
        if len(run.tasks) > machines[run.machine].batch:
            problems.append(f"{where}: {len(run.tasks)} lots, but there is room for {machines[run.machine].batch}")
        if len({name for name, _ in run.tasks}) < len(run.tasks):
            problems.append(f"{where}: the same lot twice")
        if len({s.family for s in steps}) > 1 or len({(s.minutes, s.setup) for s in steps}) > 1:
            problems.append(f"{where}: different families in one batch")
        possible.append(run)

    # Each machine: order, setups, availability, and the end of every run
    for name in machines:
        state, before = "", None
        planned = _joined(maintenance[name])
        stops = _joined(maintenance[name] + broken[name])
        for run in sorted((r for r in possible if r.machine == name), key=lambda r: (r.start, r.end)):
            where = f"{name} at {run.start}"
            if before and run.start < before.end:
                problems.append(f"{name}: the runs at {before.start} and {run.start} overlap")
            lot, number = run.tasks[0]
            step = factory.routes[lots[lot].product][number]
            setup = factory.setups[state, step.setup] if state and step.setup and state != step.setup else 0
            if run.setup != setup:
                problems.append(f"{where}: setup of {run.setup} instead of {setup}")
            state, before = step.setup or state, run
            work = setup + step.minutes
            if any(a <= run.start < b for a, b in stops):
                problems.append(f"{where}: starts while the machine is unavailable")
            coming = next((a for a, b in planned if a >= run.start), None)
            if coming is not None and run.start + work > coming:
                problems.append(f"{where}: does not fit before the maintenance at {coming}")
            shares = [scenario.factors.get(task, 1.0) for task in run.tasks]
            real = setup + (max(1, round(step.minutes * sum(shares) / len(shares))) if scenario.factors else step.minutes)
            planned_end = _end_of_work(run.start, real, planned)  # a hidden longer time can reach into the maintenance
            hit = min((a for a, _ in broken[name] if run.start < a < planned_end), default=None) if scenario.interruption == RESTART else None
            end = hit if hit is not None else _end_of_work(run.start, real, stops)
            if run.end != end:
                problems.append(f"{where}: ends at {run.end} instead of {end}")
            if run.done != (hit is None):
                problems.append(f"{where}: counts as {'done' if run.done else 'destroyed'}, which is wrong")

    # Each lot: every step once, in order
    visits = defaultdict(list)
    for run in possible:
        for name, number in run.tasks:
            visits[name].append((run.start, run.end, number, run.done))
    for name, lot in lots.items():
        history, last = sorted(visits[name]), len(factory.routes[lot.product])
        for number in range(lot.first_step, last):
            times = sum(1 for v in history if v[2] == number and v[3])
            if times != 1:
                problems.append(f"{name}: step {number} is " + ("missing" if not times else "done twice"))
        for (_, end, number, done), (start, _, following, _) in zip(history, history[1:]):
            if start < end:
                problems.append(f"{name}: step {following} starts at {start}, before step {number} has ended")
            elif following != number + done:
                problems.append(f"{name}: step {following} follows step {number}")
    return problems


def recompute(scenario: Scenario, trace: Trace) -> dict:
    """Completion times, makespan and tardiness, from the runs alone."""
    completion: dict[str, int] = {}
    for lot in scenario.lots:
        last = len(scenario.factory.routes[lot.product]) - 1
        ends = [r.end for r in trace.runs if r.done and (lot.name, last) in r.tasks]
        if ends:
            completion[lot.name] = max(ends)
    tardiness = {lot.name: max(0, completion[lot.name] - lot.due) for lot in scenario.lots if lot.name in completion}
    return {"finished": len(completion), "completion": completion, "makespan": max(completion.values(), default=0), "tardiness": tardiness,
            "weighted_tardiness": sum(lot.weight * tardiness[lot.name] for lot in scenario.lots if lot.name in tardiness)}
