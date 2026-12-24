"""The check command on the 9x9 fixtures: the status of a lockout board's
lines, then each mark, and exit 0 only when every mark held. Every input it
cannot read exits 2 with nothing on stdout, never the 1 of a verdict."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK = HERE / "check.py"
FIXTURES = HERE / "fixtures"
UNIQUE = FIXTURES / "unique.json"


def run(*args):
    return subprocess.run(
        [sys.executable, str(CHECK), *map(str, args)], capture_output=True, text=True
    )


between = HERE.parent / "halver_between" / "board.json"


def refused(doc, why, marks=None):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "board.json"
        path.write_text(json.dumps(doc))
        extra = []
        if marks is not None:
            extra = ["--marks", Path(tmp) / "marks.json"]
            extra[1].write_text(json.dumps(marks))
        done = run(path, *extra)
    assert done.returncode == 2, (why, done.returncode, done.stdout, done.stderr)
    assert done.stdout == "", (why, done.stdout)
    assert why in done.stderr, (why, done.stderr)


def test_the_unique_fixture_is_answered():
    done = run(UNIQUE, "--marks", FIXTURES / "unique_marks.json")
    assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
    assert done.stdout.splitlines() == [
        "L1-L53: unique",
        "held      r1c3 = 8",
        "held      r2c1 in {7,9}",
        "held      r1c1 is a halver",
        "held      a halver 4 in r2c5 or r2c6",
        "held      8 in r9c1 or r9c2",
    ], done.stdout


def test_a_wrong_mark_is_reported():
    with tempfile.TemporaryDirectory() as tmp:
        wrong = Path(tmp) / "marks.json"
        wrong.write_text(json.dumps([{"kind": "digit", "cell": "r1c1", "digit": 2}]))
        done = run(UNIQUE, "--marks", wrong)
        assert done.returncode == 1, (done.returncode, done.stdout, done.stderr)
        assert done.stdout.splitlines() == [
            "L1-L53: unique",
            "NOT HELD  r1c1 = 2",
            "  broken by: r1 518369247 r2 729514638 r3 634278951 r4 941826573"
            " r5 873945126 r6 265137894 r7 456782319 r8 397651482 r9 182493765;"
            " halvers r1c1 r2c6 r3c9 r4c4 r5c8 r6c2 r7c7 r8c3 r9c5",
        ], done.stdout

        done = run(FIXTURES / "not_unique.json")
        assert done.returncode == 0, (done.returncode, done.stdout, done.stderr)
        assert done.stdout.splitlines() == ["L1-L3: not_unique"], done.stdout

        other = Path(tmp) / "other.json"
        other.write_text(json.dumps([{"kind": "digit", "cell": "r1c1", "digit": 5}]))
        done = run(FIXTURES / "not_unique.json", "--marks", other)
        assert done.returncode == 1, (done.returncode, done.stdout, done.stderr)
        out = done.stdout.splitlines()
        assert out[:2] == ["L1-L3: not_unique", "NOT HELD  r1c1 = 5"], out
        assert out[2].startswith("  broken by: r1 ") and len(out) == 3, out


def test_an_infeasible_board_exits_1():
    done = run(FIXTURES / "infeasible.json", "--marks", FIXTURES / "unique_marks.json")
    assert done.returncode == 1, (done.returncode, done.stdout, done.stderr)
    assert done.stdout.splitlines() == [
        "L1-L54: infeasible",
        "no mark checked: the board's status is infeasible",
    ], done.stdout


def test_a_tiny_time_limit_times_out():
    done = run(
        UNIQUE, "--marks", FIXTURES / "unique_marks.json", "--time-limit", "1e-6"
    )
    assert done.returncode == 1, (done.returncode, done.stdout, done.stderr)
    assert done.stdout.splitlines() == [
        "L1-L53: timeout",
        "no mark checked: the board's status is timeout",
    ], done.stdout


def test_a_board_with_no_lockout_lines_is_refused():
    done = run(between)
    assert done.returncode == 2, (done.returncode, done.stdout, done.stderr)
    assert done.stdout == "", done.stdout
    assert f"{between}: no lockout lines (constraint type 407)" in done.stderr, (
        done.stderr
    )


def test_changed_lockout_boards():
    board = json.loads(UNIQUE.read_text())
    constraints = board["puzzle"]["constraints"]
    (lockout,) = [c for c in constraints if c.get("type") == 407]

    def changed(**edit):
        doc = json.loads(json.dumps(board))
        for key, value in edit.items():
            if key == "cells":
                doc["puzzle"]["cells"] = value
            elif key == "lines":
                doc["puzzle"]["constraints"][constraints.index(lockout)]["lines"] = (
                    value
                )
            elif key == "extra":
                doc["puzzle"]["constraints"].append(value)
            elif key == "given":
                doc["puzzle"]["cells"][value] = {"value": 5, "given": True}
        return doc

    missing = run(FIXTURES / "no_such_board.json")
    assert missing.returncode == 2 and missing.stdout == "", missing
    assert "no_such_board.json" in missing.stderr, missing.stderr
    refused(changed(cells=[{}] * 16), "16 cells, and only 9x9 is checked")
    refused(changed(lines=[[0, 1]]), "has no body cell")
    refused(changed(lines=[[66, 57, 80 + 67]]), "has cell 147 off the board")
    refused(changed(extra={"type": 403, "lines": [[0, 1, 2]]}), "constraint type 403")
    refused(changed(given=4), "given digit in r1c5")
    refused(board, "unknown mark kind", marks=[{"kind": "parity", "cell": "r1c1"}])
    refused(board, "r0c1", marks=[{"kind": "digit", "cell": "r0c1", "digit": 5}])
    refused(board, "r10c1", marks=[{"kind": "digit", "cell": "r10c1", "digit": 5}])
    refused(
        board,
        "r1c10",
        marks=[{"kind": "digit_in", "cells": ["r1c1", "r1c10"], "digit": 5}],
    )
