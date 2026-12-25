"""Plans for the whole factory, and what happens to them when something unexpected comes.

``PlanningPolicy`` makes a plan at the first decision, again after every breakdown, repair and urgent lot, and otherwise after a fixed
interval. A plan is an order of runs for each machine. A machine takes the next run of its order as soon as all lots are there, also
earlier than planned. So a delay moves everything behind it, and nothing else changes until the next plan.

How a plan is made (rolling horizon):

1. Every rule, and the plan so far, is projected into the future, with what is known now. The best projection is the reference.
2. The operations that it starts within ``window`` minutes go to the solver, together with the time that each lot needs after them in
   the reference. The reference is also the first solution that the solver knows (hint).
3. Behind the window, the plan continues in the order of the reference.
4. The new plan is projected, too. It is used only if it is better than the reference. Otherwise the reference becomes the plan.

``FixedPlanPolicy`` keeps its first plan and never optimizes again. Two ways to recover: with "order", every machine keeps its order,
and delays move everything to the right. With "priority", the planned starts are only priorities: a free machine takes the waiting
lot that the plan wanted to start first, on whatever machine. It uses the frame of the rules (urgent lots first, setups, batches)
with the patience that the pilot chose for ATC.
"""
from __future__ import annotations

import multiprocessing
import time
from collections import defaultdict
from dataclasses import asdict, dataclass, field, replace

from .cpsat import Answer, Job, Limits, Operation, PlannedRun, Problem, Unit, solve
from .model import Lot, Scenario, Task, Trace, Window, unavailable
from .rules import RulePolicy, RuleSettings
from .simulator import PLANNED, RUNNING, WAITING, Decision, Observation, Start, project

Plan = dict[str, list[PlannedRun]]  # for each machine, in order
REASONS = ("breakdown", "repaired", "urgent")


# --- The solver in a process of its own -----------------------------------------------------


def _serve(connection) -> None:
    while True:
        try:
            problem, limits = connection.recv()
        except (EOFError, KeyboardInterrupt):
            return
        try:
            connection.send(solve(problem, limits))
        except Exception as error:  # the parent has a rule to fall back on
            connection.send(Answer(f"ERROR {type(error).__name__}"))


class Solver:
    """A crash, a hanging search or an exception of the solver becomes an answer without a schedule."""

    def __init__(self, serve=_serve, patience: float = 30.0):
        self._serve, self._patience, self._process, self._connection = serve, patience, None, None

    def __call__(self, problem: Problem, limits: Limits) -> Answer:
        if self._process is None or not self._process.is_alive():
            context = multiprocessing.get_context("spawn")
            self._connection, other = context.Pipe()
            self._process = context.Process(target=self._serve, args=(other,), daemon=True)
            self._process.start()
            other.close()
        began = time.perf_counter()
        try:
            self._connection.send((problem, limits))
            if self._connection.poll(limits.seconds + self._patience):
                return self._connection.recv()
            failure = "TIMEOUT"
        except (EOFError, OSError):
            failure = "CRASHED"
        self.close()
        return Answer(failure, seconds=time.perf_counter() - began)

    def close(self) -> None:
        if self._process is not None:
            self._connection.close()
            self._process.kill()
            self._process.join()
            self._process = None

    def __enter__(self) -> Solver:
        return self

    def __exit__(self, *_) -> None:
        self.close()


# --- From an observation to a problem and back ----------------------------------------------


def results(lots: list[Lot], trace: Trace, factory) -> tuple[int, int]:
    """(weighted tardiness, sum of completion times) of a projection. Smaller is better, in this order."""
    ends = {}
    last = {lot.name: len(factory.routes[lot.product]) - 1 for lot in lots}
    for run in trace.runs:
        for name, step in run.tasks:
            if step == last[name]:
                ends[name] = run.end
    return sum(lot.weight * max(0, ends[lot.name] - lot.due) for lot in lots), sum(ends.values())


