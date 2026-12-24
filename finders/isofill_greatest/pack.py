"""Stage 2 of the two-stage hunt: `pack`, a minimal legal set of lines that
makes a fixed target grid unique. In the search, an unsatisfiable draw means
no legal set does.
"""

import sys
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))

# isort: split
from board import drawn
from joint import Joint, search, steer
from line_pool import holds
from rules import violations


class Packed(NamedTuple):
    """How `pack` ended: `hit` (`lines` make `grid` the only grid), `none`
    (proved: no legal set of pool lines does), `timeout` (`what` reached the
    time limit) or `rounds` (all of them used)."""

    status: str
    grid: tuple
    lines: tuple = ()
    round: int = 0
    what: str = ""


def holding(pool, grid):
    return [line for line in pool if holds([grid[r][c] for r, c in line])]


def _check_target(base_lines, grid):
    broken = violations(grid, base_lines)
    if broken:
        raise ValueError(f"the target is not a grid of the board: {broken[0]}")


def pack(
    n,
    base_lines,
    pool,
    diag,
    grid,
    *,
    overlap="ends",
    domains=None,
    max_short=None,
    rounds=100000,
    time_limit,
    log=lambda record: None,
):
    """A minimal legal set of `pool` lines, drawn under `overlap`, that makes
    the target `grid` unique on the board, or why there is none (`Packed`).
    `max_short` caps its lines of three cells."""
    _check_target(base_lines, grid)
    joint = Joint(n, base_lines, holding(pool, grid), diag, overlap, domains)
    joint.fix(grid)
    steer(joint, max_short=max_short)
    end = search(joint, base_lines, rounds=rounds, time_limit=time_limit, log=log)
    return Packed(
        end.status,
        grid,
        tuple(drawn(joint.pool[i]) for i in end.chosen),
        end.round,
        end.what,
    )
