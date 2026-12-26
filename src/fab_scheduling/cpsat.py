"""The scheduling problem as a constraint program for Google OR-Tools CP-SAT.

For every operation i of lot j: a start s_i, an end e_i, and one Boolean x_im for each eligible machine m, exactly one of which is true.

* Route: s_i >= e_(i-1), and the first start is not before the lot is ready.
* A machine without setups: the intervals [s_i, e_i) with x_im do not overlap, and neither do they overlap planned maintenance.
* A machine with setups: the runs form a circuit. Its arcs give the order, and with it the setup before each run. Setup and
  processing are one interval.
* A batch machine: every operation leads a batch or follows a leader of the same family. A follower has the start and the machine of
  its leader. Only leaders take time on the machine, and a leader has at most (capacity - 1) followers.
* Tardiness: T_j >= C_j + tail_j - due_j and T_j >= 0. ``tail`` is the expected time after the last operation of the problem.

**Search.** With one worker, CP-SAT has no improvement search, and on problems of this size it rarely gets beyond its first solution.
So ``solve`` adds a large neighbourhood search: again and again, some operations are released, and all others keep their machine, their
batch and their order. The solver finds the best place for the released ones. The bound always comes from the complete problem.

Two objectives: first the smallest sum of w_j T_j, then, without making it worse, the smallest sum of completion times. Where one
search handles both, the first one has a factor larger than any possible change of the second, so no weight has to be chosen. With ``Problem.makespan``, the first objective is the end of the last lot.

One worker and a limit of deterministic work make the result independent of the speed and the load of the computer. The best
solution is kept by a callback, because OR-Tools 9.15 can return a worse one when the limit is reached (issue 5827).
"""
from __future__ import annotations

import random
import time
from collections import defaultdict
from dataclasses import dataclass, replace

from .model import Task


@dataclass(frozen=True)
class Operation:
    step: int
    minutes: int
    machines: tuple[str, ...]
    family: str = ""
    setup: str = ""


@dataclass(frozen=True)
class Job:
    lot: str
    ready: int
    due: int
    weight: int
    operations: tuple[Operation, ...]
    tail: int = 0


@dataclass(frozen=True)
class Unit:
    """A machine that is free from ``free`` on, in the state ``setup``. ``stops`` is planned maintenance."""

    name: str
    batch: int = 1
    free: int = 0
    setup: str = ""
    stops: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True)
class PlannedRun:
    machine: str
    tasks: tuple[Task, ...]
    start: int


@dataclass(frozen=True)
class Problem:
    now: int
    jobs: tuple[Job, ...]
    units: tuple[Unit, ...]
    setups: tuple[tuple[tuple[str, str], int], ...] = ()
    hint: tuple[PlannedRun, ...] = ()  # a complete and possible schedule, for example that of a rule
    makespan: bool = False  # minimize the end of the last lot instead of the weighted tardiness

    @property
    def operations(self) -> int:
        return sum(len(j.operations) for j in self.jobs)


@dataclass(frozen=True)
class Limits:
    """``work`` is the limit of deterministic time for both objectives together. ``seconds`` is only an emergency brake."""

    work: float = 5.0
    seconds: float = 120.0
    workers: int = 1
    seed: int = 1
    complete: float = 0.2  # share of the work for the complete problem; the rest is for the search in neighbourhoods


@dataclass(frozen=True)
class Answer:
    """``status`` and ``bound`` belong to the first objective. OPTIMAL means that the solver has proven it for this problem."""

    status: str
    runs: tuple[PlannedRun, ...] = ()
    value: int | None = None  # of the first objective: weighted tardiness or makespan
    bound: float | None = None
    completion: int | None = None
    completion_status: str = ""
    seconds: float = 0.0
    work: float = 0.0
    braked: bool = False  # stopped by the clock: this result cannot be reproduced
    steps: int = 0  # neighbourhoods that were searched
    fault: str = ""  # an answer that cannot be right

    @property
    def gap(self) -> float | None:
        """Relative distance between the solution and the proven bound, 0 if proven optimal."""
        if self.value is None or self.bound is None:
            return None
        return 0.0 if self.status == "OPTIMAL" or not self.value else max(0.0, (self.value - self.bound) / self.value)


