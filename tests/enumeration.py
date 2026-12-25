"""The best possible schedule of a tiny problem, found by trying all of them. It shares nothing with the constraint program.

Every schedule in which no run can start earlier without a change of the order is built, run by run. One of them is optimal, because
an earlier end of a lot is never worse. The setup times fulfil the triangle inequality, so an idle detour never helps.
"""
from __future__ import annotations

from itertools import combinations

from fab_scheduling.cpsat import Problem


def best(problem: Problem) -> tuple[int, int, int]:
    """(smallest weighted tardiness, smallest sum of completion times among those schedules, smallest makespan of all schedules)"""
    setups = dict(problem.setups)
    jobs, units = problem.jobs, problem.units
    found, shortest, seen = [(10**9, 10**9)], [10**9], set()

    def begin(unit, earliest, minutes):
        while True:
            hit = next(((a, b) for a, b in unit.stops if a < earliest + minutes and b > earliest), None)
            if hit is None:
                return earliest
            earliest = hit[1]

    def extend(at: tuple[int, ...], ready: tuple[int, ...], free: tuple[int, ...], state: tuple[str, ...]):
        if (at, ready, free, state) in seen:
            return
        seen.add((at, ready, free, state))
        if all(i == len(j.operations) for i, j in zip(at, jobs)):
            late = sum(j.weight * max(0, r + j.tail - j.due) for r, j in zip(ready, jobs))
            found[0] = min(found[0], (late, sum(ready)))
            shortest[0] = min(shortest[0], max(ready))
            return
        open_jobs = [k for k, j in enumerate(jobs) if at[k] < len(j.operations)]
        for u, unit in enumerate(units):
            able = [k for k in open_jobs if unit.name in jobs[k].operations[at[k]].machines]
            for size in range(1, unit.batch + 1):
                for group in combinations(able, size):
                    ops = [jobs[k].operations[at[k]] for k in group]
                    if len({o.family for o in ops}) > 1:
                        continue
                    need = ops[0].setup
                    setup = 0 if not state[u] or not need or state[u] == need else setups[state[u], need]
                    start = begin(unit, max(free[u], *(ready[k] for k in group)), setup + ops[0].minutes)
                    end = start + setup + ops[0].minutes
                    extend(tuple(i + (k in group) for k, i in enumerate(at)), tuple(end if k in group else r for k, r in enumerate(ready)), tuple(end if v == u else f for v, f in enumerate(free)),
                           tuple(need or s if v == u else s for v, s in enumerate(state)))

    extend((0,) * len(jobs), tuple(max(problem.now, j.ready) for j in jobs), tuple(max(problem.now, u.free) for u in units), tuple(u.setup for u in units))
    return *found[0], shortest[0]
