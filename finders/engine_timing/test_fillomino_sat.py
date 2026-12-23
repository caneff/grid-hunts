"""The PySAT fillomino engine against a flood-fill brute force (#19).

uv run pytest finders/engine_timing/test_fillomino_sat.py
"""

import sys
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fillomino_sat

LIMIT = 30.0


def is_fillomino(grid):
    """The rule read off a finished grid: every orthogonally connected blob
    of one digit has as many cells as that digit."""
    side = len(grid)
    seen = set()
    for r, c in product(range(side), repeat=2):
        if (r, c) in seen:
            continue
        blob, stack = {(r, c)}, [(r, c)]
        while stack:
            y, x = stack.pop()
            for q in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                inside = q[0] in range(side) and q[1] in range(side)
                if inside and grid[q[0]][q[1]] == grid[r][c] and q not in blob:
                    blob.add(q)
                    stack.append(q)
        if len(blob) != grid[r][c]:
            return False
        seen |= blob
    return True


def brute(side, cap, givens):
    """Every valid grid of a small board, as a sorted list of tuples of row
    tuples."""
    cells = list(product(range(side), repeat=2))
    out = []
    for digits in product(range(1, cap + 1), repeat=len(cells)):
        if any(digits[cells.index(p)] != v for p, v in givens.items()):
            continue
        grid = [digits[r * side : (r + 1) * side] for r in range(side)]
        if is_fillomino(grid):
            out.append(tuple(map(tuple, grid)))
    return sorted(out)


def listed(side, cap, givens):
    found = fillomino_sat.grids(side, cap, givens, most=10**6, time_limit=LIMIT)
    return sorted(tuple(map(tuple, g)) for g in found)


def test_enumeration_matches_brute_force():
    assert len(brute(3, 3, {})) == 38
    assert listed(3, 3, {}) == brute(3, 3, {})
    assert listed(2, 2, {}) == brute(2, 2, {}) == []


def test_verdicts_match_brute_force_on_clue_sets():
    for givens in ({(0, 0): 1}, {(1, 1): 3}, {(0, 0): 3, (2, 2): 3}, {(0, 0): 2}):
        want = len(brute(3, 3, givens))
        status = fillomino_sat.uniqueness(3, 3, givens, time_limit=LIMIT).status
        expected = (
            "infeasible" if want == 0 else "unique" if want == 1 else "not_unique"
        )
        assert status == expected, (givens, status, want)


def test_cap_above_side_is_a_wider_digit_range():
    assert listed(3, 4, {}) == brute(3, 4, {})


def test_timeout_is_never_a_verdict():
    # Nine rows of nothing given: a 9x9 board cannot be settled in a
    # millisecond.
    proof = fillomino_sat.uniqueness(9, 9, {}, time_limit=0.001)
    assert proof.status == "timeout", proof


def test_grids_raises_when_the_clock_runs_out():
    try:
        fillomino_sat.grids(9, 9, {}, most=10**6, time_limit=0.001)
    except TimeoutError:
        return
    raise AssertionError("a partial list came back as the grids")