class _Model:
    """The constraint program. With ``free``, only these operations are free; all others keep machine, batch and order of the hint."""

    def __init__(self, problem: Problem, limits: Limits, free: set[Task] | None = None):
        from ortools.sat.python import cp_model

        self.cp, self.problem, self.limits, self.free = cp_model, problem, limits, free
        self.kept: dict[Task, PlannedRun] = {} if free is None else {t: r for r in problem.hint for t in r.tasks if t not in free}
        self.model = model = cp_model.CpModel()
        self.setups = dict(problem.setups)
        self.units = {u.name: u for u in problem.units}
        now = problem.now
        everything = max([now, *(j.ready for j in problem.jobs), *(u.free for u in problem.units)])
        longest = max(self.setups.values(), default=0)
        everything += sum(o.minutes + longest for j in problem.jobs for o in j.operations)
        margin = longest + max(o.minutes for j in problem.jobs for o in j.operations)
        for a, b in sorted(s for u in problem.units for s in u.stops):  # nothing may fit any more before a stop, so its margin is lost, too
            if b > now and a < everything:
                everything += b - max(a, now) + margin
        if problem.hint:  # a schedule that lasts three times as long as a simple rule is of no interest
            last = max(r.start for r in problem.hint) + max(o.minutes for j in problem.jobs for o in j.operations)
            everything = min(everything, now + 3 * (last - now) + longest)
        self.start, self.end, self.on = {}, {}, {}
        self.of: dict[Task, Operation] = {}
        self.lead, self.follow, self.arcs = {}, {}, {}
        self.planned = {task: run for run in problem.hint for task in run.tasks}

        self.completion, self.late = {}, {}
        for job in problem.jobs:
            earliest = max(now, job.ready)
            before = None
            for o in job.operations:
                task = job.lot, o.step
                if task in self.kept:
                    o = replace(o, machines=(self.kept[task].machine,))
                self.of[task] = o
                self.start[task] = model.new_int_var(earliest, everything, f"s{task}")
                self.end[task] = model.new_int_var(earliest + o.minutes, everything, f"e{task}")
                if before:
                    model.add(self.start[task] >= self.end[before])
                for name in o.machines:
                    self.on[task, name] = model.new_bool_var(f"x{task}{name}")
                model.add_exactly_one(self.on[task, name] for name in o.machines)
                if not o.setup:
                    model.add(self.end[task] == self.start[task] + o.minutes)
                earliest, before = earliest + o.minutes, task
            self.completion[job.lot] = self.end[before]
            self.late[job.lot] = model.new_int_var(max(0, earliest + job.tail - job.due), max(0, everything + job.tail - job.due), f"T{job.lot}")
            model.add(self.late[job.lot] >= self.end[before] + job.tail - job.due)
        for unit in problem.units:
            tasks = [t for t, o in self.of.items() if unit.name in o.machines]
            if not tasks:
                continue
            blocked = [model.new_fixed_size_interval_var(a, b - a, f"stop{unit.name}{a}") for a, b in unit.stops if b > now and a < everything]
            for t in tasks:
                model.add(self.start[t] >= unit.free).only_enforce_if(self.on[t, unit.name])
            if unit.batch > 1:
                self._batches(unit, tasks, blocked)
            elif any(self.of[t].setup for t in tasks):
                self._sequence(unit, tasks, blocked)
            else:
                self._keep_order(tasks)
                model.add_no_overlap([*blocked, *(model.new_optional_fixed_size_interval_var(self.start[t], self.of[t].minutes, self.on[t, unit.name], f"i{t}{unit.name}") for t in tasks)])
        self._leaders()
        self.longest_total = len(problem.jobs) * (everything - now) + 1
        self.tardiness = sum(j.weight * self.late[j.lot] for j in problem.jobs)
        self.first = self.tardiness
        if problem.makespan:
            self.first = model.new_int_var(now, everything, "makespan")
            model.add_max_equality(self.first, list(self.completion.values()))
        self.total = sum(self.completion.values())
        self._hint()

    def _keep_order(self, tasks: list[Task]) -> list[Task]:
        """The kept operations of one machine, one of each batch, in their order."""
        kept = sorted({self.kept[t].tasks: t for t in tasks if t in self.kept}.values(), key=lambda t: self.kept[t].start)
        for before, after in zip(kept, kept[1:]):
            self.model.add(self.start[after] >= self.end[before])
        return kept

    def _leaders(self) -> None:
        """Which operations of a family are processed together. A leader is the first of its batch in a fixed order."""
        families = defaultdict(list)
        for task, o in self.of.items():
            if o.family:
                families[o.family].append(task)
        jobs = {j.lot: j for j in self.problem.jobs}
        for tasks in families.values():
            room = min(self.units[name].batch for name in self.of[tasks[0]].machines)
            tasks.sort(key=lambda t: (t not in self.kept, self.planned[t].start if t in self.planned else 0, jobs[t[0]].ready, jobs[t[0]].due, t))
            followers = defaultdict(list)
            for i, task in enumerate(tasks):
                options = []
                for leader in tasks[:i]:
                    if leader[0] == task[0] or task in self.kept and self.kept[leader] is not self.kept[task]:
                        continue
                    f = self.follow[task, leader] = self.model.new_bool_var(f"f{task}{leader}")
                    self.model.add(self.start[task] == self.start[leader]).only_enforce_if(f)
                    for name in self.of[task].machines:
                        same = self.on.get((leader, name), 0)  # 0: the leader keeps another machine
                        self.model.add(self.on[task, name] == same).only_enforce_if(f)
                    self.model.add_implication(f, self.lead[leader])
                    followers[leader].append(f)
                    options.append(f)
                self.model.add_exactly_one([self.lead[task], *options])
                if task in self.kept:  # the batch stays together, behind the first of its operations
                    self.model.add(self.lead[task] == (not options))
            for found in followers.values():
                self.model.add(sum(found) <= room - 1)

    def _batches(self, unit: Unit, tasks: list[Task], blocked: list) -> None:
        intervals = list(blocked)
        self._keep_order(tasks)
        for t in tasks:
            if t not in self.lead:
                self.lead[t] = self.model.new_bool_var(f"lead{t}")
            runs = self.model.new_bool_var(f"y{t}{unit.name}")
            self.model.add_bool_and(self.lead[t], self.on[t, unit.name]).only_enforce_if(runs)
            self.model.add_bool_or(self.lead[t].negated(), self.on[t, unit.name].negated(), runs)
            intervals.append(self.model.new_optional_fixed_size_interval_var(self.start[t], self.of[t].minutes, runs, f"i{t}{unit.name}"))
        self.model.add_no_overlap(intervals)

    def _sequence(self, unit: Unit, tasks: list[Task], blocked: list) -> None:
        """An order of all runs on this machine. Node 0 stands for the state before the first and after the last run."""
        model, arcs = self.model, []
        needs = [self.of[t].setup for t in tasks]
        if not all(needs):
            raise ValueError(f"{unit.name} has operations with and without a setup state")
        minutes = {(a, b): 0 if not a or not b or a == b else self.setups[a, b] for a in {unit.setup, *needs} for b in set(needs)}
        before = defaultdict(list)  # possible setups before each run, with the arc that causes them
        kept = self._keep_order(tasks)
        follows = dict(zip(kept, kept[1:]))
        for j, task in enumerate(tasks):
            first, last = model.new_bool_var(f"first{task}{unit.name}"), model.new_bool_var(f"last{task}{unit.name}")
            if task in self.kept and task != kept[0]:
                model.add(first == 0)
            if task in self.kept and task != kept[-1]:
                model.add(last == 0)
            arcs += [(0, j + 1, first), (j + 1, 0, last), (j + 1, j + 1, self.on[task, unit.name].negated())]
            before[j].append((first, minutes[unit.setup, needs[j]]))
            self.arcs[unit.name, None, task], self.arcs[unit.name, task, None] = first, last
            for i, other in enumerate(tasks):
                if i == j or other[0] == task[0] and other[1] > task[1]:
                    continue
                if other in self.kept and task in self.kept and follows.get(other) != task:
                    continue
                arc = self.arcs[unit.name, other, task] = model.new_bool_var(f"a{other}{task}{unit.name}")
                arcs.append((i + 1, j + 1, arc))
                before[j].append((arc, minutes[needs[i], needs[j]]))
                model.add(self.start[task] >= self.end[other]).only_enforce_if(arc)
        empty = model.new_bool_var(f"empty{unit.name}")
        model.add_circuit([*arcs, (0, 0, empty)])
        intervals = list(blocked)
        for j, task in enumerate(tasks):
            here = self.on[task, unit.name]
            setup = model.new_int_var(0, max(m for _, m in before[j]), f"c{task}{unit.name}")
            model.add(setup == sum(m * arc for arc, m in before[j] if m))
            size = self.of[task].minutes + setup
            model.add(self.end[task] == self.start[task] + size).only_enforce_if(here)
            intervals.append(model.new_optional_interval_var(self.start[task], size, self.end[task], here, f"i{task}{unit.name}"))
        model.add_no_overlap(intervals)

    def _hint(self) -> None:
        if not self.planned.keys() >= self.of.keys():
            return
        hint = self.model.add_hint
        state, order = {u.name: u.setup for u in self.problem.units}, defaultdict(list)
        for run in sorted(self.problem.hint, key=lambda r: r.start):
            tasks = [t for t in run.tasks if t in self.of]
            if not tasks:
                continue
            o = self.of[tasks[0]]
            setup = 0 if not state[run.machine] or not o.setup or state[run.machine] == o.setup else self.setups[state[run.machine], o.setup]
            state[run.machine] = o.setup or state[run.machine]
            order[run.machine].append(tasks[0])
            chosen = next((t for t in self.lead if t in tasks), None) if o.family else None
            if o.family:  # the leader is the one that all others may follow
                chosen = next((t for t in tasks if all((u, t) in self.follow for u in tasks if u != t)), None)
            for t in tasks:
                hint(self.start[t], run.start)
                hint(self.end[t], run.start + setup + o.minutes)
                for name in self.of[t].machines:
                    hint(self.on[t, name], name == run.machine)
                if o.family and chosen:
                    hint(self.lead[t], t == chosen)
                    for (u, leader), f in self.follow.items():
                        if u == t:
                            hint(f, t != chosen and leader == chosen)
        for (name, i, j), arc in self.arcs.items():
            runs = order[name]
            pairs = {(None, runs[0]), (runs[-1], None), *zip(runs, runs[1:])} if runs else set()
            hint(arc, (i, j) in pairs)