def planned_runs(now: Observation, trace: Trace) -> list[PlannedRun]:
    """The runs of a projection that are not running yet."""
    running = {task for view in now.machines.values() for task in view.tasks}
    return [PlannedRun(r.machine, r.tasks, r.start) for r in sorted(trace.runs, key=lambda r: (r.start, r.machine)) if not running.issuperset(r.tasks)]


def problem_of(now: Observation, reference: Trace, window: int, most: int) -> Problem:
    """The next operations of the factory: those that the reference starts within the window, but at most ``most``."""
    runs = planned_runs(now, reference)
    chosen: list[PlannedRun] = []
    count = 0
    for run in runs:
        if run.start > now.now + window or count + len(run.tasks) > most:
            break
        chosen.append(run)
        count += len(run.tasks)
    inside = {task for run in chosen for task in run.tasks}
    ends = {task: r.end for r in reference.runs for task in r.tasks}
    expected = {task[0]: view.until for view in now.machines.values() for task in view.tasks}
    jobs = []
    for name, view in now.lots.items():
        route = now.factory.routes[view.lot.product]
        steps = [k for k in range(view.step, len(route)) if (name, k) in inside]
        if not steps:
            continue
        ready = expected[name] if view.state == RUNNING else max(now.now, view.lot.release) if view.state == PLANNED else now.now
        operations = tuple(Operation(k, route[k].minutes, route[k].machines, route[k].family, route[k].setup) for k in steps)
        jobs.append(Job(name, ready, view.lot.due, view.lot.weight, operations, ends[name, len(route) - 1] - ends[name, steps[-1]]))
    far = now.now + 4 * window + 14400
    stops = defaultdict(list)
    for w in now.maintenance:
        if now.now < w.end and w.start < far:
            stops[w.machine].append((w.start, w.end))
    units = tuple(Unit(m.name, m.batch, max(now.now, now.machines[m.name].until), now.machines[m.name].setup, tuple(sorted(stops[m.name]))) for m in now.factory.machines)
    return Problem(now.now, tuple(jobs), units, tuple(sorted(now.factory.setups.items())), tuple(chosen))


def value_of(problem: Problem, reference: Trace) -> int:
    """The first objective of the problem for the reference itself. No solution of the solver should be worse."""
    ends = {task: r.end for r in reference.runs for task in r.tasks}
    return sum(j.weight * max(0, ends[j.lot, j.operations[-1].step] + j.tail - j.due) for j in problem.jobs)


def as_plan(*parts: list[PlannedRun]) -> Plan:
    """Each part in the order of its starts, one part behind the other.

    The operations of a later part must come later in the route of every lot, too. Then no machine can wait for a lot that waits for
    the same machine, whatever the planned starts of the two parts are.
    """
    plan: Plan = defaultdict(list)
    for runs in parts:
        for run in sorted(runs, key=lambda r: (r.start, r.machine)):
            plan[run.machine].append(run)
    return dict(plan)


# --- Policies -------------------------------------------------------------------------------


class Follower:
    """Follows a plan. Every machine keeps its order; lots without a plan are urgent and come first."""

    name = "plan"

    def __init__(self, plan: Plan):
        self.plan = plan
        self._next = dict.fromkeys(plan, 0)
        self._known = {task for runs in plan.values() for run in runs for task in run.tasks}

    def _due(self, now: Observation, machine: str) -> PlannedRun | None:
        """The first run of this machine that is not over."""
        runs = self.plan.get(machine, [])
        i = self._next.get(machine, 0)
        while i < len(runs) and any(name not in now.lots or now.lots[name].step > step for name, step in runs[i].tasks):
            i += 1
        self._next[machine] = i
        return runs[i] if i < len(runs) else None

    def decide(self, now: Observation) -> Decision:
        starts, taken = [], set()
        extra = sorted(((v.lot.due, v.since, name, v) for name, v in now.lots.items() if v.state == WAITING and (name, v.step) not in self._known), key=lambda e: e[:3])
        for machine in now.factory.machines:
            if not now.machines[machine.name].idle:
                continue
            setup = now.machines[machine.name].setup

            def possible(tasks: list[Task], machine=machine, setup=setup) -> bool:
                steps = [now.factory.routes[now.lots[name].lot.product][step] for name, step in tasks]
                return machine.name in steps[0].machines and now.fits(machine.name, now.factory.setup_minutes(setup, steps[0].setup) + steps[0].minutes)

            group = []
            for _, _, name, view in extra:
                family = now.factory.routes[view.lot.product][view.step].family
                if name not in taken and possible([(name, view.step)]) and (not group or machine.batch > len(group) and family and family == group[0][1]):
                    group.append(((name, view.step), family))
            tasks = [task for task, _ in group]
            if not tasks:
                run = self._due(now, machine.name)
                if run and all(now.lots[name].state == WAITING and now.lots[name].step == step for name, step in run.tasks) and possible(list(run.tasks)):
                    tasks = list(run.tasks)
            if tasks:
                starts.append(Start(machine.name, tuple(tasks)))
                taken.update(name for name, _ in tasks)
        return Decision(tuple(starts))


