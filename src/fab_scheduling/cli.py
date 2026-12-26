"""Command line: ``fab-scheduling demo``, ``compare``, ``simulate`` and ``check``. ``fab-scheduling <command> --help`` explains each."""
from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import replace
from pathlib import Path

from .experiments import DYNAMIC, LOOK_AHEAD, METHODS, ORDER, PRIORITY, REFERENCE, Job, chosen, expand, work_on
from .metrics import measure
from .scenarios import FACTORIES, KINDS, Case, make
from .validator import check

MEANING = {LOOK_AHEAD: "best simulated schedule becomes the plan, again after each surprise, no solver", ORDER: "first plan of dynamic, order kept", PRIORITY: "first plan of dynamic as priorities", DYNAMIC: "like look-ahead, and the solver improves each plan", REFERENCE: "knows the future: not usable"}


def _case(args: argparse.Namespace) -> Case:
    return Case(args.factory, args.kind, args.lots, args.seed)


def table(records: list[dict]) -> str:
    lines = [f"{'method':<15}{'weighted':>10}{'on time':>9}{'mean cycle':>12}{'makespan':>10}{'plans':>7}{'seconds':>9}", f"{'':<15}{'tardiness':>10}{'':>9}{'hours':>12}{'hours':>10}"]
    for r in records:
        if r["status"] != "completed":
            lines.append(f"{r['method']:<15}{r['status']}: {r.get('error') or r.get('violations')}")
            continue
        m = r["metrics"]
        lines.append(f"{r['method']:<15}{m['weighted_tardiness']:>10,}{m['on_time']:>9.0%}{m['mean_cycle_time'] / 60:>12.1f}{m['makespan'] / 60:>10.1f}{r.get('stability', {}).get('plans', ''):>7}{r['seconds']:>9.1f}")
    return "\n".join(lines)


def compare(case: Case, methods: tuple[str, ...], work: float) -> list[dict]:
    scenario = make(case)
    urgent, broken = sum(lot.urgent for lot in scenario.lots), sum(b.start < scenario.observed for b in scenario.breakdowns)
    print(f"{case.name}: {len(scenario.lots)} lots ({urgent} urgent), {len(scenario.factory.machines)} machines, {broken} breakdowns until the last planned release\n")
    records = work_on(Job(case, methods, replace(chosen(case.factory, case.kind), work=work)))
    print(table(records))
    return records


def code(records: list[dict]) -> int:
    """0 if every method was completed and the solver worked. Otherwise 1, with the reason."""
    failed = any(r["status"] != "completed" for r in records)
    for r in records:
        plans = [p for p in r.get("plans", []) if p["status"]]
        if wrong := [p["fault"] or p["status"] for p in plans if p["fault"] or p["status"] in ("CRASHED", "TIMEOUT", "MODEL_INVALID") or p["status"].startswith("ERROR")]:
            print(f"{r['method']}: the solver failed in {len(wrong)} of {len(plans)} plans ({wrong[0]}). These plans come from the rules.", file=sys.stderr)
            failed = True
        if braked := sum(p["braked"] for p in plans):
            print(f"{r['method']}: the clock stopped the solver in {braked} of {len(plans)} plans, so this result cannot be repeated exactly.", file=sys.stderr)
    return int(failed)


def demo(args: argparse.Namespace) -> int:
    """All methods on the same small problem with breakdowns and an urgent lot."""
    records = compare(Case("synthetic", "combined", 15, args.seed), METHODS, 0.5)
    print("\n" + "\n".join(f"{name:<15}{text}" for name, text in MEANING.items()))
    print("\nWeighted tardiness: minutes behind the due date x weight, all lots together. Every schedule was checked by the validator.")
    print("One example, with a quarter of the usual work for the solver so that it is fast. The results are in docs/results.")
    return code(records)


def simulate(args: argparse.Namespace) -> int:
    case = _case(args)
    record = work_on(Job(case, (args.method,), replace(chosen(case.factory, case.kind), work=args.work)))[0]
    print(table([record]))
    if args.out and record["status"] == "completed":
        args.out.write_text(json.dumps({"case": record["case"], "method": args.method, "schedule": record["schedule"]}) + "\n", encoding="utf-8")
        print(f"schedule written to {args.out}")
    return code([record])


def check_file(args: argparse.Namespace) -> int:
    try:
        content = json.loads(args.file.read_text(encoding="utf-8"))
        scenario, trace = make(Case(**content["case"])), expand(content["schedule"])
        problems = check(scenario, trace)
        m = None if problems else measure(scenario, trace)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as error:
        print(f"{args.file} is not a schedule of this program: {type(error).__name__}: {error}", file=sys.stderr)
        return 2
    if problems:
        print(f"{len(problems)} violations", *problems[:20], sep="\n  ")
        return 1
    print(f"valid: {len(scenario.lots)} lots, weighted tardiness {m['weighted_tardiness']:,}, makespan {m['makespan'] / 60:.1f} hours")
    return 0


def _lots(text: str) -> int:
    if not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError("has to be a whole number, 1 or more")
    return int(text)


def _work(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = 0.0
    if not (math.isfinite(value) and value > 0):
        raise argparse.ArgumentTypeError("has to be a number above 0")
    return value


def _new_file(text: str) -> Path:
    path = Path(text)
    if path.is_dir() or not path.parent.is_dir():
        raise argparse.ArgumentTypeError(f"{text} is a folder, or its folder does not exist")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fab-scheduling", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    entry = commands.add_parser("demo", help=demo.__doc__)
    entry.add_argument("--seed", type=int, default=13)
    entry.set_defaults(run=demo)
    for name, text in (("compare", "several methods on one problem"), ("simulate", "one method, and its schedule as a file")):
        entry = commands.add_parser(name, help=text)
        entry.add_argument("--factory", choices=FACTORIES, default="mini-fab")
        entry.add_argument("--kind", choices=KINDS, default="combined")
        entry.add_argument("--lots", type=_lots, default=15)
        entry.add_argument("--seed", type=int, default=1)
        entry.add_argument("--work", type=_work, default=2.0, help="limit of the solver for each plan, in units of its deterministic work: one to three seconds each on an Apple M2")
        if name == "compare":
            entry.add_argument("--methods", nargs="+", choices=METHODS, default=METHODS, metavar="METHOD", help=", ".join(METHODS))
            entry.set_defaults(run=lambda args: code(compare(_case(args), tuple(args.methods), args.work)))
        else:
            entry.add_argument("--method", choices=METHODS, default=DYNAMIC)
            entry.add_argument("--out", type=_new_file)
            entry.set_defaults(run=simulate)
    entry = commands.add_parser("check", help="is a schedule file possible? Uses only the validator")
    entry.add_argument("file", type=Path)
    entry.set_defaults(run=check_file)
    args = parser.parse_args(argv)
    try:
        return int(args.run(args))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
