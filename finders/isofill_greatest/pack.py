"""Stage 2 of the two-stage hunt: a fixed target, and a legal set of lines
that makes it unique.

    uv run finders/isofill_greatest/joint.py BOARD TARGET.jsonl --overlap any
    uv run finders/isofill_greatest/pack.py BOARD TARGET.jsonl OUT.jsonl

Stage 1 is `joint.py --overlap any`, which finds a target that can be unique
with the drawing rules relaxed. Stage 2 takes that target (the last `grid`
record of TARGET.jsonl) and keeps the pool lines that hold on it.

First the saturation check: with every holding line on, count the grids up to
`--cap`. Lines only remove grids, so a count of 2 or more means no set of
pool lines makes the target unique, drawing rules aside. It is the cheap test
of whether a target can be unique at all.

Then `joint.search` with the target fixed: draw a legal set of holding lines
(`synth.legality_clauses`), and for each second grid G it allows, add "some
holding line that fails on G is on". An unsatisfiable draw means no legal set
of pool lines makes the target unique. A unique set is minimised by dropping
each line the target stays unique without.
"""

import argparse
import sys
import time
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))

# isort: split
import hunt_files
from board import cell_name, drawn, ends, read_board
from domains import read_domains
from joint import Joint, build_pool, search
from rules import violations
from sat_model import SatIsofill
from synth import _holds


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
    """The lines of `pool` that have a greatest cell on `grid`."""
    return [line for line in pool if _holds([grid[r][c] for r, c in line])]


def _check_target(base_lines, grid):
    broken = violations(grid, base_lines)
    if broken:
        raise ValueError(f"the target is not a grid of the board: {broken[0]}")


def saturation(n, base_lines, pool, grid, *, cap, time_limit, domains=None):
    """`(status, count)` with every line of `pool` that holds on the target
    `grid` on the board, overlap rules ignored: `unique` (the target alone),
    `several` (`count` grids found, `cap` at most) or `timeout` (`count` found
    before it)."""
    _check_target(base_lines, grid)
    board = SatIsofill(n, [*base_lines, *holding(pool, grid)], domains)
    deadline = time.monotonic() + time_limit
    count = 0
    while count < cap:
        found = board.solve(deadline) if time.monotonic() < deadline else None
        if found is None:
            return "timeout", count
        if found is False:
            break
        count += 1
        board.forbid(found)
    return ("unique" if count == 1 else "several"), count


def pack(
    n,
    base_lines,
    pool,
    diag,
    grid,
    *,
    overlap="ends",
    domains=None,
    rounds=100000,
    time_limit,
    log=lambda record: None,
):
    """A minimal legal set of `pool` lines, drawn under `overlap`, that makes
    the target `grid` unique on the board, or why there is none (`Packed`)."""
    _check_target(base_lines, grid)
    joint = Joint(n, base_lines, holding(pool, grid), diag, overlap, domains)
    joint.fix(grid)
    end = search(joint, base_lines, rounds=rounds, time_limit=time_limit, log=log)
    return Packed(
        end.status,
        grid,
        tuple(drawn(joint.pool[i]) for i in end.chosen),
        end.round,
        end.what,
    )


def read_target(path):
    """The grid of the last record of `path` that has one."""
    _, records = hunt_files.read_log(path)
    rows = [r["grid"] for r in records if "grid" in r]
    if not rows:
        raise ValueError(f"{path} holds no record with a grid")
    return tuple(tuple(map(int, row)) for row in rows[-1])


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("board", type=Path)
    p.add_argument("target", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--sizes", default="3")
    p.add_argument("--diagonal", default="3")
    p.add_argument("--share-ends", action="store_true")
    p.add_argument("--overlap", choices=["none", "ends", "any"], default="ends")
    p.add_argument("--domains", type=Path)
    p.add_argument("--cap", type=int, default=20)
    p.add_argument("--time-limit", type=float, default=600.0)
    a = p.parse_args(argv)
    n, lines = read_board(a.board)
    sizes = {int(v) for v in a.sizes.split(",")} if a.sizes else set()
    diag_sizes = {int(v) for v in a.diagonal.split(",")} if a.diagonal else set()
    shared = sorted({e for line in lines for e in ends(line)}) if a.share_ends else ()
    pool, diag = build_pool(n, lines, sizes, diag_sizes, shared)
    domains = read_domains(a.domains) if a.domains else None
    grid = read_target(a.target)

    with hunt_files.open_log(a.out) as append:

        def log(record):
            append(record)
            print(record, flush=True)

        status, count = saturation(
            n,
            lines,
            pool,
            grid,
            cap=a.cap,
            time_limit=a.time_limit,
            domains=domains,
        )
        log(
            {
                "saturation": status,
                "grids": count,
                "holding_lines": len(holding(pool, grid)),
            }
        )
        if status != "unique":
            return
        end = pack(
            n,
            lines,
            pool,
            diag,
            grid,
            overlap=a.overlap,
            domains=domains,
            time_limit=a.time_limit,
            log=log,
        )
        record = {"status": end.status, "round": end.round}
        if end.status == "hit":
            record["lines"] = [[cell_name(c) for c in line] for line in end.lines]
            record["grid"] = ["".join(map(str, row)) for row in end.grid]
        if end.what:
            record["timeout"] = end.what
        log(record)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
