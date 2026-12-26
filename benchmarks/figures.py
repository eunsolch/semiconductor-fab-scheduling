"""Figures from the published results. Called by ``python -m benchmarks.report``."""
from __future__ import annotations

import json
from pathlib import Path

from fab_scheduling.experiments import DYNAMIC, LOOK_AHEAD, ORDER, PRIORITY, REFERENCE, chosen, expand
from fab_scheduling.metrics import queue
from fab_scheduling.model import Scenario, Trace
from fab_scheduling.rules import RULES, RulePolicy
from fab_scheduling.scenarios import FACTORIES, KINDS, Case, make
from fab_scheduling.simulator import simulate

from .collect import middle, read_schedules
from .matrix import CALM, HIDDEN_SEEDS, MAIN, REFERENCE_SEEDS, SEEDS, SIZES
from .report import CONFIDENCE, FACTORY, Data, Failed, changed

RULE, AHEAD, NEW = "#257de0", "#f47230", "#8e2f8f"  # checked for colour-blind readers in all pairs; markers carry the same information
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
FIRST, SECOND, SETUP, STOP = "#a9cdf5", "#2465b0", "#f2b134", "#d8d8d8"
SHOWN = {"mini-fab": 2, "synthetic": 2}  # the seed of the examples, fixed before the final runs


def _start(width: float, height: float, *shape, **kwargs):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID, "figure.dpi": 100, "savefig.dpi": 160})
    return plt.subplots(*shape, figsize=(width, height), **kwargs)


def _style(ax, grid: str = "x") -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis=grid, color=GRID, linewidth=0.8)
    ax.tick_params(length=0)


def _save(fig, title: str, note: str, path: Path) -> str:
    """The title, below it the legend, then the axes, and at the bottom a note. All distances from the edge in inches."""
    height = fig.get_figheight()
    fig.text(0.01, 1 - 0.08 / height, title, ha="left", va="top", fontsize=12)
    fig.text(0.01, 0.07 / height, note, ha="left", va="bottom", fontsize=7.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.22 / height, 1, 1 - (0.62 if fig.legends else 0.36) / height))
    fig.savefig(path, metadata={"Software": None})
    import matplotlib.pyplot as plt

    plt.close(fig)
    return path.name


def _legend(fig, handles) -> None:
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(0.003, 1 - 0.30 / fig.get_figheight()), ncol=len(handles), frameon=False, fontsize=8.5, handletextpad=0.5, columnspacing=1.4, borderaxespad=0)


def _mark(colour, marker, label, line="", **more):
    from matplotlib.lines import Line2D

    return Line2D([], [], color=colour, marker=marker, linestyle=line, label=label, markersize=6, **more)


FAILED = "missing: runs failed"


def _missing(ax, x: float, y: float) -> None:
    ax.annotate(FAILED, (x, y), ha="center", va="center", fontsize=7, color=MUTED, bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5}, zorder=5)


def comparison(data: Data, out: Path) -> str:
    """The main result: change of the weighted tardiness with its interval. A question that the protocol did not ask is hollow."""
    asked, hollow = data.main(), False
    fig, axes = _start(9.6, 5.4, 1, 2, sharex=True, sharey=True)
    for ax, factory in zip(axes, FACTORIES):
        for i, kind in enumerate(KINDS):
            for shift, old, colour, marker, above in ((-0.16, data.best[factory][kind], RULE, "o", True), (0.16, LOOK_AHEAD, AHEAD, "s", False)):
                c = data.against(factory, kind, old, confidence=CONFIDENCE)
                if isinstance(c, Failed):
                    _missing(ax, 0, i + shift)
                    continue
                open_ = old == LOOK_AHEAD and asked[factory, kind][1] is None
                hollow |= open_
                ax.plot([100 * c.low / c.old, 100 * c.high / c.old], [i + shift] * 2, color=colour, linewidth=2, solid_capstyle="round", alpha=0.45 if open_ else 1)
                ax.plot(100 * c.change, i + shift, marker=marker, color="white" if open_ else colour, markersize=7, markeredgecolor=colour if open_ else "white")
                ax.annotate(f"{100 * c.change:+.0f}%", (100 * c.change, i + shift), xytext=(0, 6 if above else -6), textcoords="offset points", ha="center", va="bottom" if above else "top", fontsize=7.5, color=INK)
        ax.axvline(0, color=MUTED, linewidth=1)
        ax.set_yticks(range(len(KINDS)), KINDS)
        ax.set_title(FACTORY[factory], loc="left", fontsize=10)
        ax.set_xlabel("Change of weighted tardiness with dynamic rescheduling, %")
        _style(ax)
    axes[0].set_ylim(len(KINDS) - 0.4, -0.6)
    _legend(fig, [_mark(RULE, "o", "against the best rule of the pilot", "-"), _mark(AHEAD, "s", "against look-ahead (no solver)", "-")])
    return _save(fig, "Dynamic rescheduling with CP-SAT", f"Mean of {SEEDS[MAIN]} paired problems with {MAIN} lots. Lines: intervals of the main comparison ({CONFIDENCE:.1%}). Left of 0 is better." + hollow * " Hollow: not asked there, only descriptive.", out / "comparison.png")