def _ends(problem: Problem) -> dict[str, int]:
    """When each lot is finished in the hint."""
    operation = {(j.lot, o.step): o for j in problem.jobs for o in j.operations}
    state, setups, ends = {u.name: u.setup for u in problem.units}, dict(problem.setups), {}
    for run in sorted(problem.hint, key=lambda r: r.start):
        o = operation[run.tasks[0]]
        before = state[run.machine]
        setup = 0 if not before or not o.setup or before == o.setup else setups[before, o.setup]
        state[run.machine] = o.setup or before
        ends.update(dict.fromkeys(run.tasks, run.start + setup + o.minutes))
    return {j.lot: ends[j.lot, j.operations[-1].step] for j in problem.jobs}


class _Best:
    """The best solution so far, as runs. Every solution is evaluated here, and not by the solver. The hint is the first one."""

    def __init__(self, problem: Problem):
        self.problem, self.runs = problem, ()
        self.result: tuple[int, int] | None = None  # (first objective, sum of completion times)
        if problem.hint:
            self.offer(problem.hint, _ends(problem))

    def offer(self, runs: tuple[PlannedRun, ...], ends: dict[str, int]) -> bool:
        p = self.problem
        value = max(ends.values()) if p.makespan else sum(j.weight * max(0, ends[j.lot] + j.tail - j.due) for j in p.jobs)
        found = value, sum(ends.values())
        if self.result is not None and found >= self.result:
            return False
        self.runs, self.result = runs, found
        return True


