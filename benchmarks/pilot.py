"""Choices that are made before the final experiments, on seeds that are used for nothing else.

    python -m benchmarks.pilot       # settings of the dispatching rules, about half an hour

Writes ``pilot_rules.json`` and the part "rules" of the settings in the package. Every rule gets the settings that are best for it, separately for each factory and each kind of scenario. The measure is the mean
weighted tardiness of a size, divided by the best mean of that size, averaged over the sizes.
"""
from __future__ import annotations

import argparse
import itertools
import json
import multiprocessing
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

from fab_scheduling.machine import commit
from fab_scheduling.rules import RULES, RulePolicy, RuleSettings
from fab_scheduling.scenarios import FACTORIES, KINDS, Case, make
from fab_scheduling.simulator import simulate
from fab_scheduling.validator import recompute

ROOT = Path(__file__).resolve().parents[1]
RESULTS, SETTINGS = ROOT / "docs/results", ROOT / "src/fab_scheduling/settings.json"
SEEDS, SIZES = range(1000, 1010), (50, 100)
ALWAYS = 10**6
SETUP = {"mini-fab": (0, 240, 720, ALWAYS), "synthetic": (0, 120, 360, ALWAYS)}
BATCH = (0, 120, 240, 480, ALWAYS)


def candidates(factory: str, rule: str) -> list[RuleSettings]:
    more = itertools.product((1.0, 3.0), (1.0, 2.0)) if rule == "ATC" else [(2.0, 1.5)]
    return [RuleSettings(s, b, w, k, f) for (k, f), w, s, b in itertools.product(more, (False, True), SETUP[factory], BATCH)]


def _try(job: tuple[str, str, int, int]) -> dict:
    factory, kind, size, seed = job
    scenario = make(Case(factory, kind, size, seed))
    return {rule: [recompute(scenario, simulate(scenario, RulePolicy(rule, s)))["weighted_tardiness"] for s in candidates(factory, rule)] for rule in RULES}


def score(means: dict[int, list[float]]) -> list[float]:
    """For each candidate: its mean of every size, divided by the best one of this size, averaged. A best mean of 0 counts as 1."""
    best = {size: max(1.0, min(values)) for size, values in means.items()}
    return [sum(means[size][i] / best[size] for size in means) / len(means) for i in range(len(next(iter(means.values()))))]


def choose(found: dict[tuple[str, str, int, int], dict]) -> dict:
    """{factory: {kind: {"rules": {rule: settings}, "best_rule": name, "tardiness": {rule: {size: mean}}}}}"""
    chosen: dict = defaultdict(dict)
    for factory, kind in dict.fromkeys(job[:2] for job in found):
        sizes = sorted({j[2] for j in found if j[:2] == (factory, kind)})
        table, rules = {}, {}
        for rule in RULES:
            means = {}
            for size in sizes:
                runs = [found[j][rule] for j in found if j[:3] == (factory, kind, size)]
                means[size] = [sum(values) / len(runs) for values in zip(*runs)]
            scores = score(means)
            i = min(range(len(scores)), key=lambda i: (scores[i], i))
            rules[rule] = asdict(candidates(factory, rule)[i])
            table[rule] = {size: round(means[size][i], 1) for size in sizes}
        total = score({size: [table[rule][size] for rule in RULES] for size in sizes})
        chosen[factory][kind] = {"rules": rules, "best_rule": list(RULES)[total.index(min(total))], "tardiness": table}
    return dict(chosen)


def tune_rules(out: Path, processes: int = 4) -> None:
    jobs = [(f, k, n, s) for n in reversed(SIZES) for f in FACTORIES for k in KINDS for s in SEEDS]
    with multiprocessing.get_context("spawn").Pool(processes) as pool:
        found = {}
        for i, result in enumerate(pool.imap(_try, jobs), 1):
            found[jobs[i - 1]] = result
            if i % 16 == 0:
                print(f"{i} of {len(jobs)}", flush=True)
    chosen = choose(found)
    facts = {"commit": commit(), "seeds": list(SEEDS), "sizes": SIZES, "candidates": {f: {r: len(candidates(f, r)) for r in RULES} for f in FACTORIES}, "chosen": chosen}
    (out / "pilot_rules.json").write_text(json.dumps(facts, indent=1) + "\n", encoding="utf-8")
    write_settings(chosen)


def write_settings(chosen: dict, path: Path = SETTINGS) -> None:
    """Puts the chosen rules, and the best one of each scenario, into the settings of the package. The part "planning" stays."""
    settings = json.loads(path.read_text(encoding="utf-8"))
    settings["rules"] = {f: {k: c["rules"] for k, c in kinds.items()} for f, kinds in chosen.items()}
    settings["best_rule"] = {f: {k: c["best_rule"] for k, c in kinds.items()} for f, kinds in chosen.items()}
    path.write_text(json.dumps(settings, indent=1) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=RESULTS)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    tune_rules(args.out)


if __name__ == "__main__":
    main()
