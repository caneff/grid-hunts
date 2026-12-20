"""Which digits each cell can hold on a board: one SAT query per (cell,
digit) on one incremental solver, each grid found marking every (cell,
digit) it shows as possible so most queries are skipped.

    uv run finders/isofill_greatest/domains.py BOARD OUT.json [--time-limit S]

OUT.json holds `{"board": ..., "domains": {"r1c1": [digits], ...},
"unknown": [[cell, digit], ...]}`; a pair that timed out is kept as possible
and listed under `unknown`. `SatIsofill(..., domains=...)` takes the result
as unit clauses (every digit outside a cell's domain is false), which every
grid of the board keeps.

The hunt's entry points (`joint.py`, `pack.py`, `isofill_finder.py`) run this
on their board before their first solve (`board_domains`); their
`--domains OUT.json` reads a saved map instead.
"""

import argparse
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from board import cell_name, parse_cell, read_board
from sat_model import SatIsofill


def cell_domains(n, lines, time_limit=60.0, seed=0, log=None):
    """`(domains, unknown)`: each cell's possible digits, and the pairs whose
    query reached `time_limit` (kept as possible)."""
    board = SatIsofill(n, lines)
    rng = random.Random(seed)
    possible = {(r, c): set() for r in range(n) for c in range(n)}
    unknown = []
    pairs = [(p, d) for p in possible for d in range(n)]
    rng.shuffle(pairs)
    for k, (p, d) in enumerate(pairs):
        if d in possible[p]:
            continue
        board.solver.set_phases(
            [v if rng.random() < 0.1 else -v for v in board.x.values()]
        )
        t0 = time.monotonic()
        grid = board.solve(time.monotonic() + time_limit, [board.x[p, d]])
        if grid is None:
            unknown.append((p, d))
            possible[p].add(d)
        elif grid:
            for r, row in enumerate(grid):
                for c, v in enumerate(row):
                    possible[r, c].add(v)
        if log:
            log(
                f"{k + 1}/{len(pairs)} {cell_name(p)}={d}:"
                f" {'timeout' if grid is None else 'yes' if grid else 'no'}"
                f" {time.monotonic() - t0:.1f}s"
            )
    return possible, unknown


def read_domains(path):
    """The domains a run of this module wrote, keyed by cell."""
    data = json.loads(Path(path).read_text())
    return {parse_cell(k): set(v) for k, v in data["domains"].items()}


def _summary(n, domains, unknown, seconds):
    ruled_out = sum(n - len(v) for v in domains.values())
    return (
        f"ruled out {ruled_out} of {n * n * n} (cell, digit) pairs;"
        f" {len(unknown)} unknown; {seconds:.0f} s"
    )


def board_domains(n, lines, path=None):
    """The domain map of the board: read from `path`, or computed, with a
    line per query and a summary on stderr."""
    if path:
        return read_domains(path)
    t0 = time.monotonic()
    domains, unknown = cell_domains(
        n, lines, log=lambda s: print(f"domains: {s}", file=sys.stderr, flush=True)
    )
    summary = _summary(n, domains, unknown, time.monotonic() - t0)
    print(f"domains: {summary}", file=sys.stderr, flush=True)
    return domains


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("board", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--time-limit", type=float, default=60.0)
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args(argv)
    n, lines = read_board(a.board)
    t0 = time.monotonic()
    domains, unknown = cell_domains(
        n, lines, a.time_limit, a.seed, log=lambda s: print(s, flush=True)
    )
    a.out.write_text(
        json.dumps(
            {
                "board": str(a.board),
                "domains": {cell_name(q): sorted(v) for q, v in domains.items()},
                "unknown": [[cell_name(q), d] for q, d in unknown],
                "seconds": round(time.monotonic() - t0, 1),
            },
            indent=1,
        )
        + "\n"
    )
    print(_summary(n, domains, unknown, time.monotonic() - t0), flush=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