def methods(data: Data, out: Path) -> str:
    """All methods, relative to the best rule of the pilot."""
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

    fig, axes = _start(9.6, 4.6, 1, 2, sharey=True, sharex=True)
    kinds = [(LOOK_AHEAD, AHEAD, "s"), (ORDER, "#7a7a7a", "v"), (PRIORITY, "#7a7a7a", "^"), (REFERENCE, INK, "x"), (DYNAMIC, NEW, "D")]
    for ax, factory in zip(axes, FACTORIES):
        for i, kind in enumerate(KINDS):
            base = data.mean(factory, kind, data.best[factory][kind])
            shown = {m: data.mean(factory, kind, m) for m in (*RULES, *(m for m, _, _ in kinds if not (kind in CALM and m in (ORDER, PRIORITY, REFERENCE))))}
            if any(isinstance(v, Failed) for v in (base, *shown.values())):
                _missing(ax, 2, i + 0.16)
            shown = {m: v for m, v in shown.items() if not isinstance(v, Failed) and not isinstance(base, Failed)}
            for rule in (r for r in RULES if r in shown):
                ax.plot(shown[rule] / base, i - 0.18, marker="o", color=RULE, markersize=5, alpha=0.55, markeredgecolor="none")
            for method, colour, marker in kinds:
                if method in shown:
                    place = shown[method] / base
                    if method == REFERENCE:  # has fewer seeds, so it is placed by its distance to dynamic on the same ones
                        place = shown[DYNAMIC] / base * shown[method] / data.mean(factory, kind, DYNAMIC, seeds=REFERENCE_SEEDS) if DYNAMIC in shown else None
                    if place is None:
                        continue
                    ax.plot(place, i + 0.16, marker=marker, color=colour, markersize=7, markeredgecolor="white" if marker != "x" else colour, zorder=4 if marker == "x" else 3)
        ax.set_xscale("log")
        ax.xaxis.set_major_locator(FixedLocator([0.25, 0.5, 1, 2, 4, 8]))
        ax.xaxis.set_minor_locator(NullLocator())
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}x"))
        ax.axvline(1, color=MUTED, linewidth=1)
        ax.set_yticks(range(len(KINDS)), KINDS)
        ax.set_title(FACTORY[factory], loc="left", fontsize=10)
        ax.set_xlabel("Weighted tardiness / that of the best rule of the pilot (logarithmic)")
        _style(ax)
    axes[0].invert_yaxis()
    _legend(fig, [_mark(RULE, "o", "the five rules", alpha=0.55), _mark(AHEAD, "s", "look-ahead"), _mark("#7a7a7a", "v", "plan-order"), _mark("#7a7a7a", "^", "plan-priority"), _mark(NEW, "D", "dynamic"), _mark(INK, "x", "full knowledge")])
    return _save(fig, "All methods", f"Mean of {SEEDS[MAIN]} problems with {MAIN} lots; full knowledge: placed by its ratio to dynamic on the first {REFERENCE_SEEDS}. Fixed plans and full knowledge: only where something unexpected happens.", out / "methods.png")


