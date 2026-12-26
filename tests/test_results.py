"""The published results are complete, follow the rules, agree with the pages that quote them, and are anonymous."""
import hashlib
import json
import multiprocessing
import re
import subprocess
from pathlib import Path

import pytest

from benchmarks import notes, report
from benchmarks.collect import from_schedule, read_rows, recheck, text
from benchmarks.figures import SOURCES
from benchmarks.matrix import FOLLOW_UP_SEEDS, MAIN, SEEDS, cells, final, follow_up, sensitivity
from benchmarks.timing import SETTINGS
from fab_scheduling.experiments import DYNAMIC, LOOK_AHEAD, ORDER, PRIORITY, chosen, compact, outcome
from fab_scheduling.rules import RULES
from fab_scheduling.scenarios import FACTORIES, Case, make

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs/results"
PRIVATE = re.compile(r"/Users/|/home/|/private/|[\w.+-]+@[\w-]+\.\w{2,}|\b[\w-]+\.(local|lan)\b")


@pytest.fixture(scope="module")
def data():
    return report.Data()


# --- The rules ------------------------------------------------------------------------------


def test_the_rules_are_the_ones_from_before_the_final_runs():
    assert hashlib.sha256((ROOT / "docs/protocol.md").read_bytes()).hexdigest() == "a02e1b8d754b6409b8cb9fa6ae0fb43a20e9c3ac25a86eb0aefdebf6fc01f832"


def test_every_planned_run_is_published_and_no_other():
    planned = {j.key(m): j for plan in (final, sensitivity) for j in plan() for m in j.methods}
    rows = {r["key"]: r for r in read_rows(RESULTS / "runs.csv")}
    assert rows.keys() == planned.keys()
    assert {key: r["settings"] for key, r in rows.items()} == {key: j.settings.mark for key, j in planned.items()}
    # Without local changes: the commit that published the rules, and for 20 runs of look-ahead the next one, which added them
    assert {(r["commit"], r["method"] == LOOK_AHEAD and "interval" in r["label"]) for r in rows.values()} == {("90db014e0a1eb480357139fa741b8035164d0492", False), ("7aa863881693fd6cccfc8bb437cab3e75ce69246", True)}


def test_the_follow_up_was_written_down_before_its_runs():
    rows = {r["key"]: r for r in read_rows(RESULTS / "follow-up/runs.csv")}
    assert {key: r["settings"] for key, r in rows.items()} == {j.key(m): j.settings.mark for j in follow_up() for m in j.methods}
    assert {r["commit"] for r in rows.values()} == {"d5c2055570a84e6db28ee9098eceb3565c438ca2"}


def test_published_schedules_are_valid_and_have_the_published_results():
    """A part of them. ``python -m benchmarks.collect --check --out docs/results`` checks all."""
    assert recheck(RESULTS, every=25) == [] == recheck(RESULTS / "follow-up", every=5)


@pytest.mark.parametrize("case", [Case("mini-fab", "combined", MAIN, 3), Case("synthetic", "urgent", MAIN, 4), Case("synthetic", "breakdowns", 20, 5), Case("mini-fab", "normal", 100, 2)])
def test_the_rules_give_the_published_schedules_on_every_computer(data, case):
    settings = chosen(case.factory, case.kind)
    for method in (*settings.rules, LOOK_AHEAD):
        trace, _ = outcome(make(case), method, settings, None, {})
        found, published = from_schedule(make(case), trace, json.loads(json.dumps(compact(trace)))), data.usual[case.factory, case.kind, case.lots, case.seed, method]
        assert {name: text(value) for name, value in found.items()} == {name: text(published[name]) for name in found}, method


