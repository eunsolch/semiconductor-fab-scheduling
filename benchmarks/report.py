"""Tables and figures from the published results. Nothing here contains a measured number.

    python -m benchmarks.report              # rewrites the figures and the tables in the documentation
    python -m benchmarks.report --check      # fails if a table does not match the results
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from fab_scheduling.experiments import DYNAMIC, LOOK_AHEAD, ORDER, PRIORITY, REFERENCE, chosen
from fab_scheduling.rules import RULES
from fab_scheduling.scenarios import FACTORIES, KINDS

from .collect import middle, read_rows
from .matrix import CALM, MAIN, SEEDS, SIZES, cells
from .stats import Comparison, compare

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs/results"
PAGES = ("README.md", "docs/results/README.md")
FACTORY = {"mini-fab": "Mini-Fab", "synthetic": "Synthetic"}
SURPRISES = tuple(k for k in KINDS if k not in CALM)
CONFIDENCE = 1 - 0.05 / 12  # of the main comparison
METHOD = {**{r: r for r in RULES}, LOOK_AHEAD: "look-ahead", ORDER: "plan-order", PRIORITY: "plan-priority", DYNAMIC: "dynamic", REFERENCE: "full-knowledge"}


# --- Results --------------------------------------------------------------------------------


class Data:
    """The published runs, and how to ask for them."""

    def __init__(self, folder: Path = RESULTS):
        self.folder = folder
        self.rows = read_rows(folder / "runs.csv")
        self.best = json.loads((ROOT / "src/fab_scheduling/settings.json").read_text(encoding="utf-8"))["best_rule"]
        self.usual = {(r["factory"], r["kind"], r["lots"], r["seed"], r["method"]): r for r in self.rows if not r["label"] and r["load"] is None and (r["tightness"], r["interruption"], r["trouble"], r["spread"]) == (1, "resume", 1, 0)}
        timing = folder / "timing.json"
        self.timing = json.loads(timing.read_text(encoding="utf-8")) if timing.exists() else None

    def runs(self, factory: str, kind: str, method: str, lots: int = MAIN) -> list[dict]:
        """In the order of the seeds. Where nothing unexpected happens, the fixed plans and full knowledge are the dynamic plan."""
        if kind in CALM and method in (ORDER, REFERENCE):
            method = DYNAMIC
        return [self.usual[factory, kind, lots, seed, method] for seed in range(1, SEEDS[lots] + 1) if (factory, kind, lots, seed, method) in self.usual]

    def values(self, factory: str, kind: str, method: str, name: str = "weighted_tardiness", lots: int = MAIN) -> list[float]:
        found = self.runs(factory, kind, method, lots)
        if len(found) != SEEDS[lots] or any(r["status"] != "completed" for r in found):
            raise ValueError(f"{factory}, {kind}, {lots} lots, {method}: not every run is complete")
        return [r[name] for r in found]

    def mean(self, *where, **which) -> float | None:
        values = [v for v in self.values(*where, **which) if v is not None]
        return sum(values) / len(values) if values else None

    def against(self, factory: str, kind: str, old: str, new: str = DYNAMIC, lots: int = MAIN, confidence: float = 0.95) -> Comparison:
        return compare(self.values(factory, kind, old, lots=lots), self.values(factory, kind, new, lots=lots), confidence)

    def main(self) -> dict[tuple[str, str], tuple[Comparison, Comparison | None]]:
        """Both questions of the protocol. The second one is asked only if the answer to the first one is "better"."""
        found = {}
        for factory, kind in cells(MAIN):
            first = self.against(factory, kind, self.best[factory][kind], confidence=CONFIDENCE)
            found[factory, kind] = first, self.against(factory, kind, LOOK_AHEAD, confidence=CONFIDENCE) if first.verdict == "better" else None
        return found


# --- Tables ---------------------------------------------------------------------------------


def table(header: list[str], rows: list[list[str]]) -> str:
    return "\n".join("| " + " | ".join(r) + " |" for r in (header, ["---"] * len(header), *rows))


def number(value: float | None, form: str = ",.0f") -> str:
    return "" if value is None else format(value, form)


def percent(value: float | None) -> str:
    return "" if value is None else f"{value:+.0%}".replace("-0%", "0%").replace("+0%", "0%")


def interval(c: Comparison) -> str:
    return f"{percent(c.change)} ({percent(c.low / c.old)} to {percent(c.high / c.old)})" if c.old else f"{c.difference:+,.0f}"


def main_table(data: Data) -> str:
    rows = []
    for (factory, kind), (first, second) in data.main().items():
        rows.append([FACTORY[factory], kind, data.best[factory][kind], number(first.old), number(data.mean(factory, kind, LOOK_AHEAD)), number(first.new), interval(first), f"**{first.verdict}**", interval(second) if second else "", f"**{second.verdict}**" if second else "not asked"])
    return table(["Factory", "Scenario", "Best rule of the pilot", "Its weighted tardiness", "look-ahead", "dynamic", "dynamic against the rule", "Verdict", "dynamic against look-ahead", "Does the solver help?"], rows)


def methods_table(data: Data, lots: int = MAIN) -> str:
    """Mean weighted tardiness of every method."""
    rows = []
    for factory, kind in cells(lots):
        values = {m: data.mean(factory, kind, m, lots=lots) for m in METHOD if not (kind in CALM and m == PRIORITY)}
        usable = min(v for m, v in values.items() if m != REFERENCE)
        rows.append([FACTORY[factory], kind, *(("" if m not in values else f"**{number(values[m])}**" if values[m] == usable and m != REFERENCE else number(values[m])) for m in METHOD)])
    return table(["Factory", "Scenario", *METHOD.values()], rows)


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
        rows.append([FACTORY[factory], kind, trio[0], three("on_time", ".0%"), three("max_tardiness", ".1f", 1 / 60), three("mean_cycle_time", ".1f", 1 / 60), three("p95_cycle_time", ".1f", 1 / 60), three("flow_factor", ".2f"), three("makespan", ".1f", 1 / 60)])
    return table(["Factory", "Scenario", "Rule", "Lots on time", "Largest tardiness, hours", "Mean cycle time, hours", "95th percentile, hours", "Flow factor", "Makespan, hours"], rows)


def load_table(data: Data) -> str:
    """What the best rule of the pilot reached at the busiest group, and how many breakdowns there were."""
    rows = []
    for factory, kind in cells(SIZES[2]):
        rule = data.best[factory][kind]
        cell = [FACTORY[factory], kind, data.runs(factory, kind, rule)[0]["bottleneck"]]
        for lots in SIZES:
            if (factory, kind) not in list(cells(lots)):
                cell.append("")
                continue
            busy, down = data.mean(factory, kind, rule, "utilization", lots), data.mean(factory, kind, rule, "down_share", lots)
            cell.append(f"{busy / (1 - down):.0%}")
        broken = data.values(factory, kind, rule, "breakdowns")
        cell += [number(data.mean(factory, kind, rule, "observed") / 1440, ".1f"), f"{sum(broken) / len(broken):.1f} ({min(broken)} to {max(broken)})" if kind in SURPRISES else "0"]
        rows.append(cell)
    return table(["Factory", "Scenario", "Busiest group", *(f"Its load, {n} lots" for n in SIZES), f"Window in days, {MAIN} lots", f"Breakdowns in the window, {MAIN} lots"], rows)


def flow_table(data: Data) -> str:
    """Throughput and work in progress, only for the largest size."""
    rows, lots = [], SIZES[2]
    for factory, kind in cells(lots):
        trio = (data.best[factory][kind], LOOK_AHEAD, DYNAMIC)
        def three(name, form, factory=factory, kind=kind, trio=trio):
            return " / ".join(number(data.mean(factory, kind, m, name, lots), form) for m in trio)
        rows.append([FACTORY[factory], kind, trio[0], three("throughput_per_day", ".1f"), three("mean_wip", ".1f"), three("unfinished_at_end", ".1f"), three("bottleneck_queue", ".2f"), three("bottleneck_wait", ".0f"), three("setup_share", ".1%"), three("mean_batch", ".2f")])
    return table(["Factory", "Scenario", "Rule", "Lots per day", "Work in progress", "Unfinished at the end of the window", "Queue at the busiest group", "Wait there, minutes", "Its time for setups", "Lots in a batch"], rows)


def disruptions_table(data: Data) -> str:
    """What a disruption costs, compared with the same lots without it."""
    rows = []
    for factory in FACTORIES:
        for kind in SURPRISES:
            for method in (data.best[factory][kind], LOOK_AHEAD, ORDER, PRIORITY, DYNAMIC, REFERENCE):
                calm = data.mean(factory, "normal", DYNAMIC if method in (ORDER, REFERENCE) else method, "ordinary_weighted_tardiness") if method != PRIORITY else None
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
    """What the solver did in the experiments with dynamic."""
    rows = []
    for factory, kind in cells(MAIN):
        runs = data.runs(factory, kind, DYNAMIC)
        plans = sum(r["plans"] for r in runs)
        rows.append([FACTORY[factory], kind, str(plans), f"{sum(r['from_solver'] for r in runs) / plans:.0%}", f"{sum(r['proven'] for r in runs) / plans:.0%}", number(middle([r["median_gap"] for r in runs if r["median_gap"] is not None]), ".0%"),
                     number(middle([r["median_plan_seconds"] for r in runs]), ".1f"), number(max(r["longest_plan_seconds"] for r in runs), ".1f"), str(sum(r["faults"] for r in runs)), str(sum(r["braked"] for r in runs))])
    return table(["Factory", "Scenario", "Plans", "Solver better than every projection", "Proven best for its window", "Median gap", "Median seconds for a plan", "Longest", "Impossible answers", "Stopped by the clock"], rows)


SENSITIVITY = (("as in the main comparison", "combined", {}, ""), ("breakdowns destroy the work", "combined", {"interruption": "restart"}, ""), ("due dates 20% earlier", "combined", {"tightness": 0.8}, ""), ("due dates 20% later", "combined", {"tightness": 1.2}, ""),
               ("arrivals of 70%", "combined", {"load": 0.7}, ""), ("arrivals of 90%", "combined", {"load": 0.9}, ""), ("twice as many breakdowns", "combined", {"trouble": 2}, ""), ("hidden times up to 10% off", "combined", {"spread": 0.1}, ""), ("hidden times up to 25% off", "combined", {"spread": 0.25}, ""),
               ("as in the main comparison", "normal", {}, ""), ("hidden times up to 10% off", "normal", {"spread": 0.1}, ""), ("hidden times up to 25% off", "normal", {"spread": 0.25}, ""),
               ("a quarter of the solver's work", "combined", {}, "work/4"), ("four times the solver's work", "combined", {}, "work*4"), ("planning twice as often", "combined", {}, "interval/2"), ("planning half as often", "combined", {}, "interval*2"))


def sensitive(data: Data, factory: str, kind: str, change: dict, label: str, method: str) -> list[float]:
    """Weighted tardiness for the seeds 1 to 10. A label changes only dynamic; the other methods are those of the main runs."""
    want = {"load": None, "tightness": 1, "interruption": "resume", "trouble": 1, "spread": 0, **change}
    found = {r["seed"]: r for r in data.rows if (r["factory"], r["kind"], r["lots"], r["method"], r["label"]) == (factory, kind, MAIN, method, label if method == DYNAMIC else "") and all(r[k] == v for k, v in want.items()) and r["seed"] <= 10}
    if sorted(found) != list(range(1, 11)) or any(r["status"] != "completed" for r in found.values()):
        raise ValueError(f"sensitivity {factory}, {kind}, {change}, {label}, {method}: not complete")
    return [found[s]["weighted_tardiness"] for s in range(1, 11)]


def sensitivity_table(data: Data) -> str:
    rows = []
    for factory in FACTORIES:
        for name, kind, change, label in SENSITIVITY:
            rule = data.best[factory][kind]
            old, ahead, new = (sensitive(data, factory, kind, change, label, m) for m in (rule, LOOK_AHEAD, DYNAMIC))
            rows.append([FACTORY[factory], kind, name, rule, number(sum(old) / 10), number(sum(ahead) / 10), number(sum(new) / 10), interval(compare(old, new)), interval(compare(ahead, new))])
    return table(["Factory", "Scenario", "Change", "Rule", "Its weighted tardiness", "look-ahead", "dynamic", "dynamic against the rule", "dynamic against look-ahead"], rows)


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
            for workers, work in ((1, 0.5), (1, 2.0), (1, 8.0), (8, None)):
                found = [r for r in data.timing["rows"] if (r["factory"], r["asked"], r["workers"], r["work_limit"]) == (factory, asked, workers, work)]
                rule, value = sum(r["rule"] for r in found), sum(r["value"] for r in found)
                row += [number(middle([r["seconds"] for r in found]), ".1f"), percent(value / rule - 1) if rule else "0%", number(middle([r["gap"] for r in found]), ".0%")]
            rows.append(row)
    names = ("work 0.5", "work 2", "work 8", "eight workers")
    return table(["Factory", "Operations", *(f"{n}: {what}" for n in names for what in ("seconds", "against the best rule", "gap"))], rows)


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
