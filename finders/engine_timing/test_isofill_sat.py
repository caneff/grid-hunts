"""The PySAT isofill engine against a brute force over the free cells (#19).

uv run pytest finders/engine_timing/test_isofill_sat.py
"""

import sys
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isofill_sat

LIMIT = 30.0


def connected(cells):
    cells = set(cells)
    seen, stack = set(), [next(iter(cells))]
    while stack:
        y, x = stack.pop()
        if (y, x) in seen:
            continue
        seen.add((y, x))
        stack += [
            q for q in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)) if q in cells
        ]
    return seen == cells


def is_isofill(grid, n, lo):
    for d in range(lo, lo + n):
        held = [(r, c) for r in range(n) for c in range(n) if grid[r][c] == d]
        if len(held) != n or not connected(held):
            return False
    return True


def brute(n, lo, givens):
    """Every valid grid, enumerating only the cells no given fixes."""
    cells = list(product(range(n), repeat=2))
    free = [p for p in cells if p not in givens]
    out = []
    for digits in product(range(lo, lo + n), repeat=len(free)):
        put = {**givens, **dict(zip(free, digits, strict=True))}
        grid = tuple(tuple(put[r, c] for c in range(n)) for r in range(n))
        if is_isofill(grid, n, lo):
            out.append(grid)
    return sorted(out)


def listed(n, lo, givens):
    found = isofill_sat.grids(n, lo, givens, most=10**6, time_limit=LIMIT)
    return sorted(found)


# 4x4 with nine cells fixed: 4^7 candidates for the brute force.
FOUR = {
    (0, 0): 0,
    (0, 1): 0,
    (1, 0): 0,
    (3, 3): 3,
    (3, 2): 3,
    (2, 3): 3,
    (1, 3): 1,
    (0, 3): 1,
    (0, 2): 1,
}


def test_enumeration_matches_brute_force():
    assert len(brute(3, 0, {})) > 0
    assert listed(3, 0, {}) == brute(3, 0, {})
    assert listed(3, 1, {}) == brute(3, 1, {})
    assert listed(4, 0, FOUR) == brute(4, 0, FOUR)


def test_verdicts_match_brute_force_on_clue_sets():
    sets = (
        {},
        {(0, 0): 0, (1, 1): 1, (2, 2): 2},
        {(0, 0): 0, (0, 1): 0, (0, 2): 0, (1, 0): 1, (1, 1): 1, (1, 2): 1},
        {(0, 0): 0, (0, 2): 0, (1, 1): 0},
        FOUR,
    )
    for givens in sets:
        n = 4 if givens is FOUR else 3
        want = len(brute(n, 0, givens))
        status = isofill_sat.uniqueness(n, 0, givens, time_limit=LIMIT).status
        expected = (
            "infeasible" if want == 0 else "unique" if want == 1 else "not_unique"
        )
        assert status == expected, (givens, status, want)


def test_disconnected_region_is_refused():
    # Digit 0 at both ends of a row of 1s, every other row given: the counts
    # hold and only connectivity rules the board out.
    n = 3
    givens = {(1, c): 2 for c in range(n)}
    givens.update({(0, 0): 0, (0, 1): 1, (0, 2): 0, (2, 0): 1, (2, 1): 0, (2, 2): 1})
    assert brute(n, 0, givens) == []
    assert isofill_sat.uniqueness(n, 0, givens, time_limit=LIMIT).status == "infeasible"


def test_timeout_is_never_a_verdict():
    assert isofill_sat.uniqueness(10, 0, {}, time_limit=0.001).status == "timeout"