def test_the_columns_about_plans_follow_from_the_plans():
    for folder in (RESULTS, RESULTS / "follow-up"):
        plans = {}
        for p in read_rows(folder / "plans.csv.gz"):
            plans.setdefault(p["key"], []).append(p)
        for r in read_rows(folder / "runs.csv"):
            own = plans.pop(r["key"], [])
            assert bool(own) == (r["method"] not in RULES), r["key"]
            if own:
                gaps, compared, seconds = [p["gap"] for p in own if p["status"] and p["gap"] is not None], sum(p["compared"] for p in own), [p["seconds"] for p in own]
                assert (r["calculations"], r["from_solver"]) == (len(own), sum(p["chosen"] == "solver" for p in own)), r["key"]
                assert (r["without_schedule"], r["proven"]) == (sum(p["status"] == "UNKNOWN" for p in own), sum(p["status"] == "OPTIMAL" or p["status"] != "" and p["gap"] == 0 for p in own)), r["key"]
                assert (r["faults"], r["braked"], r["without_answer"]) == (sum(bool(p["fault"]) for p in own), sum(p["braked"] == "True" for p in own), 0), r["key"]
                assert r["median_gap"] == (pytest.approx(report.middle(gaps), rel=1e-4) if gaps else None), r["key"]
                assert (r["median_plan_seconds"], r["longest_plan_seconds"]) == (pytest.approx(report.middle(seconds), rel=1e-4), pytest.approx(max(seconds), rel=1e-4)), r["key"]
                assert r["moved_share"] is None or r["moved_share"] == pytest.approx(sum(p["moved"] for p in own) / compared, rel=1e-4), r["key"]
        assert not plans


def test_every_method_met_the_same_problem(data):
    """What follows from the problem alone is equal in all rows of a problem."""
    groups = {}
    for r in data.rows:
        groups.setdefault(tuple(r[c] for c in ("factory", "kind", "lots", "seed", "load", "tightness", "interruption", "trouble", "spread")), set()).add((r["observed"], r["bottleneck"], r["breakdowns"]))
    assert groups and all(len(g) == 1 for g in groups.values())


# --- The pages ------------------------------------------------------------------------------


def spread(values, form=".0%"):
    """The smallest and the largest size of a change, as the pages write it."""
    values = sorted(abs(v) for v in values)
    return f"{values[0]:{form}} to {values[-1]:{form}}"


def ratio(data, factory, kind, new, old, name="weighted_tardiness", **which):
    return data.mean(factory, kind, new, name, **which) / data.mean(factory, kind, old, name, **which) - 1