def _search(model: _Model, best: _Best, work: float, seconds: float) -> tuple[str, float, float]:
    """One call of the solver: status, deterministic work, and bound."""
    m, cp = model, model.cp

    class Keep(cp.CpSolverSolutionCallback):
        def on_solution_callback(self):
            start = {t: self.value(v) for t, v in m.start.items()}
            together: dict[tuple, list[Task]] = defaultdict(list)
            for t, o in m.of.items():
                machine = next(n for n in o.machines if self.boolean_value(m.on[t, n]))
                together[machine, start[t], "" if o.family else t].append(t)
            runs = sorted((PlannedRun(name, tuple(sorted(tasks)), at) for (name, at, _), tasks in together.items()), key=lambda r: (r.start, r.machine))
            best.offer(tuple(runs), {lot: self.value(v) for lot, v in m.completion.items()})

    solver = cp.CpSolver()
    p = solver.parameters
    p.num_workers, p.random_seed, p.max_deterministic_time, p.max_time_in_seconds = m.limits.workers, m.limits.seed, work, max(0.5, seconds)
    if m.free is not None:
        for name, value in QUICK.items():
            setattr(p, name, value)
    status = solver.solve(m.model, Keep())
    return solver.status_name(status), solver.response_proto.deterministic_time, solver.best_objective_bound  # work is a property only since 9.15


