"""`second_proof.check`, the independent uniqueness check on PySAT lazy cuts
(`finders/engine_timing/isofill_sat.py`): the statuses and witness grids of
`RuleCheck`, read against `rules.py` over every 3x3 grid and over the 2,808
isofill grids at 4x4.

    uv run pytest finders/isofill_greatest/test_second_proof.py
"""

import itertools
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "engine_timing"))

# isort: split
import isofill_sat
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
    return isofill_sat.grids(4, 0, {}, most=10**5, time_limit=120)


def test_four_by_four_has_2808_grids():
    assert len(isofill_4()) == 2808


def read_by_rules(n, lines):
    """Every grid `rules.py` passes: all n^(n*n) at 3x3, the isofill grids
    at 4x4."""
    if n == 3:
        pool = (
            tuple(tuple(flat[r * 3 : r * 3 + 3]) for r in range(3))
            for flat in itertools.product(range(3), repeat=9)
        )
    else:
        pool = isofill_4()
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
        found = isofill_sat.grids(n, 0, {}, most=10**5, time_limit=60, lines=lines)
        assert sorted(found) == sorted(every), lines
        seen.add(want)
    assert seen == {"infeasible", "unique", "not_unique"}, seen


def test_a_cut_off_run_is_timeout():
    assert second_proof.check(10, [], time_limit=0.001).status == "timeout"