def _bars(ax, scenario: Scenario, trace: Trace, end: int) -> None:
    """One row for each machine: first visit light, later ones dark, setups yellow."""
    names = [m.name for m in scenario.factory.machines]
    product = {lot.name: lot.product for lot in scenario.lots}
    urgent = {lot.name for lot in scenario.lots if lot.urgent}
    seen = {}
    for p, route in scenario.factory.routes.items():
        count: dict[str, int] = {}
        for i, step in enumerate(route):
            seen[p, i] = count.get(step.group, 0)
            count[step.group] = seen[p, i] + 1
    for w in scenario.maintenance:
        if w.start < end:
            ax.barh(names.index(w.machine), (w.end - w.start) / 60, left=w.start / 60, height=0.86, color=STOP, linewidth=0)
    for b in scenario.breakdowns:
        if b.start < end:
            ax.barh(names.index(b.machine), b.minutes / 60, left=b.start / 60, height=0.98, color="none", edgecolor="#c0392b", hatch="////", linewidth=0.8, zorder=4)
    for r in trace.runs:
        if r.start < end:
            row = names.index(r.machine)
            if r.setup:
                ax.barh(row, r.setup / 60, left=r.start / 60, height=0.7, color=SETUP, linewidth=0, zorder=3)
            later = seen[product[r.tasks[0][0]], r.tasks[0][1]] > 0
            hot = any(name in urgent for name, _ in r.tasks)
            ax.barh(row, (r.end - r.start - r.setup) / 60, left=(r.start + r.setup) / 60, height=0.7, color=SECOND if later else FIRST, edgecolor="#c0392b" if hot else "white", linewidth=1.4 if hot else 0.5, zorder=3.5 if hot else 3)
    ax.set_yticks(range(len(names)), names)
    ax.set_xlim(0, end / 60)
    ax.invert_yaxis()
    _style(ax)


def gantt(data: Data, out: Path) -> str:
    """The same problem with the best rule and with dynamic rescheduling."""
    from matplotlib.patches import Patch

    factory, kind = "mini-fab", "combined"
    case = Case(factory, kind, MAIN, SHOWN[factory])
    scenario, rule = make(case), data.best[factory][kind]
    ours = next(expand(s["schedule"]) for s in read_schedules(data.folder / "schedules.jsonl.gz") if s["key"] == f"{case.name}/{DYNAMIC}")
    theirs = simulate(scenario, RulePolicy(rule, chosen(factory, kind).rules[rule]))
    fig, axes = _start(9.6, 5.0, 2, 1, sharex=True)
    for ax, trace, name, method in ((axes[0], theirs, rule, rule), (axes[1], ours, "dynamic rescheduling", DYNAMIC)):
        r = data.usual[factory, kind, MAIN, case.seed, method]
        _bars(ax, scenario, trace, 96 * 60)
        ax.set_title(f"{name}: weighted tardiness {r['weighted_tardiness']:,}, {r['on_time']:.0%} on time", loc="left", fontsize=10)
    axes[1].set_xlabel("Hours")
    _legend(fig, [Patch(color=FIRST, label="first visit"), Patch(color=SECOND, label="second visit"), Patch(color=SETUP, label="setup"), Patch(color=STOP, label="maintenance"), Patch(facecolor="none", edgecolor="#c0392b", hatch="////", label="breakdown"), Patch(facecolor="white", edgecolor="#c0392b", label="with an urgent lot")])
    return _save(fig, "One problem, two schedules", f"Mini-Fab, combined, {MAIN} lots, seed {case.seed}, the first four days. A and B: furnaces for up to three lots. C and D: implantation. E: lithography.", out / "gantt.png")


def rescheduling(data: Data, out: Path) -> str:
    """The plan before and after a breakdown, as recorded by benchmarks/example.py."""
    from matplotlib.patches import Patch

    e = json.loads((data.folder / "example.json").read_text(encoding="utf-8"))
    fig, axes = _start(9.6, 4.4, 2, 1, sharex=True)
    now, end, names = e["now"], e["now"] + 1440, e["machines"]
    place = [{tuple(t): (r["machine"], r["start"]) for r in e[which] for t in r["tasks"]} for which in ("before", "after")]
    for ax, which, title in ((axes[0], "before", "The plan until then"), (axes[1], "after", "The new plan")):
        for a, b, machine in e["maintenance"]:
            if machine in names and b > now and a < end:
                ax.barh(names.index(machine), (b - max(a, now)) / 60, left=(max(a, now) - now) / 60, height=0.86, color=STOP, linewidth=0)
        ax.barh(names.index(e["machine"]), e["expected"] / 60, left=0, height=0.98, color="none", edgecolor="#c0392b", hatch="////", linewidth=0.8, zorder=4)
        for r in e[which]:
            if now <= r["start"] < end and r["machine"] in names:
                task = tuple(r["tasks"][0])
                moved = task in place[0] and task in place[1] and place[0][task][0] != place[1][task][0]
                ax.barh(names.index(r["machine"]), r["minutes"] / 60, left=(r["start"] - now) / 60, height=0.7, color=NEW if moved else FIRST, edgecolor="white", linewidth=0.5, zorder=3)
        ax.set_yticks(range(len(names)), names)
        ax.set_title(title, loc="left", fontsize=10)
        ax.set_xlim(0, 24)
        ax.invert_yaxis()
        _style(ax)
    axes[1].set_xlabel("Hours after the breakdown")
    _legend(fig, [Patch(color=FIRST, label="same machine in both plans"), Patch(color=NEW, label="moved to another machine"), Patch(color=STOP, label="maintenance"), Patch(facecolor="none", edgecolor="#c0392b", hatch="////", label="expected repair")])
    return _save(fig, "A breakdown, and the plan before and after it", f"Mini-Fab, combined, {MAIN} lots, seed {e['seed']}: machine {e['machine']} stops {now / 60:.0f} hours after the start. Only the mean repair time is known. Runs that began before are not shown.", out / "rescheduling.png")


