import json
from dataclasses import asdict

import pytest

from benchmarks import pilot
from fab_scheduling.rules import RULES, RuleSettings
from fab_scheduling.scenarios import FACTORIES, KINDS


def test_a_score_is_the_mean_over_the_sizes_relative_to_the_best():
    assert pilot.score({1: [2, 4], 2: [30, 10]}) == [2, 1.5]
    assert pilot.score({1: [0, 3], 2: [5, 5]}) == [0.5, 2]  # a best mean of 0 counts as 1


def test_the_best_settings_and_the_best_rule_are_chosen():
    """Two seeds and two sizes. Every rule is best with another candidate, and EDD is the best rule."""
    best = dict(zip(RULES, (3, 0, 7, 39, 100)))
    found = {}
    for size, seed in ((50, 1), (50, 2), (100, 1), (100, 2)):
        found["mini-fab", "busy", size, seed] = {r: [size * (1 if i == best[r] else 5) + (0 if r == "EDD" else 20) + seed for i in range(len(pilot.candidates("mini-fab", r)))] for r in RULES}
    chosen = pilot.choose(found)["mini-fab"]["busy"]
    assert chosen["best_rule"] == "EDD" and chosen["tardiness"]["EDD"] == {50: 51.5, 100: 101.5} and chosen["tardiness"]["FIFO"] == {50: 71.5, 100: 121.5}
    assert chosen["rules"] == {r: asdict(pilot.candidates("mini-fab", r)[best[r]]) for r in RULES}


def test_every_rule_can_choose_not_to_wait():
    for factory in FACTORIES:
        for rule in RULES:
            found = pilot.candidates(factory, rule)
            assert len(found) == len(set(found)) == (160 if rule == "ATC" else 40) and any((s.setup_patience, s.batch_patience, s.by_weight) == (0, 0, False) for s in found)


def test_the_settings_of_the_package_are_the_choice_of_the_pilot():
    file = pilot.RESULTS / "pilot_rules.json"
    if not file.exists():
        pytest.skip("the pilot has not run yet")
    chosen, settings = json.loads(file.read_text())["chosen"], json.loads(pilot.SETTINGS.read_text())
    for factory in FACTORIES:
        for kind in KINDS:
            assert settings["rules"][factory][kind] == chosen[factory][kind]["rules"] and settings["best_rule"][factory][kind] == chosen[factory][kind]["best_rule"]
            assert all(RuleSettings(**s) for s in settings["rules"][factory][kind].values())


def test_the_choice_is_written_into_the_settings(tmp_path):
    file = tmp_path / "settings.json"
    file.write_text(json.dumps({"rules": {}, "planning": {"x": 1}}))
    pilot.write_settings({"mini-fab": {"busy": {"rules": {"FIFO": {"setup_patience": 5}}, "best_rule": "FIFO", "tardiness": {}}}}, file)
    assert json.loads(file.read_text()) == {"rules": {"mini-fab": {"busy": {"FIFO": {"setup_patience": 5}}}}, "planning": {"x": 1}, "best_rule": {"mini-fab": {"busy": "FIFO"}}}
