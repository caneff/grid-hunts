"""The condition "at least K valid circles on number cells" (#794), against
the brute force's 4x4 grids.

A valid circle is a cell whose value is the size of its region; the condition
counts the ones on number cells and nothing on a grid cell. The expected
counts are read off the decision log's 18 grids by `hybrid.py`, the
solver-free rule reader: 6 grids hold 2 such cells and the other 12 hold
none, 4 of those with 4 valid circles on grid cells.

    uv run pytest finders/ubahn/test_ubahn_number_circles.py
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import random

import brute
import hybrid
import hybrid_clingo
import hybrid_engines
import hybrid_sat
import network
from pysat.solvers import Cadical195

ROWS = COLS = 4
# The most valid circles on number cells any of the 18 grids holds.
MOST = 2
TIME_LIMIT = 20.0


def split(net):
    cells = hybrid.valid_circles(hybrid.values(net, ROWS, COLS))
    on_numbers = sum(1 for r, c in cells if r < 0 or c < 0)
    return on_numbers, len(cells) - on_numbers


def candidate(net, k):
    return hybrid_engines.Candidate(
        hybrid.Conditions(ROWS, COLS, number_circles=k), net
    )


def takes(net, side, k):
    clauses, edge, _ = hybrid_sat.rules(hybrid.Conditions(side, side, number_circles=k))
    with Cadical195(bootstrap_with=clauses) as solver:
        return solver.solve(
            assumptions=[var if e in net else -var for e, var in edge.items()]
        )


# Two of the grids hold no number-cell circle, so for them only the refusal at
# 1 says anything. The other three, from the climbs of record
# (docs/research/2026-10-11-u-bahn-number-circles), hold what 4x4 never has: a
# circle in an odd region (4x4 only circles a 2 or a 4) and the most a board holds.
MOST_OF_6X6 = [
    "┌┬┬─┬┐",
    "├┼┤┌┼┤",
    "│└┤├┼┘",
    "└─┼┴┤ ",
    "┌┬┘┌┼┐",
    "└┘ └┴┘",
]
A_FIVE = [
    "┌┬┬─┬─┐",
    "├┼┼┐└─┘",
    "├┘├┼─┬┐",
    "├┐│├┐││",
    "├┼┤└┤││",
    "├┘├┐│└┤",
    "└─┴┴┴─┘",
]
MOST_OF_7X7 = [
    "┌┬──┬─┐",
    "├┼┬┐│┌┤",
    "│├┼┘├┼┤",
    "│└┘ ├┘│",
    "├─┬┬┼┐│",
    "│┌┼┘└┼┤",
    "└┴┴──┴┘",
]


def test_the_18_grids_6_with_2_valid_circles_on_number_cells_12():
    def meeting(k):
        return {net for net in GRIDS if split(net)[0] >= k}

    GRIDS = brute.hybrid_grids(ROWS, COLS)
    READER = hybrid_engines.HybridFinder(hybrid.Conditions(ROWS, COLS))

    assert sorted(split(net)[0] for net in GRIDS) == [0] * 12 + [2] * 6, (
        "the 18 grids: 6 with 2 valid circles on number cells, 12 with none"
    )
    assert all(
        len(hybrid.number_cell_circles(hybrid.values(net, ROWS, COLS))) == split(net)[0]
        for net in GRIDS
    ), "the reader counts a grid's valid circles on number cells"
    assert all(
        READER.verify(candidate(net, k)).ok == (net in meeting(k))
        for net in GRIDS
        for k in range(MOST + 2)
    ), (
        f"verify takes every grid at the K it reaches and rejects it one above, "
        f"K up to {MOST + 1}"
    )
    grid_only = [net for net in GRIDS if split(net) == (0, 4)]
    verdict = READER.verify(candidate(grid_only[0], 1))
    assert (
        len(grid_only) == 4
        and not verdict.ok
        and verdict.reason == "0 valid circles on number cells, fewer than 1"
    ), (
        f"a grid with 4 valid circles, none on a number cell, is rejected at K=1 "
        f"({verdict.reason!r})"
    )

    engine = "pysat-lazy"
    for k in range(MOST + 2):
        found = hybrid_sat.listing(
            hybrid.Conditions(ROWS, COLS, number_circles=k),
            cap=len(GRIDS) + 1,
            time_limit=TIME_LIMIT,
        )
        assert not found.timed_out and set(found.grids) == meeting(k), (
            f"{engine}, at least {k}: the brute force's "
            f"{len(meeting(k))} grids, edge for edge (got {len(found.grids)})"
        )
    word, _ = hybrid_sat.Engine().classify(
        hybrid.Conditions(ROWS, COLS, number_circles=MOST + 1),
        time_limit=TIME_LIMIT,
        workers=1,
    )
    assert word == "infeasible", f"{engine}, at least {MOST + 1}: infeasible ({word})"
    pinned = [
        (len(drawn), network.from_drawing(drawn))
        for drawn in (MOST_OF_6X6, A_FIVE, MOST_OF_7X7)
    ]
    for side, seed in ((6, 0), (7, 1)):
        (net,) = hybrid_sat.listing(
            hybrid.Conditions(side, side),
            cap=1,
            time_limit=TIME_LIMIT,
            rng=random.Random(seed),
        ).grids
        pinned.append((side, net))
    wrong, held_values = [], []
    for side, net in pinned:
        board = hybrid.values(net, side, side)
        values = sorted(board[cell] for cell in hybrid.number_cell_circles(board))
        held_values.append(values)
        if not takes(net, side, len(values)) or takes(net, side, len(values) + 1):
            wrong.append((side, len(values)))
    assert not wrong and [len(v) for v in held_values] == [14, 14, 18, 0, 0], (
        f"five grids pinned, holding 14, 14, 18, 0 and 0: taken at the reader's "
        f"count and refused one above (wrong: {wrong})"
    )
    assert held_values[0].count(3) == 5 and held_values[1].count(5) == 1, (
        f"the pinned grids hold a 3 and a 5 on number cells, in odd regions "
        f"({held_values[0]}, {held_values[1]})"
    )

    for k in range(MOST + 2):
        got, timed_out = hybrid_clingo.solve(
            hybrid.Conditions(ROWS, COLS, number_circles=k),
            [],
            len(GRIDS) + 1,
            TIME_LIMIT,
        )
        assert (
            not timed_out and set(got) == meeting(k) and len(got) == len(meeting(k))
        ), (
            f"clingo, at least {k}: the brute force's {len(meeting(k))} grids, edge "
            f"for edge (got {len(got)})"
        )
    word, _ = hybrid_clingo.classify(
        hybrid.Conditions(ROWS, COLS, number_circles=MOST + 1),
        time_limit=TIME_LIMIT,
        workers=1,
    )
    assert word == "infeasible", f"clingo, at least {MOST + 1}: infeasible ({word})"