def claims(data, more=()) -> dict[str, tuple[str, ...]]:
    """What the pages say in words, with every number calculated from the published runs. {page: phrases}"""
    main, best = data.main(), data.best
    everywhere, surprising = list(main), [c for c in main if c[1] in report.SURPRISES]
    first = [a for a, _ in main.values()]
    second = {c: b for c, (_, b) in main.items()}
    solver = [b.change for b in second.values() if b.verdict == "better"]
    assert [a.verdict for a in first] == ["better"] * 12 and all(b.change < 0 for b in second.values())
    share = [ratio(data, *c, LOOK_AHEAD, best[c[0]][c[1]]) / ratio(data, *c, DYNAMIC, best[c[0]][c[1]]) for c in everywhere]
    order, priority = ([data.mean(*c, m) / data.mean(*c, best[c[0]][c[1]]) for c in surprising] for m in (ORDER, PRIORITY))
    points = [round(100 * (data.mean(*c, DYNAMIC, "on_time") - data.mean(*c, best[c[0]][c[1]], "on_time"))) for c in everywhere]
    against_rule = {name: [ratio(data, *c, DYNAMIC, best[c[0]][c[1]], name) for c in everywhere] for name in ("max_tardiness", "mean_cycle_time", "makespan")}
    runs = [r for c in everywhere for r in data.runs(*c, DYNAMIC)]
    by_cell = [data.runs(*c, DYNAMIC) for c in everywhere]
    plans = [[sum(r[n] for r in rows) / sum(r["calculations"] for r in rows) for rows in by_cell] for n in ("from_solver", "proven")]
    gaps, seconds = ([report.middle([r[n] for r in rows]) for rows in by_cell] for n in ("median_gap", "median_plan_seconds"))
    moved = [data.mean(*c, DYNAMIC, "moved_share") for c in everywhere]
    ordinary = [data.mean(f, k, DYNAMIC, "ordinary_weighted_tardiness") / data.mean(f, "normal", DYNAMIC) for f in FACTORIES for k in ("urgent",)]
    rules = [max(data.mean(*c, r) for r in RULES) / min(data.mean(*c, r) for r in RULES) for c in everywhere]
    flow = [ratio(data, f, k, DYNAMIC, best[f][k], "throughput_per_day", lots=100) for f, k in cells(100)]
    recovery = [ratio(data, *c, DYNAMIC, best[c[0]][c[1]], "recovery") for c in surprising if c[1] != "urgent"]
    timed = lambda setting, least: [r for r in data.timing["rows"] if r["setting"] == setting and r["asked"] >= least]  # noqa: E731
    assert not any(r["value"] < r["rule"] for r in timed("CP-SAT alone, work 2", 100)) and all(r["value"] < r["rule"] for r in timed("work 2", 100)) and len(timed("work 2", 100)) == 18
    assert all(r["status"] == "OPTIMAL" for s in SETTINGS for r in timed(s, 10) if r["asked"] <= 25)
    assert sum(r["value"] < r["rule"] for r in timed("eight workers", 200) if r["asked"] == 200) == 3 and not any(r["value"] < r["rule"] for r in timed("eight workers", 400))
    improved = {n: [sum(r["value"] for r in rows) / sum(r["rule"] for r in rows) - 1 for f in FACTORIES for rows in [[r for r in timed("work 2", n) if r["asked"] == n and r["factory"] == f]]] for n in (100, 200, 400)}
    hidden = {(line[0], line[1], line[2]): line[7] for line in rows_of(report.hidden_table(data))}
    ten, twenty_five = ([v for k, v in hidden.items() if f"{n}% off" in k[2]] for n in (10, 25))
    high = lambda text: float(re.search(r"to ([+-]?\d+)%", text)[1])  # noqa: E731
    assert [high(v) < 0 for v in ten].count(True) == 3 and not any(high(v) < 0 for v in twenty_five) and hidden["Synthetic", "normal", "hidden times up to 25% off"] == "+92% (+49% to +136%)"
    kept = [int(re.match(r"-(\d+)%", v)[1]) for v in ten if high(v) < 0]
    changes = [line[7] for line in rows_of(report.sensitivity_table(data))]
    sizes = [int(re.match(r"-(\d+)%", v)[1]) for v in changes]
    assert len(changes) == 22 and SEEDS[MAIN] == 20 and all(r["faults"] == r["braked"] == r["without_answer"] == 0 for r in runs)
    fresh = {(line[0], line[1], line[2]): line[5:] for line in rows_of(report.hourly_table(data))}
    failing, others = ("Synthetic", "normal"), [fresh["Mini-Fab", "normal", "look-ahead"], fresh["Mini-Fab", "combined", "look-ahead"], fresh["Synthetic", "combined", "look-ahead"]]
    solver_eight, solver_one, solver_old, solver_new, _ = fresh[*failing, "dynamic"]
    better = spread(int(line[3].split("%")[0]) / 100 for line in others)
    assert all(high(line[3]) < 0 < high(line[2]) for line in others) and high(solver_new) > 0 and high(fresh[*failing, "look-ahead"][3]) > 0 and float(solver_old.split("(")[1].split("%")[0]) > 0
    share_of = lambda label, name: sum(data.follow_up["synthetic", "normal", s, DYNAMIC, label][name] for s in FOLLOW_UP_SEEDS) / 10  # noqa: E731
    pairs = [line for line in rows_of(report.pairs_table(data))]
    p = [float(v.lstrip("<")) for line in pairs for v in (line[3], line[6])]
    assert [v < 0.05 / 12 for v in p] == [c.verdict == "better" for c2 in main.values() for c in c2]
    done = [r["status"] for r in data.rows]
    assert all(v < 0 for name in ("max_tardiness", "mean_cycle_time") for v in against_rule[name]) and min(share) > 0
    assert min(RULES, key=lambda r: data.mean("synthetic", "combined", r)) == "CR"
    hindsight = f"{-ratio(data, 'synthetic', 'combined', DYNAMIC, 'CR'):.0%}"
    waits = [ratio(data, *c, DYNAMIC, best[c[0]][c[1]], "bottleneck_wait") for c in everywhere]
    shorter, large_waits = [w for w in waits if w < -0.09], [ratio(data, f, k, DYNAMIC, best[f][k], "bottleneck_wait", lots=100) for f, k in cells(100)]
    assert len(shorter) == 8 and max(abs(w) for w in waits if w not in shorter) < 0.06
    assert [c for c in everywhere if min(RULES, key=lambda r: data.mean(*c, r)) != best[c[0]][c[1]]] == [("synthetic", "combined")]
    large = {c: f"{-data.against(*c, best[c[0]][c[1]], lots=100).change:.0%}" for c in cells(100)}
    every, usual = read_rows(RESULTS / "plans.csv.gz"), {r["key"] for r in runs}
    own = [p for p in every if p["key"] in usual]
    shares = [p["moved"] / p["compared"] for p in own if p["compared"]]
    blind = [p for p in own if p["status"] == "UNKNOWN"]
    unknown, helped, hardest = len(blind) / len(own), sum(p["chosen"] == "solver" for p in blind) / len(blind), max(p["seconds"] for p in every if p["key"].endswith("work*4"))
    assert 0.2 < sum(s == 0 for s in shares) / len(shares) < 0.3
    shown = json.loads((RESULTS / "example.json").read_text(encoding="utf-8"))
    day = [sum(r["machine"] == "C" and shown["now"] <= r["start"] < shown["now"] + 1440 for r in shown[plan]) for plan in ("after", "before")]
    assert set(done) == {"completed"}
    gain, reached, seconds_text = spread(a.change for a in first), spread(share), f"{min(seconds):.1f} to {max(seconds):.1f} seconds"
    return {
        "README.md": (
            f"came back ({solver_old.split(' ')[0]})", f"gone ({solver_new.replace(' (', ', 95% interval ')}", f"hourly plans was {better} better", f"took {({7: 'seven'})[round(share_of('hourly', 'seconds') / share_of('', 'seconds'))]} times as long",
            f"had {gain} less weighted tardiness than the rule that was best in the pilot, in all 12", f"Against that one, the gain is {hindsight}.", f"with breakdowns or urgent lots: {spread(a.change for c, (a, _) in main.items() if c in surprising)} less", f"already reaches {reached} of the gain", f"another {spread(solver)} in {len(solver)} of 12",
            f"never renewed was {min(priority) - 1:.0%} to {max(priority) - 1:.0%} worse than the rule", f"weighted tardiness was {min(order):.0f} to {max(order):.0f} times as high", f"unexpected happened ({large['mini-fab', 'normal']} and {large['synthetic', 'normal']})", f"it was {large['synthetic', 'combined']} in the synthetic fab, and {large['mini-fab', 'combined']} in the Mini-Fab",
            f"rose by {min(points)} to {max(points)} percentage points", f"cycle time fell by only {spread(against_rule['mean_cycle_time'])}", f"({-min(against_rule['makespan']):.0%} shorter to {max(against_rule['makespan']):.0%} longer)", f"Only {spread(plans[1])} of the plans", f"bound was {spread(gaps)}", f"{len(done):,} final simulations", f"by {-max(max(v) for v in improved.values()):.0%} to {-min(min(v) for v in improved.values()):.0%} on average", "**92% more**",
            f"took {seconds_text} (medians)", f"at most {max(r['longest_plan_seconds'] for r in runs):.0f}.", f"moves on average {spread(moved)} of the operations", f"single plans up to {max(shares):.0%}", "all 1,160 schedules", f"machine C starts {day[0]} runs instead of {day[1]} in the first 24 hours"),
        "docs/results/README.md": (
            f"{solver_old.split(' ')[0]} with dynamic, {fresh[*failing, 'look-ahead'][2].split(' ')[0]} with look-ahead", f"with dynamic ({solver_new.split(' ')[0]}) and with look-ahead ({fresh[*failing, 'look-ahead'][3].split(' ')[0]})", f"by {better}. With a plan", f"dynamic has {solver_one} and look-ahead {fresh[*failing, 'look-ahead'][1]}",
            f"{share_of('hourly', 'plans'):.0f} instead of {share_of('', 'plans'):.0f} plans", f"{share_of('hourly', 'seconds'):.0f} instead of {share_of('', 'seconds'):.0f} seconds",
            f"with {gain} less weighted tardiness", f"part in {len(solver)} of 12,** with {spread(solver)} less than look-ahead. With surprises, it is {sum(second[c].verdict == 'better' for c in surprising)} of 6", f"({second['synthetic', 'combined'].change:.0%})", f"reaches {reached} of it",
            f"plan-order has {min(order):.0f} to {max(order):.0f} times", f"is {min(priority) - 1:.0%} to {max(priority) - 1:.0%} worse than the rule", f"up to {max(rules):.1f} times", f"the gain of dynamic is {-ratio(data, 'synthetic', 'combined', DYNAMIC, 'CR'):.0%} and not {-ratio(data, 'synthetic', 'combined', DYNAMIC, 'ATC'):.0%}",
            f"{data.mean('synthetic', 'normal', 'ATC', lots=20):.0f} becomes {data.mean('synthetic', 'normal', DYNAMIC, lots=20):.0f}", f"with {-ratio(data, 'mini-fab', 'normal', DYNAMIC, 'ATC', lots=100):.0%} and {-ratio(data, 'synthetic', 'normal', DYNAMIC, 'ATC', lots=100):.0%} against the rule",
            f"{min(points)} to {max(points)} percentage points more", f"by {spread(against_rule['max_tardiness'])}", f"{spread(against_rule['mean_cycle_time'])} shorter", f"between {-min(against_rule['makespan']):.0%} shorter and {max(against_rule['makespan']):.0%} longer",
            f"differs by at most {max(map(abs, flow)):.0%}", f"between {-min(recovery):.0%} less and {max(recovery):.0%} more time", f"moves {spread(moved)} of the operations", f"single ones move up to {max(shares):.0%}", f"**In {unknown:.0%} of the plannings, CP-SAT found no schedule", f"a better plan in {helped:.0%} of these cases", f"it took up to {hardest:.0f}.", *more, f"In {spread(plans[0])} of the plannings", f"Only {spread(plans[1])} of the plans", f"bound is {spread(gaps)}",
            f"{-improved[100][0]:.0%} at 100 operations, {spread(improved[200])} at 200, and {spread(improved[400])} at 400", f"at most {max(r['seconds'] for s in SETTINGS for r in timed(s, 10) if r['asked'] <= 25):.1f} seconds", seconds_text, f"at most {max(r['longest_plan_seconds'] for r in runs):.0f}.",
            f"three of four gains remain ({min(kept)}% to {max(kept)}%)", "92% *more* weighted tardiness than ATC (+49% to +136%)", f"all 22 rows,** by {min(sizes)}% to {max(sizes)}%", f"in only {sum(high(v) < 0 for v in changes)} of them", f"All {len(done):,} runs were completed"),
        "docs/analysis.md": (
            f"gone with hourly plans ({solver_new.replace(' (', ', ')}", f"shortens this wait by {spread(shorter)} in eight of the 12", f"between {-min(large_waits):.0%} shorter and {max(large_waits):.0%} longer", f"hourly plans was {better} better", f"but {sizes[13]}% better in the synthetic fab",
            f"for {data.mean('mini-fab', 'normal', 'ATC', 'utilization', lots=100):.0%} of the time", f"up to {max(rules):.1f} times", f"about {({5: 'five'})[round(data.mean('synthetic', 'combined', DYNAMIC, 'bottleneck_queue', lots=100))]} lots wait",
            f"waits {data.mean('mini-fab', 'bottleneck', 'ATC', 'bottleneck_wait'):.0f} minutes there with ATC and {data.mean('mini-fab', 'bottleneck', DYNAMIC, 'bottleneck_wait'):.0f} with dynamic", f"{gain} less weighted tardiness", f"{min(points)} to {max(points)} percentage points more", f"against that one the gain is {hindsight}", f"Between {reached.replace(' to ', ' and ')} of the gain",
            f"had {min(order):.0f} to {max(order):.0f} times", f"was {min(priority) - 1:.0%} to {max(priority) - 1:.0%} worse", *(f"from {data.mean('mini-fab', 'normal', m):,.0f} to {data.mean('mini-fab', 'urgent', m, 'ordinary_weighted_tardiness'):,.0f}" for m in ("ATC", DYNAMIC)),
            f"only {data.mean('mini-fab', 'urgent', DYNAMIC, 'urgent_on_time'):.0%} of the urgent lots", f"{seconds_text} (medians) and at most {max(r['longest_plan_seconds'] for r in runs):.0f}", f"moves on average {spread(moved)} of the planned work", f"up to {max(rules[6:]):.1f} times the", f"up to {max(rules[:6]):.1f} times in the Mini-Fab", "dynamic was 92% worse", f"dynamic was only {min(sizes)}% better in the Mini-Fab"),
    } | {"factors": (f"{min(ordinary):.1f} to {max(ordinary):.1f}",)}


