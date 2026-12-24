"""`second_proof.check`, the independent uniqueness check on clingo
(`second_proof.lp`): the statuses and witness grids of
`RuleCheck`, read against `rules.py` over every 3x3 grid and over the 2,808
isofill grids at 4x4.

    uv run pytest finders/isofill_greatest/test_second_proof.py
"""

import itertools
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
import second_proof
from rules import violations

ROW0 = ((0, 0), (0, 1), (0, 2))
COL0 = ((0, 0), (1, 0), (2, 0))
UNIQUE_4 = [
    ((0, 3), (1, 1), (1, 2)),
    ((2, 1), (2, 3), (3, 2)),
    ((3, 0), (3, 1), (3, 2)),
    ((1, 0), (2, 0), (3, 0)),
    ((0, 3), (1, 1), (3, 0)),
]
INFEASIBLE_4 = [
    ((1, 2), (2, 0), (2, 1)),
    ((0, 0), (1, 0), (2, 1)),
    ((2, 1), (3, 2), (3, 3)),
    ((2, 0), (2, 3), (3, 1)),
    ((1, 3), (2, 3), (3, 3)),
]


def isofill_4():
    found, done = second_proof.grids(4, [], most=0, time_limit=120)
    assert done
    return found


def test_four_by_four_has_2808_grids():
    assert len(isofill_4()) == 2808


def tilings_4():
    """Every 4x4 isofill grid, built without a solver: tile the board with
    four connected 4-cell regions, then give the regions the digits 0..3 in
    each order."""
    cells = [(r, c) for r in range(4) for c in range(4)]

    def regions(first, free):
        """Connected 4-cell sets of `free` holding `first`."""
        found, grow = set(), [frozenset([first])]
        while grow:
            part = grow.pop()
            if len(part) == 4:
                found.add(part)
                continue
            for r, c in part:
                around = ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1))
                grow += [part | {q} for q in around if q in free and q not in part]
        return found

    def tile(free):
        if not free:
            yield []
            return
        first = min(free)
        for part in regions(first, free):
            for rest in tile(free - part):
                yield [part, *rest]

    out = []
    for tiling in tile(frozenset(cells)):
        for digits in itertools.permutations(range(4)):
            grid = [[0] * 4 for _ in range(4)]
            for part, d in zip(tiling, digits, strict=True):
                for r, c in part:
                    grid[r][c] = d
            out.append(tuple(map(tuple, grid)))
    return out


def test_the_tiling_generator_agrees_with_the_solver():
    assert sorted(tilings_4()) == sorted(isofill_4())


def read_by_rules(n, lines):
    """Every grid `rules.py` passes: all n^(n*n) at 3x3, the solver-free
    isofill grids at 4x4."""
    if n == 3:
        pool = (
            tuple(tuple(flat[r * 3 : r * 3 + 3]) for r in range(3))
            for flat in itertools.product(range(3), repeat=9)
        )
    else:
        pool = tilings_4()
    return [g for g in pool if not violations([list(row) for row in g], lines)]


def test_verdicts_match_rules_py():
    cases = [(3, [ROW0]), (3, [ROW0, COL0]), (3, []), (4, UNIQUE_4), (4, INFEASIBLE_4)]
    seen = set()
    for n, lines in cases:
        every = read_by_rules(n, lines)
        want = ("infeasible", "unique", "not_unique")[min(len(every), 2)]
        got = second_proof.check(n, lines, time_limit=60)
        assert got.status == want, (lines, got.status, len(every))
        if want == "unique":
            assert got.first == every[0], (lines, got.first)
        if want == "not_unique":
            assert {got.first, got.second} <= set(every) and got.first != got.second
        found, done = second_proof.grids(n, lines, most=0, time_limit=60)
        assert done and sorted(found) == sorted(every), lines
        seen.add(want)
    assert seen == {"infeasible", "unique", "not_unique"}, seen


def test_a_cut_off_run_is_timeout():
    assert second_proof.check(10, [], time_limit=0.001).status == "timeout"



def test_a_cut_off_run_holding_two_grids_is_not_unique(monkeypatch):
    two = (((0,),), ((1,),))
    monkeypatch.setattr(second_proof, "grids", lambda *a: (list(two), False))
    got = second_proof.check(1, [], time_limit=1)
    assert (got.status, got.first, got.second) == ("not_unique", *two)
    monkeypatch.setattr(second_proof, "grids", lambda *a: (list(two[:1]), False))
    assert second_proof.check(1, [], time_limit=1).status == "timeout"
