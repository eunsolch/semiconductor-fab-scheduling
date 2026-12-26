"""The tables, built from invented results for exactly the planned runs."""
import pytest

from benchmarks import report
from benchmarks.collect import CASE, table
from benchmarks.matrix import final, follow_up, planning, sensitivity, spread
from benchmarks.timing import SETTINGS, limits_of
from fab_scheduling.experiments import DYNAMIC, LOOK_AHEAD, REFERENCE

NUMBERS = ("on_time mean_tardiness max_tardiness mean_cycle_time p95_cycle_time flow_factor makespan observed throughput_per_day mean_wip unfinished_at_end bottleneck_queue bottleneck_wait utilization setup_share mean_batch ordinary_weighted_tardiness "
           "seconds urgent_weighted_tardiness urgent_on_time recovery plans moved_share mean_shift from_solver median_gap proven median_plan_seconds longest_plan_seconds without_schedule utilization_E setup_share_E down_share_E utilization_F setup_share_F down_share_F").split()


def late(method: str, seed: int, label: str = "") -> int:
    """dynamic halves the tardiness of the rules, look-ahead lies 1 to 3 below dynamic or above it. Later seeds are much worse."""
    base = 1000 * seed + 7 * seed % 11
    return {DYNAMIC: base // 2, LOOK_AHEAD: base // 2 + (-1) ** seed * (seed % 3 + 1), REFERENCE: base // 4}.get(method, base) + (3 if label else 0)


def rows(plans=(final, sensitivity)) -> list[dict]:
    return [{"key": j.key(m), **{c: getattr(j.case, c) for c in CASE}, "label": j.label, "method": m, "status": "completed", "error": "", "weighted_tardiness": late(m, j.case.seed, j.label), "bottleneck": "E", "down_share": 0.0, "breakdowns": 2, "faults": 0, "braked": 0, "without_answer": 0, "settings": j.settings.mark, "commit": "abc", **dict.fromkeys(NUMBERS, 1.5), "down_share_E": 0.0}
            for plan in plans for j in plan() for m in j.methods]


def results(folder, found) -> report.Data:
    (folder / "runs.csv").write_text(table(found), encoding="utf-8")
    (folder / "pilot_planning.csv").write_text(table(rows([planning])), encoding="utf-8")
    (folder / "pilot_spread.csv").write_text(table(rows([spread])), encoding="utf-8")
    (folder / "follow-up").mkdir(exist_ok=True)
    (folder / "follow-up/runs.csv").write_text(table(rows([follow_up])), encoding="utf-8")
    return report.Data(folder)


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    return results(tmp_path_factory.mktemp("results"), rows())


def test_every_table_can_be_made_from_the_planned_runs(data):
    for name, make in report.TABLES.items():
        if name != "timing":
            lines = make(data).splitlines()
            assert len(lines) > 3 and len({line.count("|") for line in lines}) == 1, name


def test_the_second_question_follows_only_the_answer_better(data):
    for first, second in data.main().values():
        assert first.pairs == 20 and first.verdict == "better" and second.verdict == "equal within 5%"
    assert report.main_table(data).count("**better**") == 12


def test_the_second_look_counts_the_problems_and_knows_the_best_rule_of_these_seeds(tmp_path):
    found = rows()
    for r in found:  # SPT becomes the best rule of one combination, and dynamic loses there in seed 1
        if (r["factory"], r["kind"], r["lots"], r["label"]) == ("synthetic", "busy", 50, ""):
            r["weighted_tardiness"] = 900 * r["seed"] if r["method"] == "SPT" else 5000 if r["method"] == DYNAMIC and r["seed"] == 1 else r["weighted_tardiness"]
    lines = {line.split(" | ")[1]: line for line in report.pairs_table(results(tmp_path, found)).splitlines() if line.startswith("| Synthetic")}
    assert "| 20 of 20 | <0.0001 | -50% (-50% to -50%) |" in lines["normal"] and "| ATC |" in lines["normal"]
    assert "| 19 of 20 |" in lines["busy"] and "| SPT |" in lines["busy"]


def test_the_follow_up_compares_both_intervals_on_its_own_seeds(data):
    lines = report.hourly_table(data).splitlines()[2:]
    assert [line.split(" | ")[2] for line in lines] == ["look-ahead"] * 4 + ["dynamic"] and "| Synthetic | normal | dynamic |" in lines[-1]
    rule, eight, one = (sum(late(m, s, label) for s in range(21, 31)) / 10 for m, label in (("ATC", ""), (DYNAMIC, ""), (DYNAMIC, "hourly")))
    assert f"| ATC | {rule:,.0f} | {eight:,.0f} | {one:,.0f} |" in lines[-1]


def test_the_reference_is_compared_on_its_own_seeds(data):
    c = data.against("synthetic", "combined", REFERENCE)
    assert c.pairs == 10 and c.new == sum(late(DYNAMIC, s) for s in range(1, 11)) / 10 and c.old == sum(late(REFERENCE, s) for s in range(1, 11)) / 10
    assert "full-knowledge" not in report.methods_table(data) + report.disruptions_table(data)  # they have the means of 20 seeds
    assert report.reference_table(data).count("\n") == 7


def test_a_missing_or_failed_run_is_never_left_out_silently(tmp_path):
    found = rows()
    lost = next(r for r in found if r["method"] == DYNAMIC and (r["factory"], r["kind"], r["lots"], r["seed"]) == ("synthetic", "busy", 50, 7) and not r["label"])
    with pytest.raises(ValueError, match="synthetic, busy, 50 lots, dynamic"):
        report.main_table(results(tmp_path, [r for r in found if r is not lost]))
    lost["status"] = "timed out"
    line = next(x for x in report.main_table(results(tmp_path, found)).splitlines() if "Synthetic | busy" in x)
    assert "1 of 20 failed" in line and "**not compared**" in line and "not asked" in line


def test_one_failed_run_does_not_stop_the_report(tmp_path):
    """The protocol: failed runs are reported with their number, and the means of the method are not compared."""
    found = rows()
    for lots, method in ((50, DYNAMIC), (100, DYNAMIC), (50, LOOK_AHEAD), (50, REFERENCE), (100, "ATC")):
        lost = next(r for r in found if (r["factory"], r["kind"], r["lots"], r["seed"], r["method"], r["label"]) == ("synthetic", "combined", lots, 4, method, "") and r["load"] is None and (r["tightness"], r["trouble"], r["spread"], r["interruption"]) == (1, 1, 0, "resume"))
        lost |= {name: None for name in (*NUMBERS, "weighted_tardiness", "breakdowns", "bottleneck", "down_share")} | {"status": "timed out"}
    data = results(tmp_path, found)
    page = "".join(f"<!-- {name} -->\n<!-- end -->\n" for name in report.TABLES if name != "timing")
    text = report.fill_tables(page, data)
    assert all(f"1 of {n} failed" in text for n in (20, 10, 5)) and "| dynamic | " + str(sum(r["method"] == DYNAMIC for r in found) - 2) + " | 0 | 0 | 2 | 0 |" in report.states_table(data)
    calm = report.main_table(data).splitlines()[2]
    assert "failed" not in calm and "**better**" in calm
    figures = pytest.importorskip("benchmarks.figures")
    pytest.importorskip("matplotlib")
    for draw in (figures.comparison, figures.methods, figures.delivery, figures.hidden):
        assert (tmp_path / draw(data, tmp_path)).stat().st_size > 10_000


def test_results_of_another_version_are_not_accepted(tmp_path):
    for change, message in (({"commit": "abc with local changes"}, "local changes"), ({"settings": "000000000000"}, "other settings")):
        found = rows()
        found[40] |= change
        with pytest.raises(ValueError, match=message):
            results(tmp_path, found)


def test_the_tables_of_the_sensitivity_use_the_same_seeds_in_every_row(data):
    assert report.hidden_table(data).count("\n") == 1 + 2 * 6 and report.sensitivity_table(data).count("\n") == 1 + 2 * 11
    for table_, seeds in ((report.hidden_table(data), 10), (report.sensitivity_table(data), 5)):
        assert {line.split("|")[5].strip() for line in table_.splitlines()[2:]} == {f"{sum(late('ATC', s) for s in range(1, seeds + 1)) / seeds:,.0f}"}


def test_look_ahead_plans_as_often_as_dynamic(data):
    """With another interval, its own runs are used. For the work of the solver there are none, and the usual ones are right."""
    lines = {line.split("|")[3].strip(): line.split("|")[6].strip() for line in report.sensitivity_table(data).splitlines()[2:]}
    usual = sum(late(LOOK_AHEAD, s) for s in range(1, 6)) / 5
    assert lines["planning twice as often"] == lines["planning half as often"] == f"{usual + 3:,.0f}" and lines["four times the solver's work"] == lines["as in the main comparison"] == f"{usual:,.0f}"


def test_the_load_belongs_to_the_group_in_the_row(tmp_path):
    """With 20 lots, another group can be the busiest one in some problems."""
    found = rows()
    for r in found:
        r["utilization_E"] = 0.8
        if r["lots"] == 20 and r["seed"] == 1:
            r |= {"bottleneck": "F", "utilization": 0.99, "utilization_E": 0.6}
    line = report.load_table(results(tmp_path, found)).splitlines()[2]
    assert [c.strip() for c in line.split("|")[3:7]] == ["E", "79%", "80%", "80%"]


def test_the_use_of_every_group_is_in_the_tables(data):
    lines = report.utilization_table(data).splitlines()[2:]
    assert len(lines) == 2 * 2 * 2 and "150.0% / 150.0% / 150.0%" in lines[0]


def test_a_question_that_was_not_asked_is_marked_in_the_figure(tmp_path, monkeypatch):
    figures = pytest.importorskip("benchmarks.figures")
    pytest.importorskip("matplotlib")
    found, notes = rows(), []
    for r in found:
        if (r["factory"], r["kind"], r["method"]) == ("mini-fab", "urgent", DYNAMIC):
            r["weighted_tardiness"] = late("ATC", r["seed"]) + (-1) ** r["seed"] * 900
    data = results(tmp_path, found)
    assert data.main()["mini-fab", "urgent"][1] is None
    monkeypatch.setattr(figures, "_save", lambda fig, title, note, path: notes.append(note) or path.name)
    figures.comparison(data, tmp_path)
    assert "Hollow" in notes[0]


def test_the_pilot_compares_every_setting_on_the_same_seeds(data):
    lines = [[c.strip() for c in line.split("|")[1:-1]] for line in report.planning_table(data).splitlines()[2:]]
    assert len(lines) == 7 and all(len(line) == 7 for line in lines)
    base = sum(late(DYNAMIC, s) for s in range(1000, 1004)) / 4
    assert lines[0][1:5] == [f"{base:,.0f}"] * 4 and lines[0][5] == "100%" and all(line[1:5] == [f"{base + 3:,.0f}"] * 4 for line in lines[1:])


def test_the_smallest_difference_that_twenty_seeds_can_show(data):
    lines = [[c.strip() for c in line.split("|")[1:-1]] for line in report.spread_table(data).splitlines()[2:]]
    assert len(lines) == 12 and all(line[4] == "-50%" for line in lines)
    assert report.detectable([100.0] * 8, [90.0, 110.0] * 4, 20) == pytest.approx(3.2 * 10 * (8 / 7) ** 0.5 / 20**0.5 / 100, rel=0.02)


def test_the_figures_that_need_only_the_table_can_be_drawn(data, tmp_path):
    figures = pytest.importorskip("benchmarks.figures")
    pytest.importorskip("matplotlib")
    data.timing = {"rows": [{"factory": f, "asked": n, "setting": s, "rule": 10, "value": 8, "gap": 0.5, "seconds": 1.0} for f in ("mini-fab", "synthetic") for n in (10, 25) for s in SETTINGS]}
    assert report.timing_table(data).count("-20%") == 4 * len(SETTINGS)
    for draw in (figures.comparison, figures.methods, figures.delivery, figures.hidden, figures.solver):
        assert (tmp_path / draw(data, tmp_path)).stat().st_size > 10_000


def test_the_solver_alone_has_the_work_of_the_experiments_and_no_other_search():
    from benchmarks.timing import first_problem
    from fab_scheduling.cpsat import solve

    problem, rule = first_problem("mini-fab", 1000, 40)
    alone, ours = solve(problem, limits_of("CP-SAT alone, work 2")), solve(problem, limits_of("work 2"))
    assert alone.steps == 0 < ours.steps and abs(alone.work - ours.work) < 0.6 and max(alone.value, ours.value) <= rule
    assert limits_of("eight workers", 3.0).seconds == 3.0 and limits_of("eight workers", 3.0).workers == 8