def extra() -> tuple[str, ...]:
    """The numbers from benchmarks.notes, which simulates rules again."""
    with multiprocessing.get_context("spawn").Pool(3) as pool:
        maintenance, first, normal = (pool.apply_async(f) for f in (notes.breakdowns_as_maintenance, notes.first_breakdown, notes.settings_of_normal))
        maintenance, first, normal = maintenance.get(), first.get(), normal.get()
    late, lots = notes.impossible_due_dates()
    assert min(first["left after a day"]) > 0.5 and first["problems"] == 20 and min(maintenance["synthetic"]) > 0 > max(maintenance["mini-fab"])
    return (f"{spread(maintenance['synthetic'])} higher in the synthetic fab and {spread(maintenance['mini-fab'])} lower in the Mini-Fab", f"after {first['hours']:.0f} hours on average, and then only {spread(first['left at the first breakdown'])} are left",
            f"in {min(first['same result'])} to {max(first['same result'])} of 20 problems", f"between {-min(normal):.0%} lower and {max(normal):.0%} higher than in this table",
            f"about {late / lots:.0%} of the ordinary lots in the synthetic fab cannot be on time ({late} of {lots})")


def rows_of(text: str) -> list[list[str]]:
    return [[cell.strip() for cell in line.strip("|").split(" | ")] for line in text.splitlines()[2:]]


