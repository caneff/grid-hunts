"""The timing harness: what it records, and how it reads the records (#19).

uv run pytest finders/engine_timing/test_time_uniqueness.py
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fillomino_sat as reference
import time_uniqueness as tu

LIMIT = 30.0


def fixture_file(directory, name, doc):
    path = Path(directory) / f"{name}.json"
    path.write_text(json.dumps(doc))
    return path


def fake(answers):
    """An engine that says what `answers` maps each fixture's name to."""

    def call(fixture, limit):
        status, grid = answers[fixture.name]
        return tu.Proof(status, grid, None)

    return call


def row(fixture, engine, status, seconds, grid=None, limit=600, digest="d"):
    return {
        "puzzle": "fillomino",
        "fixture": fixture,
        "digest": digest,
        "engine": engine,
        "source": None,
        "status": status,
        "seconds": seconds,
        "limit": limit,
        "grid": grid,
        "cuts": None,
        "load1": 1.0,
    }


def one_cell(directory, name, **extra):
    return tu.read_fixture(
        "fillomino",
        fixture_file(directory, name, {"grid": [[1]], "clues": [], **extra}),
    )


def test_fixture_reading():
    with tempfile.TemporaryDirectory() as d:
        f = fixture_file(
            d, "f", {"grid": [[1, 2], [2, 2]], "clues": [[0, 0]], "cap": 4}
        )
        fix = tu.read_fixture("fillomino", f)
        assert (fix.name, fix.size, fix.low, fix.cap) == ("f", 2, 1, 4)
        assert fix.givens == {(0, 0): 1}
        g = fixture_file(
            d, "g", {"grid": ["012", "012", "012"], "clues": [[1, 2]], "minDigit": 0}
        )
        fix = tu.read_fixture("isofill", g)
        assert (fix.size, fix.low, fix.givens) == (3, 0, {(1, 2): 2})
        h = fixture_file(d, "h", {"grid": [[1, 2], [2, 2]], "clues": []})
        assert tu.read_fixture("fillomino", h).cap == 2, "cap defaults to the side"


def test_run_records_each_status():
    with tempfile.TemporaryDirectory() as d:
        a, b = one_cell(d, "a"), one_cell(d, "b")
        engine = fake({"a": ("unique", ((1,),)), "b": ("timeout", None)})
        seen = []
        rows = tu.run("x", engine, [a, b], LIMIT, source=None, progress=seen.append)
        assert [(r["fixture"], r["status"]) for r in rows] == [
            ("a", "unique"),
            ("b", "timeout"),
        ]
        assert seen == rows and all(r["limit"] == LIMIT for r in rows)
        assert rows[0]["digest"] == tu.fixture_digest(a)


def test_resume_reuses_only_a_row_for_the_same_problem():
    with tempfile.TemporaryDirectory() as d:
        a = one_cell(d, "a")
        first = tu.run("x", fake({"a": ("unique", ((1,),))}), [a], LIMIT, source="s1")
        assert tu.run("x", fake({}), [a], LIMIT, source="s1", done=first) == first
        # The fixture file was regenerated under the same name.
        changed = one_cell(d, "a", cap=3)
        again = tu.run(
            "x",
            fake({"a": ("infeasible", None)}),
            [changed],
            LIMIT,
            source="s1",
            done=first,
        )
        assert again[0]["status"] == "infeasible"
        # A different limit, engine or model source is a different run.
        for kwargs in ({"limit": LIMIT * 2}, {"engine": "y"}, {"source": "s2"}):
            args = {"engine": "x", "limit": LIMIT, "source": "s1", **kwargs}
            redone = tu.run(
                args["engine"],
                fake({"a": ("not_unique", None)}),
                [a],
                args["limit"],
                source=args["source"],
                done=first,
            )
            assert redone[0]["status"] == "not_unique", kwargs