@dataclass(frozen=True)
class PlanSettings:
    window: int = 1440
    interval: int = 480
    most: int = 160  # operations in one problem
    limits: Limits = field(default_factory=Limits)
    use_solver: bool = True  # False: only the choice of the best rule by projection


@dataclass
class Replan:
    """What happened at one planning. ``chosen`` is "solver", or the rule whose projection became the plan."""

    time: int
    reason: str
    chosen: str = ""  # see above, or "previous plan"
    operations: int = 0
    status: str = ""
    gap: float | None = None
    before: int = 0  # weighted tardiness expected with the best rule
    after: int = 0  # and with the new plan
    work: float = 0.0
    solver_seconds: float = 0.0
    seconds: float = 0.0
    braked: bool = False
    fault: str = ""  # a wrong answer of the solver
    compared: int = 0  # operations that the old and the new plan contain
    moved: int = 0  # of these, on another machine
    shift: float = 0.0  # mean change of the planned start in minutes


class PlanningPolicy:
    """Dynamic rescheduling. ``rules`` are the projections that it knows, and what it falls back on."""

    def __init__(self, name: str, rules: list[RulePolicy], settings: PlanSettings, solver: Solver | None = None):
        if settings.use_solver and solver is None:
            raise ValueError("a solver is needed")
        self.name, self.rules, self.settings, self.solver = name, rules, settings, solver
        self.log: list[Replan] = []
        self._follower: Follower | None = None
        self._until = 0

    def decide(self, now: Observation) -> Decision:
        news = next((e.kind for e in now.news if e.kind in REASONS), None)
        if self._follower is None or news or now.now >= self._until:
            old = self._follower.plan if self._follower else None
            plan = self.plan(now, "start" if old is None else news or "interval", old)
            if old is not None:
                self._compare(old, plan)
            self._follower = Follower(plan)
            self._until = now.now + self.settings.interval
        decision = self._follower.decide(now)
        return Decision(decision.starts, self._until)

    def _compare(self, old: Plan, new: Plan) -> None:
        """Stability: what the new plan changes for operations that have not started."""
        places = [{task: (machine, run.start) for machine, runs in plan.items() for run in runs for task in run.tasks} for plan in (old, new)]
        both = [t for t in places[1] if t in places[0]]
        entry = self.log[-1]
        entry.compared = len(both)
        entry.moved = sum(places[0][t][0] != places[1][t][0] for t in both)
        entry.shift = sum(abs(places[0][t][1] - places[1][t][1]) for t in both) / len(both) if both else 0.0

    def plan(self, now: Observation, reason: str, old: Plan | None = None) -> Plan:
        began, entry = time.perf_counter(), Replan(now.now, reason)
        self.log.append(entry)
        lots = [v.lot for v in now.lots.values()]
        found = []
        for i, policy in enumerate([*([Follower(old)] if old else []), *self.rules]):
            trace = project(now, policy)
            found.append((results(lots, trace, now.factory), i, trace, "previous plan" if policy.name == "plan" else policy.name))
        value, _, reference, name = min(found, key=lambda f: f[:2])
        entry.chosen, entry.before, entry.after = name, value[0], value[0]
        rest = planned_runs(now, reference)
        plan = as_plan(rest)
        if self.settings.use_solver and rest:
            problem = problem_of(now, reference, self.settings.window, self.settings.most)
            entry.operations = problem.operations
            answer = self.solver(problem, self.settings.limits)
            entry.status, entry.gap, entry.work, entry.solver_seconds, entry.braked = answer.status, answer.gap, answer.work, answer.seconds, answer.braked
            known = value_of(problem, reference)
            if answer.status in ("INFEASIBLE", "MODEL_INVALID") or answer.fault:
                entry.fault = f"{answer.fault or answer.status}, although {entry.chosen} has a schedule"
            elif answer.bound is not None and answer.bound > min(known, answer.value) + 1e-6:
                entry.fault = f"a proven bound of {answer.bound:.0f}, although {min(known, answer.value)} is possible"
            if answer.runs:
                inside = {task for run in problem.hint for task in run.tasks}
                other = as_plan(list(answer.runs), [r for r in rest if not inside.issuperset(r.tasks)])
                better = results(lots, project(now, Follower(other)), now.factory)
                if better < value:
                    plan, entry.chosen, entry.after = other, "solver", better[0]
        entry.seconds = time.perf_counter() - began
        return plan


