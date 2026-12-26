import json

import pytest

from fab_scheduling import cli
from fab_scheduling.cli import main
from fab_scheduling.experiments import METHODS, chosen
from fab_scheduling.rules import RULES
from fab_scheduling.scenarios import FACTORIES, KINDS


def test_the_demo_compares_all_methods(capsys):
    assert main(["demo"]) == 0
    text = capsys.readouterr().out
    assert all(f"\n{name} " in text for name in METHODS) and "1 urgent" in text and "4 breakdowns" in text


def test_a_schedule_can_be_written_and_checked(tmp_path, capsys):
    file = tmp_path / "schedule.json"
    assert main(["simulate", "--factory", "synthetic", "--kind", "breakdowns", "--lots", "6", "--method", "EDD", "--out", str(file)]) == 0
    assert main(["check", str(file)]) == 0 and "valid: 6 lots" in capsys.readouterr().out
    content = json.loads(file.read_text())
    content["schedule"][3][1] -= 5  # starts five minutes earlier
    file.write_text(json.dumps(content))
    assert main(["check", str(file)]) == 1 and "violations" in capsys.readouterr().out
    content["schedule"][3][1] = 5
    content["schedule"][3][0] = ["E1"]  # a list instead of a name
    whole = json.loads(json.dumps(content))
    whole["schedule"][3][0] = "E1"
    cases = [json.dumps({**whole, "case": {**whole["case"], name: value}}) for name, value in (("load", -1), ("load", 0), ("trouble", 0), ("trouble", -1), ("tightness", 0))]
    for damaged in ("{}", json.dumps(content), *cases):
        file.write_text(damaged)
        assert main(["check", str(file)]) == 2 and "not a schedule" in capsys.readouterr().err


def test_wrong_use_is_explained_before_anything_is_calculated(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "work_on", None)
    missing = str(tmp_path / "no" / "s.json")
    for command, reason in ((["compare", "--lots", "0"], "1 or more"), (["compare", "--methods", "LIFO"], "LIFO"), (["check"], "file"), ([], "command"), (["compare", "--work", "0"], "above 0"), (["simulate", "--work", "nan"], "above 0"),
                            (["simulate", "--out", missing], "folder"), (["simulate", "--out", str(tmp_path)], "folder")):
        with pytest.raises(SystemExit) as stop:
            main(command)
        text = capsys.readouterr().err
        assert stop.value.code == 2 and "usage" in text and reason in text.splitlines()[-1], command


def test_a_solver_that_fails_is_not_hidden(capsys, monkeypatch):
    """Its plans come from the rules then. That is right in a factory, but the table must not pass for a result of the solver."""
    real = cli.work_on

    def broken(change):
        def work_on(job):
            records = real(job)
            for record in records:
                for plan in record.get("plans", [])[:2]:
                    plan.update(change)
            return records
        return work_on

    command = ["simulate", "--factory", "synthetic", "--kind", "normal", "--lots", "3", "--work", "0.1"]
    assert main(command) == 0 and not capsys.readouterr().err
    for change in ({"status": "ERROR ImportError"}, {"status": "CRASHED"}, {"fault": "INFEASIBLE, although ATC has a schedule"}):
        monkeypatch.setattr(cli, "work_on", broken(change))
        assert main(command) == 1
        text = capsys.readouterr().err
        assert "dynamic: the solver failed in 2 of" in text and next(iter(change.values())) in text
    monkeypatch.setattr(cli, "work_on", broken({"braked": True}))
    assert main(command) == 0 and "cannot be repeated exactly" in capsys.readouterr().err


def test_the_package_contains_settings_for_everything():
    for factory in FACTORIES:
        for kind in KINDS:
            assert set(chosen(factory, kind).rules) == set(RULES) and chosen(factory, kind).workers == 1
