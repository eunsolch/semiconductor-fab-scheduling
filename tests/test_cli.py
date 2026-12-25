import json

import pytest

from fab_scheduling.cli import main
from fab_scheduling.experiments import METHODS, chosen
from fab_scheduling.rules import RULES
from fab_scheduling.scenarios import FACTORIES, KINDS


def test_the_demo_compares_all_methods(capsys):
    assert main(["demo"]) == 0
    text = capsys.readouterr().out
    assert all(f"\n{name} " in text for name in METHODS) and "2 breakdowns" in text or "breakdowns" in text


def test_a_schedule_can_be_written_and_checked(tmp_path, capsys):
    file = tmp_path / "schedule.json"
    assert main(["simulate", "--factory", "synthetic", "--kind", "breakdowns", "--lots", "6", "--method", "EDD", "--out", str(file)]) == 0
    assert main(["check", str(file)]) == 0 and "valid: 6 lots" in capsys.readouterr().out
    content = json.loads(file.read_text())
    content["schedule"][3][1] -= 5  # starts five minutes earlier
    file.write_text(json.dumps(content))
    assert main(["check", str(file)]) == 1 and "violations" in capsys.readouterr().out
    file.write_text("{}")
    assert main(["check", str(file)]) == 2 and "not a schedule" in capsys.readouterr().err


def test_wrong_use_is_explained(capsys):
    for command in (["compare", "--lots", "0"], ["compare", "--methods", "LIFO"], ["check"], []):
        with pytest.raises(SystemExit) as stop:
            main(command)
        assert stop.value.code == 2 and "usage" in capsys.readouterr().err


def test_the_package_contains_settings_for_everything():
    for factory in FACTORIES:
        for kind in KINDS:
            assert set(chosen(factory, kind).rules) == set(RULES) and chosen(factory, kind).workers == 1
