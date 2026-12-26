import json
from dataclasses import replace

import pytest

from benchmarks.collect import SOLVER, collect, read_rows, read_schedules, recheck, row
from fab_scheduling.experiments import METHODS, Job, chosen, load, run
from fab_scheduling.scenarios import Case

from .test_experiments import CALM, FEW


def test_results_survive_the_way_into_the_published_files(tmp_path):
    raw, out = tmp_path / "raw.jsonl", tmp_path / "published"
    run([Job(Case("synthetic", "combined", 6, 1007), METHODS, FEW), Job(Case("mini-fab", "normal", 6, 1007, spread=0.1), ("FIFO", "dynamic"), FEW, "note")], raw, 2, **CALM)
    with raw.open("a") as file:
        file.write(json.dumps({**{k: v for k, v in load(raw)[0].items() if k not in ("metrics", "schedule", "plans", "stability")}, "key": "lost", "status": "timed out", "error": "too slow"}) + "\n")
    assert collect([raw], out) == {"runs": 13, "schedules": 5} == {"runs": len(read_rows(out / "runs.csv")), "schedules": len(read_schedules(out / "schedules.jsonl.gz"))}
    rows = {r["key"]: r for r in read_rows(out / "runs.csv")}
    assert rows["lost"]["status"] == "timed out" and rows["lost"]["error"] == "too slow" and rows["lost"]["weighted_tardiness"] is None
    for record in load(raw)[:-1]:
        r = rows[record["key"]]
        assert (r["weighted_tardiness"], r["makespan"], r["status"], r["label"]) == (record["metrics"]["weighted_tardiness"], record["metrics"]["makespan"], "completed", record["label"])
    assert {r["method"] for r in rows.values() if r["plans"]} >= set(SOLVER) and recheck(out) == []
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    collect([raw], out)
    assert before == {p.name: p.read_bytes() for p in out.iterdir()}


def test_the_measures_come_from_the_schedule_and_not_from_the_record(tmp_path):
    """So a corrected measure needs no new runs. A record that contradicts its schedule is refused."""
    raw = tmp_path / "raw.jsonl"
    run([Job(Case("synthetic", "combined", 8, 1007), ("ATC",), FEW)], raw, 1, **CALM)
    record = load(raw)[0]
    right = row(record)
    assert row({**record, "metrics": {**record["metrics"], "mean_cycle_time": 1.0}}) == right and right["mean_cycle_time"] > 1
    with pytest.raises(ValueError, match="does not belong"):
        row({**record, "metrics": {**record["metrics"], "weighted_tardiness": 1}})
    groups = record["metrics"]["groups"]
    assert len(groups) == 6 and all(right[f"{name}_{g}"] == groups[g][name] for g in groups for name in ("utilization", "setup_share", "down_share"))
    assert all(right[f"{kind}_{name}"] is not None for kind in ("ordinary", "urgent") for name in ("mean_tardiness", "max_tardiness", "makespan", "bottleneck_wait"))


def test_a_gap_of_0_is_a_proof_wherever_the_solution_was_found(tmp_path):
    raw = tmp_path / "raw.jsonl"
    run([Job(Case("mini-fab", "normal", 6, 1007), ("dynamic",), FEW)], raw, 1, **CALM)
    record = load(raw)[0]
    plan = {**record["plans"][0], "status": "FEASIBLE"}
    record["plans"] = [{**plan, "gap": 0.0}, {**plan, "gap": 0.5}, {**plan, "gap": None, "status": "UNKNOWN"}, {**plan, "gap": 0.0, "status": "OPTIMAL"}]
    assert row(record)["proven"] == 2 and row(record)["without_schedule"] == 1


def test_a_changed_schedule_is_noticed(tmp_path):
    import gzip

    raw, out = tmp_path / "raw.jsonl", tmp_path / "published"
    run([Job(Case("mini-fab", "normal", 6, 1007), ("dynamic",), FEW)], raw, 1, **CALM)
    collect([raw], out)
    entry = read_schedules(out / "schedules.jsonl.gz")[0]
    entry["schedule"][-1][3] -= 1
    with gzip.open(out / "schedules.jsonl.gz", "wt") as file:
        file.write(json.dumps(entry) + "\n")
    assert any("ends at" in p for p in recheck(out)) and any("other results" in p for p in recheck(out))


def test_the_check_notices_every_changed_number(tmp_path):
    """Also in the runs without a published schedule, which are simulated again."""
    raw, out = tmp_path / "raw.jsonl", tmp_path / "out"
    run([Job(Case("mini-fab", "urgent", 4, 3), (method,), chosen("mini-fab", "urgent")) for method in ("ATC", "look-ahead")] + [Job(Case("mini-fab", "urgent", 4, 3), ("dynamic",), replace(chosen("mini-fab", "urgent"), work=0.1), "quick")], raw, 1, **CALM)
    collect([raw], out)
    assert recheck(out) == [] == recheck(out, look_ahead=True)
    good = (out / "runs.csv").read_text().splitlines()
    names = good[0].split(",")
    for method, name in (("ATC", "weighted_tardiness"), ("ATC", "on_time"), ("dynamic", "max_tardiness"), ("dynamic", "urgent_mean_tardiness"), ("look-ahead", "mean_cycle_time")):
        lines = [line.split(",") for line in good]
        next(line for line in lines if line[names.index("method")] == method)[names.index(name)] = "0.123"
        (out / "runs.csv").write_text("\n".join(map(",".join, lines)) + "\n")
        assert [name in p for p in recheck(out, look_ahead=True)] == [True], (method, name)
        assert bool(recheck(out)) == (method != "look-ahead")


def test_the_check_notices_missing_schedules_and_wrong_names(tmp_path):
    import gzip

    raw, out = tmp_path / "raw.jsonl", tmp_path / "out"
    run([Job(Case("mini-fab", "normal", 4, 3), ("dynamic", "FIFO"), FEW)], raw, 1, **CALM)
    collect([raw], out)
    assert recheck(out) == []
    good = (out / "runs.csv").read_text()
    (out / "runs.csv").write_text(good.replace(",FIFO,", ",EDD,"))
    assert any("does not belong to the key" in p for p in recheck(out))
    (out / "runs.csv").write_text(good)
    with gzip.open(out / "schedules.jsonl.gz", "wt") as file:
        file.write("")
    assert recheck(out) == ["mini-fab-normal-4-3/dynamic: its schedule is missing"]


def test_a_pilot_gives_only_a_table(tmp_path):
    from benchmarks.collect import main

    raw, out = tmp_path / "raw.jsonl", tmp_path / "pilot.csv"
    run([Job(Case("mini-fab", "normal", 6, 1007), ("FIFO", "dynamic"), FEW, "note")], raw, 1, **CALM)
    main([str(raw), "--table", str(out)])
    assert [r["method"] for r in read_rows(out)] == ["FIFO", "dynamic"] and {p.name for p in tmp_path.iterdir()} == {"raw.jsonl", "raw.environment.jsonl", "pilot.csv"}
