"""The report command on Chris's board and his 23 marks (the board switch on
#39). A mark that does not hold fails this test and goes to Chris; the mark
is never edited to pass."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORT = HERE / "report.py"


def run(*args):
    return subprocess.run(
        [sys.executable, str(REPORT), *args], capture_output=True, text=True
    )


# A marks file the report cannot read is refused with the reason, exit 2,
# nothing on stdout: never the 1 of "a mark did not hold".
def refused(text, why):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "marks.json"
        if text is not None:
            path.write_text(text)
        done = run("--marks", str(path))
    assert done.returncode == 2, (why, done.returncode, done.stdout, done.stderr)
    assert done.stdout == "", (why, done.stdout)
    assert why in done.stderr, (why, done.stderr)


sys.path.insert(0, str(HERE.parent / "halver"))

# isort: split
import contextlib
import importlib.util
import io
import types

import halver_report
from halver_rules import MarkCheck


def test_the_report_answers_each_question():
    done = run()
    assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
    lines = done.stdout.splitlines()
    assert lines[0] == "L1-L6: not_unique", lines[0]
    marks = lines[1:]
    assert marks == [
        "held      r6c1 = 6",
        "held      r6c2 = 7",
        "held      r7c3 = 7",
        "held      r8c2 = 6",
        "held      r8c3 = 8",
        "held      r1c1 in {1,9}",
        "held      r1c2 in {1,9}",
        "held      r4c3 in {1,9}",
        "held      r6c3 in {1,9}",
        "held      r7c2 in {1,9}",
        "held      r9c1 in {1,9}",
        "held      r2c1 in {7,8}",
        "held      r3c1 in {7,8}",
        "held      r9c4 in {2,3}",
        "held      r8c2 is a halver",
        "held      r9c4 is a halver",
        "held      a halver 9 in r5c5 or r5c6",
        "held      2 in r1c3 or r2c3 or r3c3",
        "held      2 in r7c1 or r8c1 or r9c2",
        "held      1 in r8c4 or r8c5 or r8c6",
        "held      9 in r8c4 or r8c5 or r8c6",
        "held      1 in r7c7 or r7c8 or r7c9 or r9c7 or r9c8 or r9c9",
        "held      9 in r7c7 or r7c8 or r7c9 or r9c7 or r9c8 or r9c9",
    ], "\n".join(marks)


def test_a_wrong_mark_is_reported():
    with tempfile.TemporaryDirectory() as tmp:
        wrong = Path(tmp) / "marks.json"
        wrong.write_text(json.dumps([{"kind": "digit", "cell": "r1c1", "digit": 2}]))
        done = run("--marks", str(wrong))
        assert done.returncode == 1, (done.returncode, done.stdout, done.stderr)
        out = done.stdout.splitlines()
        assert out[0] == "L1-L6: not_unique", out
        assert out[1] == "NOT HELD  r1c1 = 2", out
        assert out[2].startswith("  broken by: r1 "), out


def test_a_tiny_time_limit_reports_timeout():
    done = run("--time-limit", "1e-6")
    assert done.returncode == 1, (done.returncode, done.stdout, done.stderr)
    assert done.stdout.splitlines() == [
        "L1-L6: timeout",
        "no mark checked: the board's status is timeout",
    ], done.stdout


def test_bad_marks_files_are_refused():
    refused(None, "marks.json")
    refused("{not json", "marks.json")
    refused('{"kind": "digit"}', "not a list of marks")
    refused('[{"kind": "parity", "cell": "r1c1"}]', "unknown mark kind 'parity'")
    refused('[{"kind": "digit", "digit": 5}]', "mark 0 has no 'cell'")
    refused('[{"kind": "digit", "cell": "r0c1", "digit": 5}]', "r0c1")
    refused('[{"kind": "digit", "cell": 5, "digit": 5}]', "no cell 5")
    refused('[{"kind": "digit", "cell": null, "digit": 5}]', "no cell None")


def test_a_mark_that_times_out_is_not_held(monkeypatch):
    monkeypatch.setattr(
        halver_report,
        "uniqueness",
        lambda board, time_limit: types.SimpleNamespace(status="unique"),
    )
    monkeypatch.setattr(
        halver_report, "holds", lambda board, mark, time_limit: MarkCheck("timeout")
    )
    board = types.SimpleNamespace(lines=[None])
    marks = [{"kind": "digit", "cell": "r1c1", "digit": 5}]
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code = halver_report.report(board, marks, 5)
    assert printed.getvalue() == (
        "L1-L1: unique\nTIMEOUT   r1c1 = 5 (no verdict in 5s)\n"
    ), printed.getvalue()
    assert code == 1, code


def refuse_board(tmp_path, capsys, text):
    spec = importlib.util.spec_from_file_location("between_report", REPORT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.HERE = tmp_path
    if text is not None:
        (tmp_path / "board.json").write_text(text)
    assert module.main([]) == 2
    return capsys.readouterr().err


def test_a_refused_board_names_its_path_once(tmp_path, capsys):
    empty = json.dumps({"puzzle": {"cells": [None] * 81, "constraints": []}})
    for text in (empty, None):  # no between lines; no file at all
        err = refuse_board(tmp_path, capsys, text)
        assert err.count("board.json") == 1, err
    assert "no between lines" in refuse_board(tmp_path, capsys, empty)
