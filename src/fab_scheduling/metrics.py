"""What a schedule achieved, calculated from its runs. The simulator is not used here.

Tardiness and on-time delivery count **every** lot, because each simulation goes on until all lots are finished. So do the waiting
times. Cycle times count the lots that came after minute 0 and so passed their whole route in the time of the simulation.
Throughput, work in progress, utilization and queue lengths are measured from minute 0 to ``Scenario.observed``, the last planned
release. This window is the same for every policy, and the lots that are unfinished at its end are counted.
"""
from __future__ import annotations

import math
from collections import defaultdict

from .model import Scenario, Trace, unavailable

Span = tuple[int, int]


def percentile(values: list[float], share: float) -> float:
    """The smallest value that at least this share of all values does not exceed."""
    return sorted(values)[max(0, math.ceil(share * len(values)) - 1)]


def _inside(spans: list[Span], end: int) -> int:
    """Minutes of the spans between 0 and ``end``."""
    return sum(max(0, min(b, end) - max(a, 0)) for a, b in spans)


def level(spans: list[Span]) -> list[tuple[int, int]]:
    """How many spans are open, as steps (minute, number from then on)."""
    changes: dict[int, int] = defaultdict(int)
    for a, b in spans:
        if b > a:
            changes[a] += 1
            changes[b] -= 1
    found, now = [], 0
    for minute in sorted(changes):
        now += changes[minute]
        found.append((minute, now))
    return found


def visits(scenario: Scenario, trace: Trace) -> list[dict]:
    """For every lot and step: when it arrived, when its successful run started and ended, on which machine, and when it waited.

    ``waits`` has more than one part if a breakdown destroyed a run: inside of a machine a lot does not wait.
    """
    done = {task: run for run in trace.runs if run.done for task in run.tasks}
    lost: dict = defaultdict(list)
    for run in trace.runs:
        if not run.done:
            for task in run.tasks:
                lost[task].append((run.start, run.end))
    found = []
    for lot in scenario.lots:
        arrived = lot.release
        for number, step in enumerate(scenario.factory.routes[lot.product]):
            if number >= lot.first_step and (lot.name, number) in done:
                run, waits, since = done[lot.name, number], [], arrived
                for start, end in sorted(lost[lot.name, number]):
                    waits.append((since, start))
                    since = end
                waits.append((since, run.start))
                found.append({"lot": lot.name, "step": number, "group": step.group, "machine": run.machine, "arrived": arrived, "start": run.start, "end": run.end, "waits": waits})
                arrived = run.end
    return found


def queue(scenario: Scenario, trace: Trace, group: str) -> list[tuple[int, int]]:
    """Lots that wait for a machine group, as steps (minute, number from then on)."""
    return level([w for v in visits(scenario, trace) if v["group"] == group for w in v["waits"]])


def busiest(scenario: Scenario) -> str:
    """The group with the most work for each machine. It follows from the problem, so it is the same for every policy."""
    factory, work = scenario.factory, defaultdict(float)
    for lot in scenario.lots:
        for step in factory.routes[lot.product][lot.first_step :]:
            work[step.group] += step.minutes / factory.machine(step.machines[0]).batch / sum(m.group == step.group for m in factory.machines)
    return max(sorted(work), key=work.__getitem__)


def _lots(lots, ends: dict[str, int], routes) -> dict:
    late = [max(0, ends[lot.name] - lot.due) for lot in lots]
    whole = [lot for lot in lots if lot.first_step == 0 and not lot.inside]
    cycle = [ends[lot.name] - lot.release for lot in whole]
    raw = [sum(s.minutes for s in routes[lot.product]) for lot in whole]
    return {"lots": len(lots), "weighted_tardiness": sum(lot.weight * t for lot, t in zip(lots, late)), "mean_tardiness": sum(late) / len(lots), "max_tardiness": max(late),
            "on_time": sum(t == 0 for t in late) / len(lots), "whole_routes": len(whole), "mean_cycle_time": sum(cycle) / len(whole) if whole else None, "p95_cycle_time": percentile(cycle, 0.95) if whole else None,
            "flow_factor": sum(c / r for c, r in zip(cycle, raw)) / len(whole) if whole else None,  # cycle time / pure processing time
            "makespan": max(ends[lot.name] for lot in lots)}