def test_the_numbers_in_the_text_follow_from_the_runs(data):
    found = claims(data, extra())
    found["docs/results/README.md"] += tuple(f"have {f} times the weighted tardiness they had without" for f in found.pop("factors"))
    for page, phrases in found.items():
        text = re.sub(r"\s+", " ", (ROOT / page).read_text(encoding="utf-8"))
        assert [p for p in phrases if p not in text] == [], page


def test_the_figures_were_drawn_from_these_results():
    found = json.loads((RESULTS / "figures.json").read_text(encoding="utf-8"))
    assert found == {"drawn_from": report.hashes(RESULTS, SOURCES), "figures": report.hashes(RESULTS, [p.name for p in RESULTS.glob("*.png")])}
    pages = "".join((ROOT / page).read_text(encoding="utf-8") for page in ("README.md", "docs/results/README.md"))
    assert all(name in pages for name in found["figures"])


def test_the_tables_follow_from_the_runs():
    report.main(["--check"])


def tracked():
    listed = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True)
    if listed.returncode or not listed.stdout:
        pytest.skip("not a Git repository")
    return [ROOT / name for name in listed.stdout.splitlines() if (ROOT / name).exists()]


def test_no_page_has_a_broken_link():
    for page in (p for p in tracked() if p.suffix == ".md"):
        text = page.read_text(encoding="utf-8")
        for link in re.findall(r"\]\((?!https?://|mailto:)([^)\s]+)\)", text):
            path, _, anchor = link.partition("#")
            target = (page.parent / path).resolve() if path else page
            assert target.exists(), f"{page.name}: {link}"
            if anchor:
                titles = [re.sub(r"[^\w\- ]", "", t.lower()).strip().replace(" ", "-") for t in re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)]
                assert anchor in titles, f"{page.name}: {link}"


def test_nothing_private_is_published():
    for path in tracked():
        if path.suffix not in (".png", ".gz") and path != Path(__file__):
            found = {m[0] for m in PRIVATE.finditer(path.read_text(encoding="utf-8"))}
            assert not found, f"{path.name}: {found}"
