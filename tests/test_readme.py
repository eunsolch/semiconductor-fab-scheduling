"""The commands and the example of the README, run exactly as they are printed there. CI also does this with the newest versions."""
import contextlib
import io
import re
import shlex
from pathlib import Path

import pytest

from fab_scheduling.cli import main

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
EXAMPLES = re.findall(r"```python\n(.*?)```", README, flags=re.S)
COMMANDS = [line.split("#")[0].strip() for block in re.findall(r"```bash\n(.*?)```", README, flags=re.S) for line in block.splitlines() if line.startswith("fab-scheduling ")]


def test_the_python_example_prints_what_the_readme_says():
    assert len(EXAMPLES) == 1
    expected = [line.removeprefix("# ") for line in EXAMPLES[0].splitlines() if line.startswith("# ")]
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        exec(compile(EXAMPLES[0], "README.md", "exec"), {})
    assert expected and printed.getvalue().splitlines() == expected


def test_the_commands_work_in_the_order_of_the_readme(tmp_path, monkeypatch, capsys):
    assert [c.split()[1] for c in COMMANDS] == ["demo", "compare", "simulate", "check"]
    monkeypatch.chdir(tmp_path)
    for command in COMMANDS:
        assert main(shlex.split(command)[1:]) == 0, command
    assert "valid: " in capsys.readouterr().out


def test_help_explains_every_command(capsys):
    for command in ([], ["demo"], ["compare"], ["simulate"], ["check"]):
        with pytest.raises(SystemExit) as stop:
            main([*command, "--help"])
        assert stop.value.code == 0 and "usage" in capsys.readouterr().out