def queues(data: Data, out: Path) -> str:
    """Lots that wait at the busiest group, mean over the seeds."""
    lots, kind, fewer = SIZES[2], "combined", False
    fig, axes = _start(9.6, 3.6, 1, 2)
    stored = {s["key"]: s["schedule"] for s in read_schedules(data.folder / "schedules.jsonl.gz") if s["case"]["lots"] == lots and s["case"]["kind"] == kind and s["method"] == DYNAMIC and s["case"]["load"] is None}
    for ax, factory in zip(axes, FACTORIES):
        rule = data.best[factory][kind]
        seeds = [s for s in range(1, SEEDS[lots] + 1) if f"{Case(factory, kind, lots, s).name}/{DYNAMIC}" in stored]
        fewer |= len(seeds) < SEEDS[lots]
        problems = {s: make(Case(factory, kind, lots, s)) for s in seeds}
        group = data.runs(factory, kind, rule, lots)[0]["bottleneck"]
        end = min(p.observed for p in problems.values())
        grid = range(0, end, 30)
        for name, colour, traces in ((rule, RULE, {s: simulate(p, RulePolicy(rule, chosen(factory, kind).rules[rule])) for s, p in problems.items()}), ("dynamic", NEW, {s: expand(stored[f"{Case(factory, kind, lots, s).name}/{DYNAMIC}"]) for s in seeds})):
            total = [0.0] * len(grid)
            for s, p in problems.items():
                steps, i, now = queue(p, traces[s], group), 0, 0
                for k, minute in enumerate(grid):
                    while i < len(steps) and steps[i][0] <= minute:
                        now, i = steps[i][1], i + 1
                    total[k] += now / len(problems)
            ax.plot([m / 1440 for m in grid], total, color=colour, linewidth=1.8, label=name)
        ax.set_title(f"{FACTORY[factory]}: {group}", loc="left", fontsize=10)
        ax.set_xlabel("Days")
        ax.set_ylabel("Lots that wait")
        ax.set_ylim(bottom=0)
        _style(ax, "y")
    _legend(fig, [_mark(RULE, "", "the best rule of the pilot", "-"), _mark(NEW, "", "dynamic", "-")])
    return _save(fig, "The queue at the busiest group", f"Scenario combined, {lots} lots, mean of {SEEDS[lots]} problems, until the last planned release." + fewer * " Without the problems in which a run failed.", out / "queue.png")


def delivery(data: Data, out: Path) -> str:
    """On-time delivery and cycle time."""
    fig, axes = _start(9.6, 5.4, 2, 2, sharex=True)
    for row, factory in zip(axes, FACTORIES):
        for ax, name, scale, title in ((row[0], "on_time", 100, "lots on time, %"), (row[1], "mean_cycle_time", 1 / 60, "mean cycle time, hours")):
            for i, kind in enumerate(KINDS):
                for k, (method, colour) in enumerate(((data.best[factory][kind], RULE), (LOOK_AHEAD, AHEAD), (DYNAMIC, NEW))):
                    value = scale * data.mean(factory, kind, method, name)
                    if isinstance(value, Failed):
                        ax.annotate("failed", (i + (k - 1) * 0.27, 0), xytext=(0, 2), textcoords="offset points", ha="center", rotation=90, fontsize=6.5, color=MUTED)
                        continue
                    ax.bar(i + (k - 1) * 0.27, value, width=0.25, color=colour)
                    ax.annotate(f"{value:.0f}", (i + (k - 1) * 0.27, value), xytext=(0, 2), textcoords="offset points", ha="center", fontsize=7, color=INK)
            ax.set_xticks(range(len(KINDS)), KINDS, fontsize=8)
            ax.set_title(f"{FACTORY[factory]}: {title}", loc="left", fontsize=10)
            _style(ax, "y")
    from matplotlib.patches import Patch

    _legend(fig, [Patch(color=RULE, label="best rule of the pilot"), Patch(color=AHEAD, label="look-ahead"), Patch(color=NEW, label="dynamic")])
    return _save(fig, "Delivery and cycle time", f"Mean of {SEEDS[MAIN]} problems with {MAIN} lots. Cycle time: lots that came after minute 0.", out / "delivery.png")


