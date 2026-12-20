"""Pins `minimizer.strip`: it removes givens while the puzzle stays unique and keeps the ones it must."""

import sys
from pathlib import Path

from ortools.sat.python import cp_model

sys.path.insert(0, str(Path(__file__).resolve().parent))
from minimizer import strip
from sudoku_kit.uniqueness import check_uniqueness

SOLUTION = {(0, 0): 1, (0, 1): 2, (1, 0): 2, (1, 1): 1}
CELLS = list(SOLUTION)


def build_model(givens):
    m = cp_model.CpModel()
    x = {c: m.NewIntVar(1, 2, f"x{c}") for c in CELLS}
    m.Add(x[(0, 0)] != x[(0, 1)])
    m.Add(x[(1, 0)] != x[(1, 1)])
    m.Add(x[(0, 0)] != x[(1, 0)])
    m.Add(x[(0, 1)] != x[(1, 1)])
    for c, v in givens.items():
        m.Add(x[c] == v)
    return m, x


def is_unique(givens):
    m, x = build_model(givens)
    return check_uniqueness(m, [x[c] for c in CELLS]).unique


def test_the_fully_given_puzzle_is_unique_sanity():

    assert is_unique(SOLUTION), "the fully given puzzle is unique (sanity)"


def test_at_least_one_given_was_removed():

    stripped = strip(SOLUTION, keep=set(), test=is_unique)
    assert len(stripped) < len(SOLUTION), "at least one given was removed"
    assert is_unique(stripped), "the stripped puzzle is still unique"
    assert set(stripped.items()) <= set(SOLUTION.items()), (
        "every remaining given is a real given, not an invented value"
    )
    assert len(stripped) == 1, (
        "stripping this 2x2 Latin square reaches its true minimum: one clue"
    )


def test_a_kept_item_survives_stripping():

    kept = strip(SOLUTION, keep={(0, 0)}, test=is_unique)
    assert (0, 0) in kept, "a kept item survives stripping"
