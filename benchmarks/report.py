"""Tables and figures from the published results. Nothing here contains a measured number.

    python -m benchmarks.report              # rewrites the figures and the tables in the documentation
    python -m benchmarks.report --check      # fails if a table does not match the results
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

from fab_scheduling.experiments import DYNAMIC, LOOK_AHEAD, ORDER, PRIORITY, REFERENCE, chosen
from fab_scheduling.rules import RULES
from fab_scheduling.scenarios import FACTORIES, KINDS

from .collect import middle, read_rows
from .matrix import (
    CALM,
    FOLLOW_UP_SEEDS,
    HIDDEN_SEEDS,
    MAIN,
    OTHER_SEEDS,
    REFERENCE_SEEDS,
    SEEDS,
    SIZES,
    VARIANTS,
    cells,
    repeats,
)
from .stats import Comparison, compare, sign_test, t_quantile
from .timing import SETTINGS

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs/results"
PAGES = ("README.md", "docs/protocol.md", "docs/results/README.md")
FACTORY = {"mini-fab": "Mini-Fab", "synthetic": "Synthetic"}
SURPRISES = tuple(k for k in KINDS if k not in CALM)
CONFIDENCE = 1 - 0.05 / 12  # of the main comparison
METHOD = {**{r: r for r in RULES}, LOOK_AHEAD: "look-ahead", ORDER: "plan-order", PRIORITY: "plan-priority", DYNAMIC: "dynamic", REFERENCE: "full-knowledge"}


# --- Results --------------------------------------------------------------------------------


class Failed(ValueError):
    """A method with runs that failed. Its mean is not compared, and every number that needs it says how many runs failed."""

    verdict = "not compared"

    def __init__(self, count: int, of: int):
        super().__init__(f"{count} of {of} failed")
        self.old = self.new = self.change = self

    def _stays(self, other) -> Failed:
        return self

    __add__ = __radd__ = __sub__ = __rsub__ = __mul__ = __rmul__ = __truediv__ = __rtruediv__ = _stays


def attempt(ask, *args, **kwargs):
    """The answer, or the ``Failed`` that comes instead of it."""
    try:
        return ask(*args, **kwargs)
    except Failed as failed:
        return failed


class Data:
    """The published runs, and how to ask for them."""

    def __init__(self, folder: Path = RESULTS):
        self.folder = folder
        self.rows = read_rows(folder / "runs.csv")
        self.best = json.loads((ROOT / "src/fab_scheduling/settings.json").read_text(encoding="utf-8"))["best_rule"]
        self.usual = {(r["factory"], r["kind"], r["lots"], r["seed"], r["method"]): r for r in self.rows if not r["label"] and r["load"] is None and (r["tightness"], r["interruption"], r["trouble"], r["spread"]) == (1, "resume", 1, 0)}
        marks = {(f, k): chosen(f, k).mark for f in FACTORIES for k in KINDS}
        for r in self.rows:
            if r["commit"].endswith("local changes") or not r["label"] and r["settings"] != marks[r["factory"], r["kind"]]:
                raise ValueError(f"{r['key']} was made with {'local changes' if 'local' in r['commit'] else 'other settings'}")
        self.follow_up = {(r["factory"], r["kind"], r["seed"], r["method"], r["label"]): r for r in read_rows(folder / "follow-up/runs.csv")}
        timing = folder / "timing.json"
        self.timing = json.loads(timing.read_text(encoding="utf-8")) if timing.exists() else None

    def runs(self, factory: str, kind: str, method: str, lots: int = MAIN, seeds: int | None = None) -> list[dict]:
        """In the order of the seeds. Where nothing unexpected happens, the fixed plans and full knowledge are the dynamic plan."""
        seeds = seeds or repeats(method, lots)
        if kind in CALM and method in (ORDER, REFERENCE):
            method = DYNAMIC
        return [self.usual[factory, kind, lots, seed, method] for seed in range(1, seeds + 1) if (factory, kind, lots, seed, method) in self.usual]

    def values(self, factory: str, kind: str, method: str, name: str = "weighted_tardiness", lots: int = MAIN, seeds: int | None = None) -> list[float]:
        found = self.runs(factory, kind, method, lots, seeds)
        if len(found) != (seeds or repeats(method, lots)):
            raise ValueError(f"{factory}, {kind}, {lots} lots, {method}: runs are missing")
        if failed := sum(r["status"] != "completed" for r in found):
            raise Failed(failed, len(found))
        return [r[name] for r in found]

    def mean(self, *where, **which) -> float | Failed | None:
        found = attempt(self.values, *where, **which)
        values = found if isinstance(found, Failed) else [v for v in found if v is not None]
        return values if isinstance(values, Failed) else sum(values) / len(values) if values else None

    def against(self, factory: str, kind: str, old: str, new: str = DYNAMIC, lots: int = MAIN, confidence: float = 0.95) -> Comparison | Failed:
        """Only over the seeds that both methods have."""
        seeds = min(repeats(old, lots), repeats(new, lots))
        return attempt(lambda: compare(self.values(factory, kind, old, lots=lots, seeds=seeds), self.values(factory, kind, new, lots=lots, seeds=seeds), confidence))

    def main(self) -> dict[tuple[str, str], tuple[Comparison | Failed, Comparison | Failed | None]]:
        """Both questions of the protocol. The second one is asked only if the answer to the first one is "better"."""
        found = {}
        for factory, kind in cells(MAIN):
            first = self.against(factory, kind, self.best[factory][kind], confidence=CONFIDENCE)
            found[factory, kind] = first, self.against(factory, kind, LOOK_AHEAD, confidence=CONFIDENCE) if first.verdict == "better" else None
        return found


# --- Tables ---------------------------------------------------------------------------------


def table(header: list[str], rows: list[list[str]]) -> str:
    return "\n".join("| " + " | ".join(r) + " |" for r in (header, ["---"] * len(header), *rows))


def number(value: float | Failed | None, form: str = ",.0f") -> str:
    return "" if value is None else str(value) if isinstance(value, Failed) else format(value, form)


def percent(value: float | None) -> str:
    return "" if value is None else f"{value:+.0%}".replace("-0%", "0%").replace("+0%", "0%")


def interval(c: Comparison | Failed) -> str:
    if isinstance(c, Failed):
        return str(c)
    return f"{percent(c.change)} ({percent(c.low / c.old)} to {percent(c.high / c.old)})" if c.old else f"{c.difference:+,.0f}"


def main_table(data: Data) -> str:
    rows = []
    for (factory, kind), (first, second) in data.main().items():
        rows.append([FACTORY[factory], kind, data.best[factory][kind], number(first.old), number(data.mean(factory, kind, LOOK_AHEAD)), number(first.new), interval(first), f"**{first.verdict}**", interval(second) if second else "", f"**{second.verdict}**" if second else "not asked"])
    return table(["Factory", "Scenario", "Best rule of the pilot", "Its weighted tardiness", "look-ahead", "dynamic", "dynamic against the rule", "Verdict", "dynamic against look-ahead", "Does the solver help?"], rows)


def brief_table(data: Data) -> str:
    """The main comparison for the README. Bold is what the protocol calls "better"."""
    def change(c) -> str:
        return "not asked" if c is None else str(c) if isinstance(c, Failed) else f"**{percent(c.change)}**" if c.verdict == "better" else f"{percent(c.change)} ({c.verdict})"

    rows = [[FACTORY[factory], kind, number(first.old), number(data.mean(factory, kind, LOOK_AHEAD)), number(first.new), change(first), change(second)] for (factory, kind), (first, second) in data.main().items()]
    return table(["Factory", "Scenario", "Best rule of the pilot", "look-ahead", "dynamic", "dynamic against the rule", "dynamic against look-ahead"], rows)


def pairs_table(data: Data) -> str:
    """A second look at the main comparison, problem by problem, and against the rule that turned out to be the best one."""
    def look(old: list, new: list) -> list[str]:
        p = sign_test(old, new)
        changes = sorted(b / a - 1 for a, b in zip(old, new) if a)
        quarter = len(changes) // 4
        return [f"{sum(b < a for a, b in zip(old, new))} of {len(old)}", "<0.0001" if p < 0.0001 else f"{p:.4f}", f"{percent(middle(changes))} ({percent(middle(changes[:2 * quarter]))} to {percent(middle(changes[-2 * quarter:]))})"]

    rows = []
    for factory, kind in cells(MAIN):
        found = attempt(lambda: {m: data.values(factory, kind, m) for m in (*RULES, LOOK_AHEAD, DYNAMIC)})  # noqa: B023  asked at once
        if isinstance(found, Failed):
            rows.append([FACTORY[factory], kind, *[str(found)] * 8])
            continue
        best = min(RULES, key=lambda rule: (sum(found[rule]), rule != data.best[factory][kind]))  # noqa: B023
        rows.append([FACTORY[factory], kind, *look(found[data.best[factory][kind]], found[DYNAMIC]), *look(found[LOOK_AHEAD], found[DYNAMIC]), best, interval(data.against(factory, kind, best))])
    return table(["Factory", "Scenario", "dynamic better than the rule", "p", "Change for one problem: median (middle half)", "dynamic better than look-ahead", "p", "Change for one problem: median (middle half)", "Best rule on these seeds", "dynamic against it"], rows)


def methods_table(data: Data, lots: int = MAIN) -> str:
    """Mean weighted tardiness of every usable method. Full knowledge has fewer seeds and a table of its own."""
    rows, usable = [], [m for m in METHOD if m != REFERENCE]
    for factory, kind in cells(lots):
        values = {m: data.mean(factory, kind, m, lots=lots) for m in usable if not (kind in CALM and m == PRIORITY)}
        least = min((v for v in values.values() if not isinstance(v, Failed)), default=None)
        rows.append([FACTORY[factory], kind, *("" if m not in values else f"**{number(values[m])}**" if values[m] == least else number(values[m]) for m in usable)])
    return table(["Factory", "Scenario", *(METHOD[m] for m in usable)], rows)


def reference_table(data: Data) -> str:
    """What it would be worth to know every surprise from the start, on the seeds that have the reference."""
    rows = []
    for factory in FACTORIES:
        for kind in SURPRISES:
            c = data.against(factory, kind, DYNAMIC, REFERENCE)
            means = (data.mean(factory, kind, m, seeds=REFERENCE_SEEDS) for m in (data.best[factory][kind], LOOK_AHEAD, DYNAMIC, REFERENCE))
            rows.append([FACTORY[factory], kind, *map(number, means), interval(c)])
    return table(["Factory", "Scenario", "Best rule of the pilot", "look-ahead", "dynamic", "full-knowledge", "full-knowledge against dynamic"], rows)


def small_table(data: Data) -> str:
    return methods_table(data, SIZES[0])


def large_table(data: Data) -> str:
    return methods_table(data, SIZES[2])


def sizes_table(data: Data) -> str:
    """dynamic against the rule and against look-ahead, for every size."""
    rows = []
    for factory, kind in cells(MAIN):
        row = [FACTORY[factory], kind]
        for old in (data.best[factory][kind], LOOK_AHEAD):
            row += [interval(data.against(factory, kind, old, lots=n)) if (factory, kind) in list(cells(n)) else "" for n in SIZES]
        rows.append(row)
    return table(["Factory", "Scenario", *(f"Against the rule, {n} lots" for n in SIZES), *(f"Against look-ahead, {n} lots" for n in SIZES)], rows)


def delivery_table(data: Data) -> str:
    """Other measures for the rule, look-ahead and dynamic."""
    rows = []
    for factory, kind in cells(MAIN):
        trio = (data.best[factory][kind], LOOK_AHEAD, DYNAMIC)
        def three(name, form, scale=1.0, factory=factory, kind=kind, trio=trio):
            return " / ".join(number(None if (v := data.mean(factory, kind, m, name)) is None else v * scale, form) for m in trio)
        rows.append([FACTORY[factory], kind, trio[0], three("on_time", ".0%"), three("mean_tardiness", ".0f"), three("max_tardiness", ".1f", 1 / 60), three("mean_cycle_time", ".1f", 1 / 60), three("p95_cycle_time", ".1f", 1 / 60), three("flow_factor", ".2f"), three("makespan", ".1f", 1 / 60)])
    return table(["Factory", "Scenario", "Rule", "Lots on time", "Mean tardiness, minutes", "Largest tardiness, hours", "Mean cycle time, hours", "95th percentile, hours", "Flow factor", "Makespan, hours"], rows)


def busiest_group(data: Data, factory: str, kind: str) -> str:
    """It follows from the problems, so any run can tell it."""
    return next(r["bottleneck"] for method in RULES for r in data.runs(factory, kind, method) if r["bottleneck"])


def load_table(data: Data) -> str:
    """What the best rule of the pilot reached at the group that is the busiest one with 50 lots, and how many breakdowns there were."""
    def broken(factory: str, kind: str, rule: str, lots: int) -> str:
        found = attempt(data.values, factory, kind, rule, "breakdowns", lots)
        return str(found) if isinstance(found, Failed) else f"{sum(found) / len(found):.1f} ({min(found)} to {max(found)})" if kind in ("breakdowns", "combined") else "0"

    rows = []
    for factory, kind in cells(MAIN):
        rule = data.best[factory][kind]
        group, sizes = busiest_group(data, factory, kind), [n if (factory, kind) in list(cells(n)) else None for n in SIZES]
        cell = [FACTORY[factory], kind, group, *("" if n is None else number(data.mean(factory, kind, rule, f"utilization_{group}", n) / (1 - data.mean(factory, kind, rule, f"down_share_{group}", n)), ".0%") for n in sizes)]
        rows.append([*cell, number(data.mean(factory, kind, rule, "observed") / 1440, ".1f"), *("" if n is None else broken(factory, kind, rule, n) for n in sizes)])
    return table(["Factory", "Scenario", "Busiest group", *(f"Its load, {n} lots" for n in SIZES), f"Window in days, {MAIN} lots", *(f"Breakdowns in the window, {n} lots" for n in SIZES)], rows)


def flow_table(data: Data) -> str:
    """Throughput and work in progress, only for the largest size."""
    rows, lots = [], SIZES[2]
    for factory, kind in cells(lots):
        trio = (data.best[factory][kind], LOOK_AHEAD, DYNAMIC)
        def three(name, form, factory=factory, kind=kind, trio=trio):
            return " / ".join(number(data.mean(factory, kind, m, name, lots), form) for m in trio)
        rows.append([FACTORY[factory], kind, trio[0], three("throughput_per_day", ".1f"), three("mean_wip", ".1f"), three("unfinished_at_end", ".1f"), three("bottleneck_queue", ".2f"), three("bottleneck_wait", ".0f"), three("mean_batch", ".2f")])
    return table(["Factory", "Scenario", "Rule", "Lots per day", "Work in progress", "Unfinished at the end of the window", "Queue at the busiest group", "Wait there, minutes", "Lots in a batch"], rows)


def utilization_table(data: Data) -> str:
    """How much of the window each group works or changes its setup, only for the largest size."""
    rows, lots = [], SIZES[2]
    for factory, kind in cells(lots):
        trio = (data.best[factory][kind], LOOK_AHEAD, DYNAMIC)
        run = next(r for method in RULES for r in data.runs(factory, kind, method, lots) if r["status"] == "completed")
        for group in [name.removeprefix("utilization_") for name, value in run.items() if name.startswith("utilization_") and value is not None]:
            used, setups, down = (" / ".join(number(data.mean(factory, kind, m, f"{name}_{group}", lots), ".1%") for m in methods) for name, methods in (("utilization", trio), ("setup_share", trio), ("down_share", trio[:1])))
            rows.append([FACTORY[factory], kind, trio[0], f"**{group}**" if group == run["bottleneck"] else group, used, setups, down])
    return table(["Factory", "Scenario", "Rule", "Group (bottleneck by calculation in bold)", "Work and setups", "Only setups", "Maintenance and repairs"], rows)


def disruptions_table(data: Data) -> str:
    """What a disruption costs, compared with the same lots without it."""
    rows = []
    for factory in FACTORIES:
        for kind in SURPRISES:
            for method in (data.best[factory][kind], LOOK_AHEAD, ORDER, PRIORITY, DYNAMIC):
                calm = data.mean(factory, "normal", DYNAMIC if method == ORDER else method, "ordinary_weighted_tardiness") if method != PRIORITY else None
                found = {name: data.mean(factory, kind, method, name) for name in ("weighted_tardiness", "ordinary_weighted_tardiness", "urgent_weighted_tardiness", "urgent_on_time", "recovery")}
                rows.append([FACTORY[factory], kind, METHOD[method], number(found["weighted_tardiness"]), number(calm), number(found["ordinary_weighted_tardiness"]), number(found["urgent_weighted_tardiness"]), number(found["urgent_on_time"], ".0%"), number(found["recovery"])])
    return table(["Factory", "Scenario", "Method", "Weighted tardiness", "Ordinary lots in \"normal\"", "Ordinary lots here", "Urgent lots", "Urgent lots on time", "Minutes until the queue has recovered"], rows)


def stability_table(data: Data) -> str:
    rows = []
    for factory, kind in cells(MAIN):
        row = [FACTORY[factory], kind]
        for method in (LOOK_AHEAD, DYNAMIC):
            row += [number(data.mean(factory, kind, method, "plans"), ".1f"), number(data.mean(factory, kind, method, "moved_share"), ".0%"), number(data.mean(factory, kind, method, "mean_shift"))]
        rows.append(row)
    return table(["Factory", "Scenario", "Plans, look-ahead", "Moved to another machine", "Change of the start, minutes", "Plans, dynamic", "Moved to another machine", "Change of the start, minutes"], rows)


def solver_table(data: Data) -> str:
    """What the solver did in the experiments with dynamic, in all runs that were completed."""
    rows = []
    for factory, kind in cells(MAIN):
        runs = [r for r in data.runs(factory, kind, DYNAMIC) if r["status"] == "completed"]
        plans = sum(r["plans"] for r in runs)
        rows.append([FACTORY[factory], kind, str(plans), f"{sum(r['from_solver'] for r in runs) / plans:.0%}", f"{sum(r['proven'] for r in runs) / plans:.0%}", f"{sum(r['without_schedule'] for r in runs) / plans:.0%}", number(middle([r["median_gap"] for r in runs if r["median_gap"] is not None]), ".0%"),
                     number(middle([r["median_plan_seconds"] for r in runs]), ".1f"), number(max(r["longest_plan_seconds"] for r in runs), ".1f"), str(sum(r["faults"] for r in runs)), str(sum(r["braked"] for r in runs))])
    return table(["Factory", "Scenario", "Plans", "Solver better than every projection", "Proven best for its window", "CP-SAT alone found no schedule", "Median gap", "Median seconds for a plan", "Longest", "Impossible answers", "Stopped by the clock"], rows)


HIDDEN = (("as in the main comparison", {}, ""), ("hidden times up to 10% off", {"spread": 0.1}, ""), ("hidden times up to 25% off", {"spread": 0.25}, ""))
SENSITIVITY = (("as in the main comparison", {}, ""), ("breakdowns destroy the work", {"interruption": "restart"}, ""), ("due dates 20% earlier", {"tightness": 0.8}, ""), ("due dates 20% later", {"tightness": 1.2}, ""),
               ("arrivals of 70%", {"load": 0.7}, ""), ("arrivals of 90%", {"load": 0.9}, ""), ("twice as many breakdowns", {"trouble": 2}, ""),
               ("a quarter of the solver's work", {}, "work/4"), ("four times the solver's work", {}, "work*4"), ("planning twice as often", {}, "interval/2"), ("planning half as often", {}, "interval*2"))


def sensitive(data: Data, factory: str, kind: str, change: dict, label: str, method: str, seeds: int) -> list[float]:
    """Weighted tardiness for the first seeds. The work of the solver changes only dynamic, and the interval also look-ahead. Everything else is that of the main runs."""
    own = method == DYNAMIC or method == LOOK_AHEAD and label.startswith("interval")
    want = {"load": None, "tightness": 1, "interruption": "resume", "trouble": 1, "spread": 0, **change}
    found = {r["seed"]: r for r in data.rows if (r["factory"], r["kind"], r["lots"], r["method"], r["label"]) == (factory, kind, MAIN, method, label if own else "") and all(r[k] == v for k, v in want.items()) and r["seed"] <= seeds}
    if sorted(found) != list(range(1, seeds + 1)):
        raise ValueError(f"sensitivity {factory}, {kind}, {change}, {label}, {method}: runs are missing")
    if failed := sum(r["status"] != "completed" for r in found.values()):
        raise Failed(failed, seeds)
    return [found[s]["weighted_tardiness"] for s in range(1, seeds + 1)]


def changed(data: Data, factory: str, kind: str, change: dict, label: str, old: str, new: str, seeds: int) -> Comparison | Failed:
    return attempt(lambda: compare(*(sensitive(data, factory, kind, change, label, m, seeds) for m in (old, new))))


def _changes(data: Data, kinds, changes, seeds: int) -> str:
    """Every row has the same seeds, also the one with the results of the main comparison."""
    rows = []
    for factory in FACTORIES:
        for kind in kinds:
            for name, change, label in changes:
                rule = data.best[factory][kind]
                values = [attempt(sensitive, data, factory, kind, change, label, m, seeds) for m in (rule, LOOK_AHEAD, DYNAMIC)]
                means = [v if isinstance(v, Failed) else sum(v) / seeds for v in values]
                rows.append([FACTORY[factory], kind, name, rule, *map(number, means), *(interval(changed(data, factory, kind, change, label, old, DYNAMIC, seeds)) for old in (rule, LOOK_AHEAD))])
    return table(["Factory", "Scenario", "Change", "Rule", "Its weighted tardiness", "look-ahead", "dynamic", "dynamic against the rule", "dynamic against look-ahead"], rows)


def hidden_table(data: Data) -> str:
    return _changes(data, ("normal", "combined"), HIDDEN, HIDDEN_SEEDS)


def hourly_table(data: Data) -> str:
    """The follow-up question: plans every eight hours or every hour, if the real times are up to 25% off."""
    def values(factory: str, kind: str, method: str, label: str) -> list[float]:
        found = [data.follow_up[factory, kind, seed, method, label] for seed in FOLLOW_UP_SEEDS]
        if failed := sum(r["status"] != "completed" for r in found):
            raise Failed(failed, len(found))
        return [r["weighted_tardiness"] for r in found]

    rows = []
    for method, factory, kind in [(LOOK_AHEAD, f, k) for f in FACTORIES for k in ("normal", "combined")] + [(DYNAMIC, "synthetic", "normal")]:
        rule = data.best[factory][kind]
        three = [attempt(values, factory, kind, m, label) for m, label in ((rule, ""), (method, ""), (method, "hourly"))]
        means = [number(v if isinstance(v, Failed) else sum(v) / len(v)) for v in three]
        rows.append([FACTORY[factory], kind, METHOD[method], rule, *means, *(str(next(v for v in pair if isinstance(v, Failed))) if any(isinstance(v, Failed) for v in pair) else interval(compare(*pair)) for pair in ((three[0], three[1]), (three[0], three[2]), (three[1], three[2])))])
    return table(["Factory", "Scenario", "Method", "Rule", "Its weighted tardiness", "A plan every 8 hours", "A plan every hour", "Every 8 hours against the rule", "Every hour against the rule", "Every hour against every 8 hours"], rows)


def sensitivity_table(data: Data) -> str:
    return _changes(data, ("combined",), SENSITIVITY, OTHER_SEEDS)


def states_table(data: Data) -> str:
    """Every run of the experiments, also the failed ones."""
    states = ("completed", "invalid", "failed", "timed out", "out of memory")
    rows = [[METHOD[m], *(str(sum(r["method"] == m and r["status"] == s for r in data.rows)) for s in states), str(sum(r["faults"] or 0 for r in data.rows if r["method"] == m)), str(sum(r["without_answer"] or 0 for r in data.rows if r["method"] == m))] for m in METHOD]
    return table(["Method", *states, "Impossible answers of the solver", "Crashes of the solver"], rows)


def timing_table(data: Data) -> str:
    rows = []
    for asked in dict.fromkeys(r["asked"] for r in data.timing["rows"]):
        for factory in FACTORIES:
            row = [FACTORY[factory], str(asked)]
            for setting in SETTINGS:
                found = [r for r in data.timing["rows"] if (r["factory"], r["asked"], r["setting"]) == (factory, asked, setting)]
                rule, value = sum(r["rule"] for r in found), sum(r["value"] for r in found)
                row += [number(middle([r["seconds"] for r in found]), ".1f"), percent(value / rule - 1) if rule else "0%", number(middle([r["gap"] for r in found]), ".0%")]
            rows.append(row)
    return table(["Factory", "Operations", *(f"{n}: {what}" for n in SETTINGS for what in ("seconds", "against the best rule", "gap"))], rows)


def rules_table(data: Data) -> str:
    """The settings from the pilot."""
    def patience(value: int) -> str:
        return "no limit" if value >= 10**6 else str(value)
    rows = []
    for factory in FACTORIES:
        for kind in KINDS:
            for rule, s in chosen(factory, kind).rules.items():
                rows.append([FACTORY[factory], kind, f"**{rule}**" if data.best[factory][kind] == rule else rule, patience(s.setup_patience), patience(s.batch_patience), "yes" if s.by_weight else "no", f"{s.look_ahead:g} / {s.flow_factor:g}" if rule == "ATC" else ""])
    return table(["Factory", "Scenario", "Rule (best one in bold)", "Patience before a setup, minutes", "Patience for a fuller batch, minutes", "Heavy lots first", "ATC: look-ahead / flow factor"], rows)


def pilot(data: Data, name: str) -> dict[tuple, dict[int, dict]]:
    """The runs of a pilot by factory, scenario, method and label, and then by seed."""
    found: dict[tuple, dict[int, dict]] = {}
    for r in read_rows(data.folder / f"pilot_{name}.csv"):
        if r["status"] != "completed":
            raise ValueError(f"pilot {name}: {r['key']} is not complete")
        found.setdefault((r["factory"], r["kind"], r["method"], r["label"]), {})[r["seed"]] = r
    return found


VARIANT = {"": "**start:** window 1,440, work 2, every 480 minutes", "window960": "window 960", "window2880": "window 2,880, at most 240 operations", "work1": "work 1", "work4": "work 4", "interval240": "every 240 minutes", "interval960": "every 960 minutes"}


def planning_table(data: Data) -> str:
    """Pilot: one setting of the optimization changed at a time."""
    runs, places, rows = pilot(data, "planning"), [(f, k) for f in FACTORIES for k in ("busy", "combined")], []

    def mean(place, label, name="weighted_tardiness"):
        values = [r[name] for r in runs[*place, DYNAMIC, label].values()]
        return sum(values) / len(values)

    for label in ("", *VARIANTS):
        ratio = sum(mean(p, label) / mean(p, "") for p in places) / len(places)
        rows.append([VARIANT[label], *(number(mean(p, label)) for p in places), f"{ratio:.0%}", number(sum(mean(p, label, "seconds") for p in places) / len(places))])
    return table(["Setting", *(f"{FACTORY[f]}, {k}" for f, k in places), "Mean ratio to the start", "Seconds for a run"], rows)


def detectable(old: list[float], differences: list[float], seeds: int) -> float:
    """Half of the interval of the main comparison with this many seeds, as a share of the old mean, if the spread is that of the pilot."""
    middle_ = sum(differences) / len(differences)
    spread = math.sqrt(sum((d - middle_) ** 2 for d in differences) / (len(differences) - 1))
    return t_quantile(1 - (1 - CONFIDENCE) / 2, seeds - 1) * spread / math.sqrt(seeds) / (sum(old) / len(old))


def spread_table(data: Data) -> str:
    """Pilot: how large a difference has to be, so that the final seeds can show it."""
    runs, rows = pilot(data, "spread"), []
    for factory, kind in cells(MAIN):
        rule = data.best[factory][kind]
        values = {m: [r["weighted_tardiness"] for _, r in sorted(runs[factory, kind, m, ""].items())] for m in (rule, LOOK_AHEAD, DYNAMIC)}
        row = [FACTORY[factory], kind, rule, number(sum(values[rule]) / len(values[rule]))]
        for old in (rule, LOOK_AHEAD):
            differences = [b - a for a, b in zip(values[old], values[DYNAMIC], strict=True)]
            row += [percent(sum(differences) / sum(values[old])), number(detectable(values[old], differences, SEEDS[MAIN]), ".0%")]
        rows.append(row)
    return table(["Factory", "Scenario", "Best rule", "Its weighted tardiness", "dynamic against the rule", f"Interval with {SEEDS[MAIN]} seeds, plus or minus", "dynamic against look-ahead", f"Interval with {SEEDS[MAIN]} seeds, plus or minus"], rows)


TABLES = {name.removesuffix("_table"): make for name, make in list(globals().items()) if name.endswith("_table") and name != "methods_table"} | {"methods": methods_table}


def fill_tables(text: str, data: Data) -> str:
    """Between <!-- name --> and <!-- end --> stands the table with this name."""
    def replace(match):
        if match[1] not in TABLES:
            raise ValueError(f"there is no table {match[1]}")
        return f"<!-- {match[1]} -->\n{TABLES[match[1]](data)}\n<!-- end -->"

    return re.sub(r"<!-- (\w+) -->\n.*?<!-- end -->", replace, text, flags=re.S)


def hashes(folder: Path, names) -> dict[str, str]:
    return {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in sorted(names)}


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    data, wrong = Data(), []
    for page in PAGES:
        path = ROOT / page
        old = path.read_text(encoding="utf-8")
        new = fill_tables(old, data)
        if args.check and new != old:
            wrong.append(page)
        elif not args.check:
            path.write_text(new, encoding="utf-8")
    if wrong:
        raise SystemExit(f"tables do not match the results: {', '.join(wrong)}")
    if not args.check:
        from .figures import draw

        draw(data)


if __name__ == "__main__":
    main()