def test_report_factor_and_timeouts():
    rows = [
        row("a", "cpsat", "unique", 10.0, ((1,),)),
        row("a", "pysat-lazy", "unique", 0.5, ((1,),)),
        row("b", "cpsat", "timeout", 600.0),
        row("b", "pysat-lazy", "unique", 2.0, ((1,),)),
    ]
    text = tu.report(rows)
    assert "20.0x" in text, text
    assert "timeout" in text and "> 300x" in text, text
    # A timed-out run's seconds never enter a median or a total.
    assert "median 20.0x over 1 fixture" in text, text


def test_report_refuses_a_disagreement():
    for bad in (
        [
            row("a", "cpsat", "unique", 1.0, ((1,),)),
            row("a", "pysat-lazy", "not_unique", 1.0),
        ],
        [
            row("a", "cpsat", "unique", 1.0, ((1,),)),
            row("a", "pysat-lazy", "unique", 1.0, ((2,),)),
        ],
        # Only the status differs: a not-unique board has no grid to compare.
        [
            row("a", "cpsat", "not_unique", 1.0),
            row("a", "pysat-lazy", "unique", 1.0, ((1,),)),
        ],
        # Same fixture name, not the same problem.
        [
            row("a", "cpsat", "unique", 1.0, ((1,),), digest="x"),
            row("a", "pysat-lazy", "unique", 1.0, ((1,),), digest="y"),
        ],
    ):
        try:
            tu.report(bad)
        except tu.Disagreement as e:
            assert "a" in str(e)
        else:
            raise AssertionError("engines disagree and the report printed")


def test_report_accepts_different_first_grids_when_not_unique():
    rows = [
        row("a", "cpsat", "not_unique", 1.0, ((1,),)),
        row("a", "pysat-lazy", "not_unique", 1.0, ((2,),)),
    ]
    assert "a" in tu.report(rows)


def test_report_refuses_two_rows_for_one_fixture_and_engine():
    rows = [
        row("a", "cpsat", "unique", 1.0, ((1,),), limit=600),
        row("a", "cpsat", "timeout", 60.0, limit=60),
        row("a", "pysat-lazy", "unique", 1.0, ((1,),)),
    ]
    try:
        tu.report(rows)
    except tu.Disagreement as e:
        assert "twice" in str(e) and "a" in str(e), e
    else:
        raise AssertionError("two rows for one run, and the report printed")


def test_pysat_adapter_says_what_brute_force_says():
    valid = [[3, 3, 3], [1, 2, 2], [3, 3, 3]]
    cases = {
        "unique": (valid, [[r, c] for r in range(3) for c in range(3)]),
        "not_unique": (valid, [[0, 0]]),
        "infeasible": ([[1, 1, 1], [1, 1, 1], [1, 1, 1]], [[0, 0], [0, 1]]),
    }
    with tempfile.TemporaryDirectory() as d:
        for want, (grid, clues) in cases.items():
            fix = tu.read_fixture(
                "fillomino", fixture_file(d, want, {"grid": grid, "clues": clues})
            )
            count = len(reference.brute(3, 3, fix.givens))
            assert {0: "infeasible", 1: "unique"}.get(count, "not_unique") == want
            got = tu.ENGINES["pysat-lazy"]["fillomino"](fix, LIMIT)
            assert got.status == want, (want, got, count)


def test_cpsat_adapters_map_every_status():
    """The adapters' own mapping, against stand-ins for the other repo's
    modules, so the gate sees it without that checkout."""

    class Timeout(Exception):
        pass

    def answer(kind):
        def solutions(board, givens, most, limit):
            if kind == "timeout":
                raise TimeoutError
            return {"none": [], "one": [[[1]]], "two": [[[1]], [[2]]]}[kind]

        def solve_unique(m, x, limit, reproducible):
            if kind == "timeout":
                raise TimeoutError
            first = None if kind == "none" else {(0, 0): 1}
            return first, kind == "one"

        return solutions, solve_unique

    with tempfile.TemporaryDirectory() as d:
        fil, iso = (
            one_cell(d, "f"),
            tu.read_fixture(
                "isofill", fixture_file(d, "i", {"grid": ["1"], "clues": []})
            ),
        )
        for kind, want in (
            ("timeout", "timeout"),
            ("none", "infeasible"),
            ("one", "unique"),
            ("two", "not_unique"),
        ):
            solutions, solve_unique = answer(kind)
            generate = SimpleNamespace(
                Board=SimpleNamespace(of=lambda size, *, cap: None), solutions=solutions
            )
            verify = SimpleNamespace(
                Board=SimpleNamespace(of=lambda size, *, lo: None),
                model=lambda board, givens: (None, None),
            )
            cpsat = SimpleNamespace(solve_unique=solve_unique)
            calls = tu.cpsat_adapters(generate, verify, cpsat)
            assert calls["fillomino"](fil, LIMIT).status == want, kind
            assert calls["isofill"](iso, LIMIT).status == want, kind