def solver(data: Data, out: Path) -> str:
    """Time and quality by the size of the problem."""
    rows = data.timing["rows"]
    sizes = list(dict.fromkeys(r["asked"] for r in rows))
    fig, axes = _start(9.6, 3.8, 1, 3)
    lines = {"work 0.5": ("#cfa8d0", "o"), "work 2": ("#b065b1", "o"), "work 8": ("#6b1f6c", "o"), "CP-SAT alone, work 2": (AHEAD, "^"), "eight workers": (RULE, "s")}
    for ax, title, get in ((axes[0], "Seconds", lambda f: middle([r["seconds"] for r in f])), (axes[1], "Against the best rule, %", lambda f: 100 * (sum(r["value"] for r in f) / max(1, sum(r["rule"] for r in f)) - 1)), (axes[2], "Median gap to the proven bound, %", lambda f: 100 * middle([r["gap"] for r in f]))):
        for setting, (colour, marker) in lines.items():
            ax.plot(range(len(sizes)), [get([r for r in rows if (r["asked"], r["setting"]) == (n, setting)]) for n in sizes], color=colour, marker=marker, markersize=5, linewidth=1.8)
        ax.set_xticks(range(len(sizes)), sizes)
        ax.set_xlabel("Operations in the problem")
        ax.set_title(title, loc="left", fontsize=10)
        _style(ax, "y")
    axes[0].set_yscale("log")
    _legend(fig, [_mark(colour, marker, setting, "-") for setting, (colour, marker) in lines.items()])
    return _save(fig, "The solver by the size of the problem", "Both factories, three planning problems each, one after the other on a quiet Apple M2. Eight workers had the time of \"work 2\".", out / "solver.png")


def hidden(data: Data, out: Path) -> str:
    """What is left if the real processing times differ from the planned ones."""
    fig, axes = _start(9.6, 3.6, 1, 2, sharey=True)
    for ax, kind in zip(axes, ("normal", "combined")):
        for factory, colour, marker, aside in (("mini-fab", RULE, "o", -0.4), ("synthetic", NEW, "D", 0.4)):
            points = []
            for x, spread in ((0, 0), (10, 0.1), (25, 0.25)):
                c = changed(data, factory, kind, {"spread": spread} if spread else {}, "", data.best[factory][kind], DYNAMIC, HIDDEN_SEEDS)
                if isinstance(c, Failed):
                    _missing(ax, x + 4 * aside, 0)
                else:
                    points.append((x, c))
            ax.plot([x + aside for x, _ in points], [100 * c.change for _, c in points], color=colour, marker=marker, linewidth=1.8, markersize=6)
            for x, c in points:
                ax.plot([x + aside] * 2, [100 * c.low / c.old, 100 * c.high / c.old], color=colour, linewidth=1, alpha=0.6)
        ax.axhline(0, color=MUTED, linewidth=1)
        ax.set_title(f"Scenario {kind}", loc="left", fontsize=10)
        ax.set_xticks([0, 10, 25], ["exact", "up to 10%", "up to 25%"])
        ax.set_xlim(-2, 27)
        ax.set_xlabel("Hidden difference between real and planned times")
        _style(ax, "y")
    axes[0].set_ylabel("Change against the rule, %")
    _legend(fig, [_mark(RULE, "o", FACTORY["mini-fab"], "-"), _mark(NEW, "D", FACTORY["synthetic"], "-")])
    return _save(fig, "If the real processing times differ from the planned ones", f"Weighted tardiness of dynamic against the best rule of the pilot, seeds 1 to {HIDDEN_SEEDS}, {MAIN} lots, 95% intervals without correction.", out / "hidden.png")


FIGURES = (comparison, methods, gantt, rescheduling, queues, delivery, solver, hidden)
SOURCES = ("runs.csv", "schedules.jsonl.gz", "example.json", "timing.json")


def draw(data: Data) -> list[str]:
    """All figures, and a file that says from which results they were drawn."""
    from .report import hashes

    names = [figure(data, data.folder) for figure in FIGURES]
    (data.folder / "figures.json").write_text(json.dumps({"drawn_from": hashes(data.folder, SOURCES), "figures": hashes(data.folder, names)}, indent=1) + "\n", encoding="utf-8")
    return names