class _Neighbourhoods:
    """Which operations are released next? Three kinds in turn, with random numbers that depend only on the seed."""

    def __init__(self, problem: Problem, seed: int):
        self.problem, self.random, self.size, self.count = problem, random.Random(f"neighbourhoods/{seed}"), 14, 0
        able: dict[str, set[str]] = defaultdict(set)  # machines that share work belong together
        for j in problem.jobs:
            for o in j.operations:
                for name in o.machines:
                    able[name] |= set(o.machines)
        self.group = {(j.lot, o.step): min(set().union(*(able[n] for n in o.machines))) for j in problem.jobs for o in j.operations}

    def _one_of(self, items: list, weights: list[float] | None = None):
        place, total = self.random.random() * (sum(weights) if weights else len(items)), 0.0
        for item, weight in zip(items, weights or [1] * len(items)):
            total += weight
            if place < total:
                return item
        return items[-1]

    def next(self, best: _Best) -> set[Task]:
        start = {t: r.start for r in best.runs for t in r.tasks}
        tasks = sorted(start, key=lambda t: (start[t], t))
        size = min(len(tasks), max(4, round(self.size)))
        kind, self.count = self.count % 3, self.count + 1
        if kind == 0:  # one lot, more often a late one, and what is near its operations on the same machines
            jobs, minutes = self.problem.jobs, {(j.lot, o.step): o.minutes for j in self.problem.jobs for o in j.operations}
            late = [j.weight * max(0, start[j.lot, j.operations[-1].step] + minutes[j.lot, j.operations[-1].step] + j.tail - j.due) for j in jobs]
            job = self._one_of(list(jobs), [x + 1 + sum(late) / (5 * len(jobs)) for x in late])
            own = [(job.lot, o.step) for o in job.operations]
            others = sorted((min(abs(start[t] - start[o]) for o in own if self.group[o] == self.group[t]), t) for t in tasks if t not in own and any(self.group[o] == self.group[t] for o in own))
            return {*own[:size], *(t for _, t in others[: max(0, size - len(own))])}
        centre = self._one_of(tasks)
        same = tasks if kind == 1 else [t for t in tasks if self.group[t] == self.group[centre]]
        return set(sorted(same, key=lambda t: (abs(start[t] - start[centre]), t))[:size])

    def learn(self, status: str, better: bool) -> None:
        """Larger if the solver is soon finished, smaller if it does not get there."""
        if status == "OPTIMAL" and not better:
            self.size = min(60.0, self.size * 1.08)
        elif status != "OPTIMAL":
            self.size = max(6.0, self.size * 0.85)


QUICK = {"linearization_level": 0, "symmetry_level": 0}  # for neighbourhoods; chosen on planning problems of the pilot
STEP, OVERHEAD = 0.25, 0.1  # largest work for one neighbourhood; and what each one costs in addition, for building and simplifying it


def solve(problem: Problem, limits: Limits | None = None) -> Answer:
    """The best schedule that is found within the limits. Runs in this process; ``rescheduling.Solver`` uses one of its own."""
    limits = limits or Limits()
    if not problem.jobs:
        return Answer("OPTIMAL", value=0, bound=0.0, completion=0, completion_status="OPTIMAL")
    began = time.perf_counter()

    def left() -> float:
        return limits.seconds - (time.perf_counter() - began)

    model, best = _Model(problem, limits), _Best(problem)
    model.model.minimize(model.first)
    share = limits.complete if limits.workers == 1 and problem.operations > 12 else 0.7
    status, used, bound = _search(model, best, share * limits.work, left())
    # The clock has stopped the search if neither a proof nor the limit of work did
    braked = status not in ("OPTIMAL", "INFEASIBLE") and used < 0.98 * share * limits.work
    if not best.runs or status in ("INFEASIBLE", "MODEL_INVALID"):  # with a hint, "infeasible" is a mistake that the caller reports
        return Answer(status, seconds=time.perf_counter() - began, work=used, braked=braked)
    second, steps, fault = "", 0, ""
    if status == "OPTIMAL" or share == 0.7:
        model.model.add(model.first <= best.result[0])
        model.model.clear_hints()
        for run in best.runs:
            for t in run.tasks:
                model.model.add_hint(model.start[t], run.start)
                for name in model.of[t].machines:
                    model.model.add_hint(model.on[t, name], name == run.machine)
        model.model.minimize(model.total)
        second, more, _ = _search(model, best, (0.3 if share == 0.7 else 0.2) * limits.work, left())
        used += more
    if limits.workers == 1 and second != "OPTIMAL":
        choice = _Neighbourhoods(problem, limits.seed)
        while used < limits.work and not braked:
            free = choice.next(best)
            part = _Model(replace(problem, hint=best.runs), limits, free)
            part.model.minimize(part.first * part.longest_total + part.total)  # the first objective decides, whatever the second one is
            before = best.result
            found, more, _ = _search(part, best, STEP, left())
            if found in ("INFEASIBLE", "MODEL_INVALID"):  # impossible: the present solution is always one of the part
                fault = f"{found} in a neighbourhood"
            choice.learn(found, best.result < before)
            used, steps = used + more + OVERHEAD, steps + 1
            braked = left() <= 0
    return Answer(status, best.runs, best.result[0], bound, best.result[1], second, time.perf_counter() - began, used, braked, steps, fault)
