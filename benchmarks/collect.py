"""From the raw results of the experiments to the published files.

    python -m benchmarks.collect artifacts/final.jsonl artifacts/sensitivity.jsonl --out docs/results
    python -m benchmarks.collect artifacts/spread.jsonl --table docs/results/pilot_spread.csv    # a pilot: only the table of its runs
    python -m benchmarks.collect --check --out docs/results    # every published schedule again through the validator

``runs.csv`` has one row for each run, also for those that failed. ``schedules.jsonl.gz`` contains every schedule that was made with
the solver, because another computer may find other ones. The schedules of the rules and of look-ahead follow exactly from the
problem, so their checksum is enough. ``plans.csv.gz`` has one row for each plan. All measures are calculated here again from the
schedules, so a corrected measure needs no new runs, and every schedule passes the validator once more.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import sys
from pathlib import Path

from fab_scheduling.experiments import DYNAMIC, ORDER, PRIORITY, REFERENCE, expand, load
from fab_scheduling.metrics import measure
from fab_scheduling.scenarios import Case, make
from fab_scheduling.validator import check, recompute

SOLVER = (DYNAMIC, ORDER, PRIORITY, REFERENCE)
CASE = ("factory", "kind", "lots", "seed", "load", "tightness", "interruption", "trouble", "spread")
TOTAL = ("weighted_tardiness", "mean_tardiness", "max_tardiness", "on_time", "mean_cycle_time", "p95_cycle_time", "flow_factor", "makespan", "observed", "throughput_per_day", "mean_wip", "finished_in_window",
         "unfinished_at_end", "bottleneck", "bottleneck_queue", "bottleneck_wait", "setups", "setup_minutes", "runs", "destroyed")


def checksum(schedule: list) -> str:
    return hashlib.sha256(json.dumps(schedule, separators=(",", ":")).encode()).hexdigest()[:16]


def middle(values: list[float]) -> float | None:
    values = sorted(values)
    return None if not values else (values[(len(values) - 1) // 2] + values[len(values) // 2]) / 2


def row(record: dict) -> dict:
    found = {"key": record["key"], **{c: record["case"][c] for c in CASE}, "label": record["label"], "method": record["method"], "status": record["status"], "error": record.get("error", "") or "; ".join(record.get("violations", []))}
    if record.get("metrics"):
        scenario, trace = make(Case(**record["case"])), expand(record["schedule"])
        metrics = measure(scenario, trace)
        if any(metrics[name] != record["metrics"][name] for name in ("weighted_tardiness", "makespan")) or check(scenario, trace):
            raise ValueError(f"{record['key']}: the schedule does not belong to the result, or breaks a rule")
        found |= {name: metrics[name] for name in TOTAL}
        main = metrics["groups"][metrics["bottleneck"]]
        found |= {"utilization": main["utilization"], "setup_share": main["setup_share"], "down_share": main["down_share"], "mean_batch": max((g["batch"] or 0 for g in metrics["groups"].values()), default=0)}
        found |= {f"{name}_{group}": values[name] for group, values in metrics["groups"].items() for name in ("utilization", "setup_share", "down_share")}
        for kind in ("ordinary", "urgent"):
            part = metrics[kind] or {}
            found |= {f"{kind}_{name}": part.get(name) for name in ("weighted_tardiness", "mean_tardiness", "max_tardiness", "on_time", "mean_cycle_time", "makespan", "bottleneck_wait")}
        recovery = metrics["recovery"] or {"breakdowns": 0, "mean_minutes": None}
        found |= {"breakdowns": recovery["breakdowns"], "recovery": recovery["mean_minutes"], "schedule": checksum(record["schedule"])}
    if plans := record.get("plans"):
        solved = [p for p in plans if p["status"]]
        found |= {"plans": record["stability"]["plans"], "moved_share": record["stability"]["moved_share"], "mean_shift": record["stability"]["mean_shift"], "calculations": len(plans), "from_solver": sum(p["chosen"] == "solver" for p in plans),
                  "median_gap": middle([p["gap"] for p in solved if p["gap"] is not None]), "proven": sum(p["status"] == "OPTIMAL" or p["gap"] == 0 for p in solved), "median_plan_seconds": middle([p["seconds"] for p in plans]), "longest_plan_seconds": max(p["seconds"] for p in plans),
                  "braked": sum(p["braked"] for p in plans), "faults": sum(bool(p["fault"]) for p in plans), "without_answer": sum(p["status"] in ("CRASHED", "TIMEOUT") or p["status"].startswith("ERROR") for p in plans)}
    return found | {"seconds": record.get("seconds"), "peak_mb": record.get("peak_mb"), "settings": record["settings"], "commit": record["commit"]}


def text(value) -> str:
    return "" if value is None else f"{value:.6g}" if isinstance(value, float) else str(value)


def table(rows: list[dict]) -> str:
    names = list(dict.fromkeys(name for r in rows for name in r))
    out = io.StringIO()
    writer = csv.DictWriter(out, names, lineterminator="\n", restval="")
    writer.writeheader()
    writer.writerows({k: text(v) for k, v in r.items()} for r in rows)
    return out.getvalue()


def packed(path: Path, content: str) -> None:
    """The same content always gives the same file."""
    with path.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as file:
        file.write(content.encode())


def collect(raw: list[Path], out: Path) -> dict:
    records = sorted((r for path in raw for r in load(path)), key=lambda r: r["key"])
    if len({r["key"] for r in records}) != len(records):
        raise ValueError("a run occurs twice")
    out.mkdir(parents=True, exist_ok=True)
    rows = [row(r) for r in records]
    (out / "runs.csv").write_text(table(rows), encoding="utf-8")
    kept = [{"key": r["key"], "case": r["case"], "method": r["method"], "schedule": r["schedule"]} for r in records if r["method"] in SOLVER and r["status"] == "completed"]
    packed(out / "schedules.jsonl.gz", "".join(json.dumps(k, separators=(",", ":")) + "\n" for k in kept))
    packed(out / "plans.csv.gz", table([{"key": r["key"], **p} for r in records for p in r.get("plans", [])]))
    notes = [n for path in raw for n in load(path.with_suffix(".environment.jsonl"))]
    (out / "environment.json").write_text(json.dumps(notes, indent=1) + "\n", encoding="utf-8")
    return {"runs": len(rows), "schedules": len(kept)}


def read_rows(path: Path) -> list[dict]:
    """The rows of a csv file with numbers as numbers and empty fields as None."""
    def value(field: str):
        if field == "":
            return None
        try:
            return int(field)
        except ValueError:
            try:
                return float(field)
            except ValueError:
                return field

    opened = gzip.open(path, "rt", encoding="utf-8") if path.suffix == ".gz" else path.open(encoding="utf-8")
    keep = ("key", "schedule", "settings", "commit", "label", "error", "status", "method", "fault", "chosen", "reason")
    with opened as file:
        return [{k: (v or None if k in ("schedule",) else v) if k in keep else value(v) for k, v in r.items()} for r in csv.DictReader(file)]


def read_schedules(path: Path) -> list[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as file:
        return [json.loads(line) for line in file]


def recheck(out: Path, every: int = 1) -> list[str]:
    """Problems of the published schedules: broken rules, or results that differ from the table."""
    rows, found = {r["key"]: r for r in read_rows(out / "runs.csv")}, []
    for entry in read_schedules(out / "schedules.jsonl.gz")[::every]:
        scenario, trace, published = make(Case(**entry["case"])), expand(entry["schedule"]), rows[entry["key"]]
        found += [f"{entry['key']}: {p}" for p in check(scenario, trace)]
        again, m = recompute(scenario, trace), measure(scenario, trace)
        if (again["weighted_tardiness"], again["makespan"], checksum(entry["schedule"])) != (published["weighted_tardiness"], published["makespan"], published["schedule"]) or text(float(m["mean_cycle_time"])) != text(float(published["mean_cycle_time"])):
            found.append(f"{entry['key']}: the table has other results")
    return found


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("raw", type=Path, nargs="*")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--table", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.table:
        args.table.write_text(table([row(r) for r in sorted((r for path in args.raw for r in load(path)), key=lambda r: r["key"])]), encoding="utf-8")
        return
    if args.out is None:
        parser.error("--out or --table is needed")
    if args.check:
        problems = recheck(args.out)
        print(*problems[:20], f"{len(problems)} problems", sep="\n")
        sys.exit(bool(problems))
    print(collect(args.raw, args.out))


if __name__ == "__main__":
    main()