def measure(scenario: Scenario, trace: Trace) -> dict:
    factory, end = scenario.factory, scenario.observed
    every = visits(scenario, trace)
    ends = {v["lot"]: v["end"] for v in every}  # the last visit of each lot
    if len(ends) < len(scenario.lots) or len(every) != sum(len(factory.routes[lot.product]) - lot.first_step for lot in scenario.lots):
        raise ValueError(f"{scenario.name}: not every lot is finished")
    stops = {m.name: unavailable([(w.start, w.end) for w in scenario.maintenance if w.machine == m.name] + [(b.start, b.start + b.minutes) for b in scenario.breakdowns if b.machine == m.name]) for m in factory.machines}
    groups = {}
    for group in dict.fromkeys(m.group for m in factory.machines):
        names = [m.name for m in factory.machines if m.group == group]
        runs = [r for r in trace.runs if r.machine in names]
        standing = sum(_inside([(max(a, r.start), min(b, r.end)) for a, b in stops[r.machine] if a < r.end and b > r.start], end) for r in runs)
        waits = [v for v in every if v["group"] == group]
        own = [r for r in runs if r.start < end]
        groups[group] = {
            "utilization": (_inside([(r.start, r.end) for r in runs], end) - standing) / (end * len(names)),
            "setup_share": _inside([(r.start, min(r.end, r.start + r.setup)) for r in runs], end) / (end * len(names)), "down_share": sum(_inside(stops[n], end) for n in names) / (end * len(names)),
            "mean_queue": _inside([w for v in waits for w in v["waits"]], end) / end, "mean_wait": sum(b - a for v in waits for a, b in v["waits"]) / len(waits) if waits else None,
            "batch": sum(len(r.tasks) for r in own) / len(own) if own else None}
    inside = [(lot.release, ends[lot.name]) for lot in scenario.lots]
    urgent, ordinary = [lot for lot in scenario.lots if lot.urgent], [lot for lot in scenario.lots if not lot.urgent]
    main = busiest(scenario)

    def of(lots) -> dict:
        names = {lot.name for lot in lots}
        there = [v for v in every if v["group"] == main and v["lot"] in names]
        return {**_lots(lots, ends, factory.routes), "bottleneck_wait": sum(b - a for v in there for a, b in v["waits"]) / len(there) if there else None}

    return {
        **of(scenario.lots), "total_cycle_time": sum(ends[lot.name] - lot.release for lot in scenario.lots),
        "ordinary": of(ordinary), "urgent": of(urgent) if urgent else None,
        "observed": end, "finished_in_window": sum(e <= end for e in ends.values()), "unfinished_at_end": sum(r <= end < e for r, e in inside), "throughput_per_day": sum(e <= end for e in ends.values()) / end * 1440,
        "mean_wip": _inside(inside, end) / end, "groups": groups, "bottleneck": main, "bottleneck_queue": groups[main]["mean_queue"],
        "setups": sum(r.setup > 0 for r in trace.runs), "setup_minutes": sum(min(r.setup, r.end - r.start) for r in trace.runs), "runs": len(trace.runs), "destroyed": sum(not r.done for r in trace.runs), "recovery": recovery(scenario, trace)}


def recovery(scenario: Scenario, trace: Trace) -> dict | None:
    """How long after a breakdown the queue of the group is again as short as before. Breakdowns inside the window only."""
    factory, times = scenario.factory, []
    for b in scenario.breakdowns:
        if b.start >= scenario.observed:
            continue
        steps = queue(scenario, trace, factory.machine(b.machine).group)
        before = next((n for minute, n in reversed(steps) if minute < b.start), 0)
        now = next((n for minute, n in reversed(steps) if minute <= b.start + b.minutes), 0)
        back = b.start + b.minutes if now <= before else next((minute for minute, n in steps if minute > b.start + b.minutes and n <= before), None)
        times.append((back if back is not None else max(r.end for r in trace.runs)) - b.start)
    return {"breakdowns": len(times), "mean_minutes": sum(times) / len(times), "longest": max(times)} if times else None
