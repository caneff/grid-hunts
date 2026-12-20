"""The rule check on Chris's board, asked through the board-question driver
(`halver_query.uniqueness` and `halver_query.holds`, spec #65, #98): its lines
alone leave more than one solution, a check's timeout is reported as a
timeout, never as unique, and a mark check's timeout never as held. The
halver model keeps no question logic of its own: the asserts below pin
that it has no `check` or `mark_holds` method. A `digit_in` mark holds exactly when
every solution puts the digit in one of its cells, read on the 4x4 case of
test_brute.py, whose answer is known. A sample is a solution, None on a
timeout, and an error on lines with no solution. Workers pinned to 1.

    uv run pytest finders/halver_between/test_rules.py
"""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rules

# isort: split
import halver_rules
from conditions import Eq
from halver_query import holds, uniqueness
from halver_rules import HalverModel, mark_condition, parse_cell

HERE = Path(__file__).resolve().parent

mark = {"kind": "digit", "cell": "r6c1", "digit": 6}


def test_line_name():
    LINES = rules.load_lines(HERE / "board.json")

    # Chris's board switch on #39.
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

    # digit_in on the 4x4 case whose one answer has rows 3214 / 4123 / 2341 /
    # 1432: the 1 of row 1 is at r1c3, so "1 in r1c4 or r1c3 or r1c2" holds (the
    # 1 in the middle cell, so every listed cell is read) and "1 in r1c1 or r1c2"
    # does not.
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

    # A sample is a solution, or None when its solve has no time; lines with no
    # solution at all raise rather than read as a timeout. The added line's
    # circles are equal in the 4x4 case's one answer, so no solution is left.
    rng = random.Random(39)
    drawn = small.sample(rng, time_limit=10)
    assert all(rules.line_holds(drawn, line) for line in small.lines), drawn
    assert base.sample(rng, time_limit=1e-6) is None
    small.add_line(rules.Line((2, 0), ((2, 1), (2, 2)), (2, 3)))
    try:
        small.sample(rng, time_limit=10)
    except ValueError as error:
        assert "INFEASIBLE" in str(error), error
    else:
        raise AssertionError("a sample of lines with no solution returned")


def test_one_copy_of_the_question_logic_the_driver_s_spec_65():

    # One copy of the question logic: the driver's (spec #65 story 21).
    assert not hasattr(HalverModel, "check"), "HalverModel.check is back"


def test_rules_2():
    assert not hasattr(HalverModel, "mark_holds"), "HalverModel.mark_holds is back"


def test_parse_cell_refuses_row_or_column_0_and_anything_past():

    # parse_cell refuses row or column 0 and anything past the board, by name.
    assert parse_cell("r9c9", 9) == (8, 8)


def test_parse_cell():
    for bad in ("r0c1", "r1c0", "r10c1", "r1c10"):
        try:
            parse_cell(bad, 9)
        except ValueError as error:
            assert bad in str(error), error
        else:
            raise AssertionError(f"parse_cell({bad!r}, 9) was accepted")


def test_parse_cell_2():
    try:
        parse_cell("r0c1")
    except ValueError as error:
        assert "r0c1" in str(error), error
    else:
        raise AssertionError("parse_cell('r0c1') was accepted")


def test_a_cell_that_is_no_string_a_marks_file_s_cell_5_is_a():
    # A cell that is no string (a marks file's `"cell": 5`) is a ValueError too,
    # so a report refuses it with exit 2, never 1.
    for bad in (5, None):
        try:
            parse_cell(bad, 9)
        except ValueError as error:
            assert repr(bad) in str(error), error
        else:
            raise AssertionError(f"parse_cell({bad!r}, 9) was accepted")


def test_a_new_mark_kind_is_one_mark_kinds_entry_the_name_and():

    # A new mark kind is one MARK_KINDS entry: the name and the board-question
    # condition both read it, and an unknown kind is refused once, by name.
    halver_rules.MARK_KINDS["not_digit"] = halver_rules.MarkKind(
        lambda m: f"{m['cell']} != {m['digit']}", lambda m: Eq(m["cell"], 0)
    )
    try:
        extra = {"kind": "not_digit", "cell": "r1c1", "digit": 3}
        assert halver_rules.mark_name(extra) == "r1c1 != 3"
        assert mark_condition(extra) == Eq("r1c1", 0)
    finally:
        del halver_rules.MARK_KINDS["not_digit"]


def test_read():
    for read in (halver_rules.mark_name, mark_condition):
        try:
            read({"kind": "not_digit", "cell": "r1c1", "digit": 3})
        except ValueError as error:
            assert "unknown mark kind 'not_digit'" in str(error), error
        else:
            raise AssertionError(f"{read.__name__} accepted an unknown kind")