def test_cpsat_adapter_agrees_when_the_source_checkout_is_there():
    source = tu.default_source()
    if not source.is_dir():
        pytest.skip(f"{source} is absent, the two engines are not compared here")
    cp = tu.load_cpsat(source)
    with tempfile.TemporaryDirectory() as d:
        for puzzle, doc in (
            (
                "fillomino",
                {"grid": [[3, 3, 3], [1, 2, 2], [3, 3, 3]], "clues": [[0, 0]]},
            ),
            (
                "isofill",
                {
                    "grid": ["001", "021", "221"],
                    "clues": [[0, 0], [2, 2]],
                    "minDigit": 0,
                },
            ),
        ):
            fix = tu.read_fixture(puzzle, fixture_file(d, puzzle, doc))
            a = cp[puzzle](fix, LIMIT)
            b = tu.ENGINES["pysat-lazy"][puzzle](fix, LIMIT)
            assert a.status == b.status, (puzzle, a, b)


def test_readme_tables_are_the_report_of_the_committed_rows():
    note = (
        Path(__file__).resolve().parents[2]
        / "docs/research/2026-10-13-uniqueness-engine-timing"
    )
    rows = tu._read_rows(sorted((note / "timings").glob("*.jsonl")))
    assert tu.report(rows).rstrip("\n") in (note / "README.md").read_text()


def test_report_command_exits_1_on_a_disagreement_and_0_otherwise(tmp_path, capsys):
    def write(name, *rows):
        path = tmp_path / name
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return str(path)

    good = write(
        "good.jsonl",
        row("a", "cpsat", "unique", 2.0, ((1,),)),
        row("a", "pysat-lazy", "unique", 1.0, ((1,),)),
    )
    bad = write(
        "bad.jsonl",
        row("a", "cpsat", "unique", 2.0, ((1,),)),
        row("a", "pysat-lazy", "not_unique", 1.0),
    )
    assert tu.main(["report", good]) == 0
    assert "2.0x" in capsys.readouterr().out
    assert tu.main(["report", bad]) == 1
    assert "DISAGREEMENT" in capsys.readouterr().err


def test_run_command_resumes_from_its_progress_file(tmp_path, capsys):
    fixture = fixture_file(tmp_path, "one", {"grid": [[1]], "clues": []})
    progress = tmp_path / "rows.jsonl"
    command = [
        "run", "--puzzle", "fillomino", "--engine", "pysat-lazy",
        "--limit", "30", "--progress", str(progress), str(fixture),
    ]  # fmt: skip
    assert tu.main(command) == 0
    first = progress.read_text()
    assert json.loads(first)["status"] == "unique"
    assert tu.main(command) == 0
    assert progress.read_text() == first


def test_source_commit_marks_an_uncommitted_model_file(tmp_path):
    def git(*args):
        subprocess.run(
            ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t",
             *args],
            check=True, capture_output=True,
        )  # fmt: skip

    git("init", "-q")
    for name in (*tu.MODEL_FILES, *tu.MODEL_DEPENDENCIES):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x = 1\n")
    git("add", ".")
    git("commit", "-qm", "models")
    clean = tu.source_commit(tmp_path)
    assert "+dirty" not in clean
    for name in (*tu.MODEL_FILES, *tu.MODEL_DEPENDENCIES):
        (tmp_path / name).write_text("x = 2\n")
        assert tu.source_commit(tmp_path) == f"{clean}+dirty", name
        git("checkout", "--", name)
