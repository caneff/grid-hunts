"""The fillomino fixture maker: each fixture is a minimal unique clue set (#19).

uv run pytest finders/engine_timing/test_make_fillomino_fixtures.py
"""

import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fillomino_sat
import make_fillomino_fixtures as mk
import test_fillomino_sat as ref

LIMIT = 30.0


def never_dull(grid):
    return False


def test_fixture_is_a_valid_minimal_unique_clue_set():
    for seed in (3, 4, 5):
        doc = mk.make(4, seed, never_dull, LIMIT)
        grid = doc["grid"]
        assert ref.is_fillomino(grid), grid
        givens = {(r, c): grid[r][c] for r, c in doc["clues"]}
        status = fillomino_sat.uniqueness(4, 4, givens, time_limit=LIMIT).status
        assert status == "unique", (seed, status)
        for cell in list(givens):
            fewer = {p: d for p, d in givens.items() if p != cell}
            status = fillomino_sat.uniqueness(4, 4, fewer, time_limit=LIMIT).status
            assert status == "not_unique", (seed, cell, status)


def test_drop_one_is_not_unique_and_differs_by_one_clue():
    doc = mk.make(4, 3, never_dull, LIMIT)
    fewer = mk.drop_one(doc, 3)
    assert len(fewer["clues"]) == len(doc["clues"]) - 1
    assert set(map(tuple, fewer["clues"])) < set(map(tuple, doc["clues"]))
    grid = fewer["grid"]
    givens = {(r, c): grid[r][c] for r, c in fewer["clues"]}
    assert (
        fillomino_sat.uniqueness(4, 4, givens, time_limit=LIMIT).status == "not_unique"
    )


def test_same_seed_same_fixture():
    assert mk.make(4, 7, never_dull, LIMIT) == mk.make(4, 7, never_dull, LIMIT)


def test_writes_two_files_per_seed():
    with tempfile.TemporaryDirectory() as d:
        mk.write(Path(d), 4, [3, 4], never_dull, LIMIT)
        assert sorted(p.name for p in Path(d).iterdir()) == [
            "fillomino-seed03-drop1.json",
            "fillomino-seed03.json",
            "fillomino-seed04-drop1.json",
            "fillomino-seed04.json",
        ]


def test_a_strip_that_times_out_is_refused():
    real = fillomino_sat.uniqueness
    fillomino_sat.uniqueness = lambda *a, **k: fillomino_sat.lazy_search.Proof(
        "timeout", None, 0
    )
    try:
        mk.make(4, 3, never_dull, LIMIT)
    except TimeoutError:
        pass
    else:
        raise AssertionError("a strip with no verdict kept going")
    finally:
        fillomino_sat.uniqueness = real


def test_a_grid_search_that_times_out_is_refused(monkeypatch):
    def out_of_time(*args, **kwargs):
        raise TimeoutError("the limit ended the search")

    monkeypatch.setattr(fillomino_sat, "grids", out_of_time)
    with pytest.raises(TimeoutError):
        mk.make(4, 3, never_dull, LIMIT)
