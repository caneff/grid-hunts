"""The hybrid rules (U-Bahn with Choco-Banana over grid cells and number
cells, #782) read off hand-made grids, with no solver.

    uv run pytest finders/ubahn/test_ubahn_hybrid.py
"""

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import hybrid
import network


def ring(top, left, bottom, right):
    edges = set()
    for c in range(left, right):
        edges |= {((top, c), (top, c + 1)), ((bottom, c), (bottom, c + 1))}
    for r in range(top, bottom):
        edges |= {((r, left), (r + 1, left)), ((r, right), (r + 1, right))}
    return frozenset(edges)


def cells(*names):
    return [hybrid.parse_cell(name) for name in names]


from_drawing = network.from_drawing


def value_rows(net, rows, cols, blank_strip=False):
    board = hybrid.values(net, rows, cols, blank_strip)
    depth = hybrid.strips(blank_strip)
    return [
        "".join(str(board.get((r, c), " ")) for c in range(-depth, cols))
        for r in range(-depth, rows)
    ]


def test_3x3_loop_grid_cells_are_worth_turn_1_straight_2_blank_0():

    LOOP3 = ring(0, 0, 2, 2)
    values = hybrid.values(LOOP3, 3, 3)
    assert [[values[r, c] for c in range(3)] for r in range(3)] == [
        [1, 2, 1],
        [2, 0, 2],
        [1, 2, 1],
    ], "3x3 loop: grid cells are worth turn 1, straight 2, blank 0"
    # Strips from the inside out: turn at -1, straight at -2, branch at -3, cross
    # at -4. (r, -k) is row r's number cell, (-k, c) column c's.
    assert [values[0, -k] for k in (1, 2, 3, 4)] == [2, 1, 0, 0], (
        "3x3 loop: row 1's number cells read turn 2, straight 1, branch 0, cross 0"
    )
    assert [values[-k, 1] for k in (1, 2, 3, 4)] == [0, 2, 0, 0], (
        "3x3 loop: column 2's number cells read turn 0, straight 2, branch 0, cross 0"
    )
    assert len(values) == 9 + 2 * 4 * 3, (
        "3x3 loop: the board is 9 grid cells and 4 strips of 3 on two sides"
    )
    assert (0, -5) not in values and (-5, 0) not in values, (
        "no blank strip unless asked for"
    )

    with_blank = hybrid.values(LOOP3, 3, 3, blank_strip=True)
    assert len(with_blank) == 9 + 2 * 5 * 3, "blank strip on: 4 strips become 5"
    assert with_blank[1, -5] == 1 and with_blank[0, -5] == 0, (
        "blank strip on: row 2's blank number cell reads 1, row 1's reads 0"
    )

    LOOP2 = ring(0, 0, 1, 1)
    assert hybrid.failures(LOOP2, hybrid.Conditions(2, 2)) == [
        "banana at r1c1 is a 2x2 rectangle"
    ], "2x2 loop: the only failure is its odd 2x2 block"
    assert (
        hybrid.why_not_hybrid(LOOP2, hybrid.Conditions(2, 2))
        == "banana at r1c1 is a 2x2 rectangle"
    ), "why_not_hybrid gives the first failure"
    assert hybrid.failures(frozenset(), hybrid.Conditions(2, 2)) == ["no edge is on"], (
        "a set of edges that is no network fails as the plain reader says"
    )

    assert all(
        hybrid.parse_cell(hybrid.cell_name(cell)) == cell
        for cell in [(0, 0), (3, 2), (1, -1), (0, -4), (-2, 3), (-5, 0)]
    ), "a cell's name reads back as the cell"
    assert cells("r2c3", "r2:turn", "c3:cross") == [(1, 2), (1, -1), (-4, 2)], (
        "r2c3, r2:turn and c3:cross name a grid cell and two number cells"
    )
    for bad in ("r2", "x1:turn", "r0c1", "r1:loop", "r1c1:turn"):
        #  names no cell
        with pytest.raises(ValueError):
            hybrid.parse_cell(bad)

    FOUR_LOOPS = from_drawing(["┌┐┌┐", "└┼┼┘", "┌┼┼┐", "└┘└┘"])
    assert value_rows(FOUR_LOOPS, 4, 4) == [
        "    0220",
        "    0000",
        "    0000",
        "    4224",
        "00041111",
        "20021441",
        "20021441",
        "00041111",
    ], "four loops: the board's values as worked by hand"
    assert hybrid.failures(FOUR_LOOPS, hybrid.Conditions(4, 4)) == [], (
        "four loops: a valid hybrid grid"
    )
    assert hybrid.why_not_hybrid(FOUR_LOOPS, hybrid.Conditions(4, 4)) == "", (
        "four loops: why_not_hybrid is empty"
    )

    # A circled cell's value is its region's size.
    assert (
        hybrid.failures(
            FOUR_LOOPS,
            hybrid.Conditions(
                4, 4, circles=frozenset(cells("r2c2", "r2c3", "r3c2", "r3c3"))
            ),
        )
        == []
    ), "four loops: all four crosses can be circled"
    assert hybrid.failures(
        FOUR_LOOPS, hybrid.Conditions(4, 4, circles=frozenset(cells("r1c1")))
    ) == ["circle at r1c1: value 1, region of 12 cells"], (
        "four loops: a circled turn breaks only the circle rule"
    )
    assert hybrid.failures(
        FOUR_LOOPS, hybrid.Conditions(4, 4, circles=frozenset(cells("r2c2", "r1:turn")))
    ) == ["circle at r1:turn: value 4, region of 16 cells"], (
        "four loops: a circled number cell is held to the same rule"
    )
    assert hybrid.failures(
        FOUR_LOOPS, hybrid.Conditions(4, 4, circles=frozenset([(-1, -1), (0, -5)]))
    ) == ["circle off the board: (-1, -1)", "circle off the board: (0, -5)"], (
        "a circle on an icon cell or off the board is refused"
    )

    U_SHAPE = from_drawing(["┌┐┌┐", "├┼┼┤", "└┴┴┘"])
    assert value_rows(U_SHAPE, 3, 4) == [
        "    0110",
        "    1111",
        "    0000",
        "    2112",
        "00041111",
        "22003443",
        "02021331",
    ], "U shape: the board's values as worked by hand"
    assert hybrid.failures(U_SHAPE, hybrid.Conditions(3, 4)) == [
        "chocolate at c1:straight is not a rectangle: 6 cells in a 2x4 box"
    ], "U shape: the only failure is the chocolate that is no rectangle"

    ROUND_THE_ICON = from_drawing([" ┌┐ ", "┌┤├┐", "└┴┴┘"])
    assert value_rows(ROUND_THE_ICON, 3, 4) == [
        "    0000",
        "    0220",
        "    0000",
        "    2112",
        "00020110",
        "02021331",
        "02021331",
    ], "round the icon: the board's values as worked by hand"
    assert hybrid.failures(ROUND_THE_ICON, hybrid.Conditions(3, 4)) == [
        "chocolate at c1:cross would need an icon cell"
    ], "round the icon: the only failure names the icon cell"

    C_SHAPE = from_drawing(["┌┐┌┐", "└┼┤│", "┌┼┤│", "└┘└┘"])
    assert [row[:4] for row in value_rows(C_SHAPE, 4, 4)[4:]] == [
        "0004",
        "1111",
        "1111",
        "0004",
    ], "C shape: the left strips as worked by hand"
    assert hybrid.failures(C_SHAPE, hybrid.Conditions(4, 4)) == [], (
        "C shape: valid with no blank strip"
    )
    assert hybrid.failures(C_SHAPE, hybrid.Conditions(4, 4, blank_strip=True)) == [
        "chocolate at r1:blank is not a rectangle: 12 cells in a 4x5 box"
    ], "C shape: the blank strip joins two rectangles into a C"
    assert (
        hybrid.failures(FOUR_LOOPS, hybrid.Conditions(4, 4, blank_strip=True)) == []
    ), "four loops: still valid with the blank strip"
    assert hybrid.failures(
        FOUR_LOOPS, hybrid.Conditions(4, 4, circles=frozenset(cells("r1:blank")))
    ) == ["circle off the board: (0, -5)"] and hybrid.failures(
        FOUR_LOOPS,
        hybrid.Conditions(4, 4, circles=frozenset(cells("r1:blank")), blank_strip=True),
    ) == ["circle at r1:blank: value 0, region of 20 cells"], (
        "a blank number cell can be circled only with the blank strip on"
    )

    # Battenberg markings (spec #20). A window is a 2x2 of board cells named by
    # its top-left cell, and a checkerboard window has its diagonal cells sharing
    # a parity and its side-by-side pairs differing. This grid, checked by hand,
    # has three: r1:turn is 2 1 over 1 2, across the turn strip and the grid;
    # r2:turn is 1 2 over 0 3, across them too; r1c3 is 1 0 over 4 1, on the grid.
    CHECKERED = from_drawing(["┌┬┐ ", "│├┼┐", "├┴┴┤", "└──┘"])
    assert value_rows(CHECKERED, 4, 4) == [
        "    0010",
        "    1311",
        "    1110",
        "    2012",
        "01021310",
        "11112341",
        "04003333",
        "00221221",
    ], "checkered: the board's values as worked by hand"
    checkered = hybrid.values(CHECKERED, 4, 4)
    assert len(hybrid.windows(checkered)) == 33, (
        "a 4x4 board has 33 windows: 9 on the grid, 12 in or across each side's strips"
    )
    assert len(
        hybrid.windows(hybrid.values(CHECKERED, 4, 4, blank_strip=True))
    ) == 39 and (0, -5) not in hybrid.windows(checkered), (
        "the blank strip adds 3 windows a side, and r1:blank names one only then"
    )
    assert hybrid.checkerboard_windows(checkered) == cells(
        "r1:turn", "r1c3", "r2:turn"
    ), "checkered: its checkerboard windows are r1:turn, r1c3 and r2:turn"
    assert hybrid.checkerboard_windows(hybrid.values(FOUR_LOOPS, 4, 4)) == [], (
        "four loops: no checkerboard window"
    )
    assert hybrid.failures(CHECKERED, hybrid.Conditions(4, 4)) == [], (
        "checkered: a valid hybrid grid"
    )
    assert (
        hybrid.failures(
            CHECKERED,
            hybrid.Conditions(4, 4, battenberg=frozenset(cells("r1c3", "r1:turn"))),
        )
        == []
    ), "checkered: a marking on the grid and one across the grid and a strip hold"
    assert hybrid.failures(
        CHECKERED,
        hybrid.Conditions(4, 4, battenberg=frozenset(cells("r1c3", "r1c1", "c1:turn"))),
    ) == [
        "Battenberg marking at c1:turn: not a checkerboard window",
        "Battenberg marking at r1c1: not a checkerboard window",
    ], "checkered: a marking that fails is reported by its window"
    assert hybrid.failures(
        CHECKERED,
        hybrid.Conditions(
            4, 4, battenberg=frozenset(cells("r1c3")), battenberg_only=True
        ),
    ) == [
        "checkerboard window at r1:turn has no Battenberg marking",
        "checkerboard window at r2:turn has no Battenberg marking",
    ], "checkered: the negative constraint reports each unmarked checkerboard window"
    assert (
        hybrid.failures(
            CHECKERED,
            hybrid.Conditions(
                4,
                4,
                battenberg=frozenset(cells("r1:turn", "r1c3", "r2:turn")),
                battenberg_only=True,
            ),
        )
        == []
    ), "checkered: all three marked meets the negative constraint"
    assert (
        hybrid.failures(FOUR_LOOPS, hybrid.Conditions(4, 4, battenberg_only=True)) == []
    ), "four loops: the negative constraint with no marking holds"
    assert hybrid.failures(
        CHECKERED,
        hybrid.Conditions(
            4, 4, battenberg=frozenset(cells("r4c4", "c4:turn", "r1:blank"))
        ),
    ) == [
        "Battenberg marking at c4:turn: c5:turn is off the board",
        "Battenberg marking at r1:blank: r1:blank is off the board",
        "Battenberg marking at r4c4: r4c5 is off the board",
    ], "a window that is not wholly on the board is refused, naming the cell"
    blank_board = hybrid.values(CHECKERED, 4, 4, blank_strip=True)
    assert [blank_board[r, -5] for r in range(4)] == [1, 0, 0, 0] and [
        blank_board[-5, c] for c in range(4)
    ] == [0, 0, 0, 1], "blank strip on: the strip's values as worked by hand"
    assert (0, -5) in hybrid.checkerboard_windows(blank_board) and not any(
        "Battenberg" in reason
        for reason in hybrid.failures(
            CHECKERED,
            hybrid.Conditions(
                4, 4, blank_strip=True, battenberg=frozenset(cells("r1:blank"))
            ),
        )
    ), "blank strip on: a window in the blank strip is a window like any other"
    assert hybrid.parse_windows("r1c3 r1:turn", 4, 4) == frozenset(
        cells("r1c3", "r1:turn")
    ), "parse_windows reads window names on the board"
    for bad, off in (
        ("r4c4", "r4c5"),
        ("r4:turn", "r5:turn"),
        ("r1:blank", "r1:blank"),
    ):
        try:
            hybrid.parse_windows(f"r1c3 {bad}", 4, 4)
            raise AssertionError(f"parse_windows refuses {bad}")
        except ValueError as e:
            assert f"window {bad} " in str(e) and f"{off} is off" in str(e), (
                f"parse_windows refuses {bad}, naming {off} ({e})"
            )
    assert hybrid.parse_windows("r1:blank", 4, 4, blank_strip=True) == frozenset(
        [(0, -5)]
    ), "parse_windows takes r1:blank with the blank strip on"

    assert hybrid.drawing(FOUR_LOOPS, 4, 4, cells("r2c2", "c1:turn")) == [
        "          ┼  0  2  2  0",
        "          ┬  0  0  0  0",
        "          ─  0  0  0  0",
        " ┼  ├  │  ┘ (4) 2  2  4",
        " 0  0  0  4  ┌──┐  ┌──┐",
        " 2  0  0  2  └─(┼)─┼──┘",
        " 2  0  0  2  ┌──┼──┼──┐",
        " 0  0  0  4  └──┘  └──┘",
    ], "four loops drawn with a circled cross and a circled number cell"
    assert hybrid.drawing(LOOP3, 3, 3, blank_strip=True) == [
        "             □  0  1  0",
        "             ┼  0  0  0",
        "             ┬  0  0  0",
        "             ─  1  2  1",
        " □  ┼  ├  │  ┘  2  0  2",
        " 0  0  0  1  2  ┌─────┐",
        " 1  0  0  2  0  │     │",
        " 0  0  0  1  2  └─────┘",
    ], "the blank strip is drawn outermost, under a hollow square"
