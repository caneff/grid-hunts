"""The rule check on Chris's board, asked through the board-question driver
(`halver_query.uniqueness` and `halver_query.holds`, spec #65, #98). Workers
pinned to 1."""

import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rules

# isort: split
import halver_rules
from conditions import Eq
from halver_query import holds, uniqueness
from halver_rules import HalverModel, mark_condition, parse_cell

HERE = Path(__file__).resolve().parent

mark = {"kind": "digit", "cell": "r6c1", "digit": 6}


def test_the_board_lines_are_named():
    LINES = rules.load_lines(HERE / "board.json")

    assert [rules.line_name(line) for line in LINES] == [
        "r4c3 | r4c4 r5c4 r5c5 r4c5 r4c6 r5c6 r6c6 r6c5 r6c4 | r6c3",
        "r8c3 | r7c3 r6c2 | r6c1",
        "r6c1 | r7c1 r8c1 r8c2 r9c2 r9c3 | r9c4",
        "r4c1 | r3c1 r2c1 r2c2 r3c2 | r4c2",
        "r7c9 | r8c9 r8c8 r8c7 | r7c7",
        "r9c4 | r9c5 r9c6 r8c6 r7c5 r7c4 | r8c3",
    ], LINES

    base = rules.RuleModel(LINES)
    result = uniqueness(base, time_limit=60)
    assert result.status == "not_unique", result.status
    for solution in (result.first, result.second):
        assert all(rules.line_holds(solution, line) for line in LINES)
        assert len(solution.halvers) == 9
    assert result.first != result.second

    rushed = uniqueness(base, time_limit=1e-6)
    assert rushed.status == "timeout", rushed.status
    assert holds(base, mark, time_limit=10).status == "held"
    rushed_mark = holds(base, mark, time_limit=1e-6)
    assert rushed_mark.status == "timeout", rushed_mark

    # The one answer has rows 3214 / 4123 / 2341 / 1432: the 1 of row 1 is at
    # r1c3, the middle listed cell, so every listed cell is read.
    small = rules.RuleModel(
        [
            rules.Line((2, 3), ((3, 2), (2, 1)), (1, 0)),
            rules.Line((1, 3), ((1, 2), (0, 2)), (1, 1)),
        ],
        n=4,
        box=(2, 2),
    )
    held = holds(
        small, {"kind": "digit_in", "cells": ["r1c4", "r1c3", "r1c2"], "digit": 1}
    )
    assert held.status == "held", held
    broken = holds(small, {"kind": "digit_in", "cells": ["r1c1", "r1c2"], "digit": 1})
    assert broken.status == "not_held", broken
    assert broken.counterexample.digits[0][2] == 1, broken

    # The added line's circles are equal in the 4x4 case's one answer, so no
    # solution is left: sample raises rather than read that as a timeout.
    rng = random.Random(39)
    drawn = small.sample(rng, time_limit=10)
    assert all(rules.line_holds(drawn, line) for line in small.lines), drawn
    assert base.sample(rng, time_limit=1e-6) is None
    small.add_line(rules.Line((2, 0), ((2, 1), (2, 2)), (2, 3)))
    with pytest.raises(ValueError) as caught:
        small.sample(rng, time_limit=10)
    assert "INFEASIBLE" in str(caught.value), caught.value


def test_halver_model_has_no_check_of_its_own():
    # One copy of the question logic: the driver's (spec #65 story 21).
    assert not hasattr(HalverModel, "check"), "HalverModel.check is back"


def test_halver_model_has_no_mark_holds():
    assert not hasattr(HalverModel, "mark_holds"), "HalverModel.mark_holds is back"


def test_parse_cell_reads_the_last_cell():
    assert parse_cell("r9c9", 9) == (8, 8)


def test_parse_cell_refuses_cells_off_the_board():
    for bad in ("r0c1", "r1c0", "r10c1", "r1c10"):
        with pytest.raises(ValueError) as caught:
            parse_cell(bad, 9)
        assert bad in str(caught.value), caught.value


def test_parse_cell_refuses_row_0_on_the_default_board():
    with pytest.raises(ValueError) as caught:
        parse_cell("r0c1")
    assert "r0c1" in str(caught.value), caught.value


def test_parse_cell_refuses_a_name_that_is_not_rNcM():
    for bad in ("r5", "5c5", "c5", "r5c", "rc", "r5c5c5", ""):
        with pytest.raises(ValueError) as caught:
            parse_cell(bad, 9)
        assert repr(bad) in str(caught.value), caught.value


def test_parse_cell_refuses_a_cell_that_is_no_string():
    # A cell that is no string (a marks file's `"cell": 5`) is a ValueError too,
    # so a report refuses it with exit 2, never 1.
    for bad in (5, None):
        with pytest.raises(ValueError) as caught:
            parse_cell(bad, 9)
        assert repr(bad) in str(caught.value), caught.value


def test_a_new_mark_kind_is_one_mark_kinds_entry():
    halver_rules.MARK_KINDS["not_digit"] = halver_rules.MarkKind(
        lambda m: f"{m['cell']} != {m['digit']}", lambda m: Eq(m["cell"], 0)
    )
    try:
        extra = {"kind": "not_digit", "cell": "r1c1", "digit": 3}
        assert halver_rules.mark_name(extra) == "r1c1 != 3"
        assert mark_condition(extra) == Eq("r1c1", 0)
    finally:
        del halver_rules.MARK_KINDS["not_digit"]


def test_an_unknown_mark_kind_is_refused_by_name():
    for read in (halver_rules.mark_name, mark_condition):
        with pytest.raises(ValueError) as caught:
            read({"kind": "not_digit", "cell": "r1c1", "digit": 3})
        assert "unknown mark kind 'not_digit'" in str(caught.value), caught.value
