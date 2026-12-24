"""Each hit is proved again on CP-SAT (`model.py`), which shares no code with
the SAT engine the cut loop runs on."""

import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from board import ends
from joint import Joint, build_pool
from line_pool import crossed_twice
from model import IsofillModel
from pack import pack
from rules import violations

N = 5


def grid(*rows):
    return tuple(tuple(map(int, row)) for row in rows)


UNIQUE = grid("44442", "14222", "11233", "10003", "10033")
SEVERAL = grid("23311", "23311", "22310", "24000", "44440")
POOL, DIAG = build_pool(N, [], {3}, {3}, ())


def check_legal_sharing(lines):
    seen = {}
    for line in lines:
        line_ends = {line[0], line[-1]} if line in DIAG else ends(line)
        for cell in line:
            if cell in seen:
                assert cell in line_ends and cell in seen[cell], (cell, lines)
            seen[cell] = line_ends


@pytest.mark.parametrize("overlap", ["ends", "any"])
def test_hit(overlap):
    """Under `any` the draw takes many more lines than the target needs, so
    the minimality check below has lines to find dropped."""
    out = pack(N, [], POOL, DIAG, UNIQUE, overlap=overlap, time_limit=60)
    assert out.status == "hit", out
    assert out.grid == UNIQUE
    assert not violations([list(r) for r in UNIQUE], out.lines)
    if overlap == "ends":
        check_legal_sharing(out.lines)
    proof = IsofillModel(N, out.lines).check(60)
    assert (proof.status, proof.first) == ("unique", UNIQUE), proof
    for k in range(len(out.lines)):
        fewer = out.lines[:k] + out.lines[k + 1 :]
        status = IsofillModel(N, fewer).check(60).status
        assert status == "not_unique", (out.lines[k], status)


def test_fixed_target():
    """`Joint.fix` holds the draw at the target against phases that prefer
    another grid."""
    joint = Joint(N, [], [], {})
    joint.fix(UNIQUE)
    joint.draw.solver.set_phases(
        [
            joint.draw.x[(r, c), v]
            for r, row in enumerate(SEVERAL)
            for c, v in enumerate(row)
        ]
    )
    drawn_grid, _ = joint.draw_pair(time.monotonic() + 60)
    assert drawn_grid == UNIQUE, drawn_grid


def test_no_legal_set():
    out = pack(N, [], POOL, DIAG, SEVERAL, overlap="any", time_limit=60)
    assert out.status == "none", out
    # This target is unique with every holding line on, so here the drawing
    # rules alone block every set, shared cells under `none` and the three-cell cap.
    out = pack(N, [], POOL, DIAG, UNIQUE, overlap="none", time_limit=60)
    assert out.status == "none", out
    out = pack(N, [], POOL, DIAG, UNIQUE, max_short=0, time_limit=60)
    assert out.status == "none", out


def test_crossed_twice():
    long = ((0, 0), (1, 1), (2, 2))
    first, second = ((0, 1), (1, 0), (2, 0)), ((1, 2), (2, 1), (3, 1))
    assert crossed_twice([long, first]) is None
    assert crossed_twice([long, first, second]) == long


def test_refuses_a_bad_target():
    broken = grid("44442", "14222", "11233", "10003", "10034")
    with pytest.raises(ValueError) as caught:
        pack(N, [], POOL, DIAG, broken, time_limit=60)
    assert "not a grid of the board" in str(caught.value), caught.value