class PriorityPolicy(RulePolicy):
    """The frame of the dispatching rules, with the planned start as rank."""

    def __init__(self, plan: Plan, settings: RuleSettings):
        super().__init__("FIFO", replace(settings, by_weight=False))
        self.name = "plan as priorities"
        planned = {task: run.start for runs in plan.values() for run in runs for task in run.tasks}
        self.rank = lambda now, view, settings: planned.get((view.lot.name, view.step), -1)


class FixedPlanPolicy:
    """The first plan of ``planner``, made for a future without surprises, and never changed."""

    def __init__(self, name: str, planner: PlanningPolicy, recovery: str = "order", settings: RuleSettings | None = None):
        if recovery not in ("order", "priority"):
            raise ValueError(f"unknown recovery {recovery!r}")
        self.name, self.planner, self.recovery, self.settings, self._follower = name, planner, recovery, settings or RuleSettings(), None
        self.first: Plan | None = None  # may be set to a plan that is already known

    @property
    def log(self) -> list[Replan]:
        return self.planner.log

    def decide(self, now: Observation) -> Decision:
        if self._follower is None:
            if self.first is None:
                self.first = as_plan(planned_runs(now, project(now, self.planner)))
            self._follower = Follower(self.first) if self.recovery == "order" else PriorityPolicy(self.first, self.settings)
        return self._follower.decide(now)


def disclosed(scenario: Scenario) -> Scenario:
    """The same problem without surprises: breakdowns become planned maintenance, and urgent lots are known from the beginning.

    Every schedule for it is also possible in the original, where nothing is running when a breakdown comes. A policy that sees this
    scenario knows the future. Its result is a reference and not a method that a factory could use.
    """
    windows = []
    for m in scenario.factory.machines:
        spans = [(w.start, w.end) for w in scenario.maintenance if w.machine == m.name] + [(b.start, b.start + b.minutes) for b in scenario.breakdowns if b.machine == m.name]
        windows += [Window(m.name, a, b) for a, b in unavailable(spans)]
    return replace(scenario, maintenance=tuple(windows), breakdowns=(), known=True)


def stability(log: list[Replan]) -> dict:
    """Over all plans that replaced another one."""
    later = [r for r in log if r.compared]
    total = sum(r.compared for r in later)
    return {"plans": len(log), "moved_share": sum(r.moved for r in later) / total if total else None, "mean_shift": sum(r.shift * r.compared for r in later) / total if total else None}


def as_records(log: list[Replan]) -> list[dict]:
    return [asdict(r) for r in log]
