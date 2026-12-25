import json

from benchmarks.collect import SOLVER, collect, read_rows, read_schedules, recheck
from fab_scheduling.experiments import METHODS, Job, load, run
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


def test_a_pilot_gives_only_a_table(tmp_path):
    from benchmarks.collect import main

    raw, out = tmp_path / "raw.jsonl", tmp_path / "pilot.csv"
    run([Job(Case("mini-fab", "normal", 6, 1007), ("FIFO", "dynamic"), FEW, "note")], raw, 1, **CALM)
    main([str(raw), "--table", str(out)])
    assert [r["method"] for r in read_rows(out)] == ["FIFO", "dynamic"] and {p.name for p in tmp_path.iterdir()} == {"raw.jsonl", "raw.environment.jsonl", "pilot.csv"}
