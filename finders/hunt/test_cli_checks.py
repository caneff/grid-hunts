"""Pins `cli_checks`: `run_cli` (str arguments, idle load gate, text output),
`check_refusal` and `read_jsonl`.

    uv run pytest finders/hunt/test_cli_checks.py
"""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cli_checks
from subprocess_env import IDLE_LOAD


@pytest.fixture
def echo(tmp_path):
    script = tmp_path / "echo.py"
    script.write_text(
        "import os, sys\n"
        "print(repr(sys.argv[1:]))\n"
        "print(os.environ['HUNT_FAKE_LOAD1'])\n"
    )
    return script


def test_run_cli_passes_str_arguments_idle_load_and_returns_text(echo, monkeypatch):
    # A parent that is itself busy: the idle value must come from run_cli,
    # not from the environment the test happens to run in.
    monkeypatch.setenv("HUNT_FAKE_LOAD1", "99")
    r = cli_checks.run_cli(echo, 4, Path("x"), "s")
    lines = r.stdout.splitlines()
    assert lines[0] == "['4', 'x', 's']"
    assert lines[1] == IDLE_LOAD


def test_run_cli_env_overrides_reach_the_child(echo):
    r = cli_checks.run_cli(echo, env={"HUNT_FAKE_LOAD1": "25"})
    assert r.stdout.splitlines()[1] == "25"


@pytest.fixture
def exits(tmp_path):
    script = tmp_path / "exits.py"
    script.write_text(
        "import sys\nprint('hunt: refusing -- reason X', file=sys.stderr)\n"
        "sys.exit(int(sys.argv[1]))\n"
    )
    return script


def test_check_refusal_passes_on_exit_2_with_the_text_on_stderr(exits):
    cli_checks.check_refusal("refused", cli_checks.run_cli(exits, 2), "reason X")


@pytest.mark.parametrize(
    "code, text", [(1, "reason X"), (2, "reason Y"), (0, "reason X")]
)
def test_check_refusal_fails_otherwise_naming_the_check(exits, code, text):
    with pytest.raises(AssertionError, match=r"refused.*reason X"):
        cli_checks.check_refusal("refused", cli_checks.run_cli(exits, code), text)


def test_read_jsonl_skips_blank_lines_and_needs_missing_ok(tmp_path):
    data = tmp_path / "d.jsonl"
    data.write_text('{"a": 1}\n\n{"b": 2}\n')
    assert cli_checks.read_jsonl(data) == [{"a": 1}, {"b": 2}]
    assert cli_checks.read_jsonl(tmp_path / "nope.jsonl", missing_ok=True) == []
    with pytest.raises(FileNotFoundError):
        cli_checks.read_jsonl(tmp_path / "nope.jsonl")
