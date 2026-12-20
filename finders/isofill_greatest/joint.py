"""The joint search: the target grid and its new lines drawn together, on one
SAT model, so every second grid found constrains every later target.

    uv run finders/isofill_greatest/joint.py BOARD OUT.jsonl [--size N]
        [--sizes 3] [--diagonal 3] [--share-ends] [--overlap ends]
        [--domains FILE] [--batch 10] [--rounds K] [--time-limit S]

The draw model is the board (`SatIsofill`) plus one switch per candidate
line: a switched-on line holds on the drawn grid T, and the switched-on lines
are legal together (`line_pool.legality_clauses`). Each second grid G a check
finds, and each relabeling of G the base lines allow, adds one clause: some
switched-on line fails on G. Since a switched-on line holds on T, that clause
also rules out T = G, so G is never drawn as a target; with G unbreakable by
every candidate line, the target is forced to G instead (any other target
would have G as a second grid). The draw and the check both hold the board's
domain map (`domains.py`) as unit clauses. The clauses do not depend on T, so nothing
is thrown away between targets.

Each round draws (T, lines), then asks the check solver (one for the whole
run, the lines behind switches) for up to `--batch` grids other than T under
those lines. None: a hit, then shrunk by dropping each line the board stays
unique without. The draw model unsatisfiable: no target and lines from this
pool make the board unique, a proof for the pool (the forced-target units
included).

`--trades` lists, after each draw, every valid two-cell trade of T (two
cells of different digits swapped, each next to the other's region, the
result a valid grid by `rules.py`) and adds each as a cut. A trade is a
grid every chosen line must tell from T, so this rules out a target's local
shifts all at once instead of one check at a time. A trade still passed by
every chosen line sends the round back to the draw without a check.
`--min-lines K` asks the draw for at least K lines: left alone it takes 0-8
on the three-corner opener, too few to see a target's trades, and the
target moves every round. `--max-short K` allows at most K chosen lines of
three cells (Chris: some
three-cell lines, most of them four or more).

The draw does not minimise the number of lines: more lines break more
grids, and the hit is shrunk afterwards.

`search` is that loop, and `steer` the three draw steering knobs. Stage 2 of
the two-stage hunt (`pack.py`) runs the same loop with the target fixed
(`Joint.fix`), and the hunt (`isofill_finder.py`) runs both stages.
"""

import argparse
import json
import random
import sys
import time
from pathlib import Path
from typing import NamedTuple

import numpy as np
from pysat.card import CardEnc, EncType

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from board import cell_name, drawn, ends, read_board
from domains import board_domains
from line_pool import (
    class_killers,
    connected_sets,
    diagonal_paths,
    holds,
    legality_clauses,
)
from rules import violations
from sat_model import SatIsofill


class Outcome(NamedTuple):
    """How `search` ended, in `round`: `hit` (`grid` is unique under the pool
    lines `chosen`, `drawn` of them before the shrink), `none` (the draw is
    unsatisfiable: no target and lines from the pool are unique), `timeout`
    (`what` reached the time limit) or `rounds` (all of them used)."""

    status: str
    round: int
    grid: tuple | None = None
    chosen: tuple = ()
    drawn: int = 0
    what: str = ""


class Joint:
    def __init__(self, n, lines, pool, diag, overlap="ends", domains=None):
        self.n, self.lines, self.pool = n, lines, pool
        self.draw = d = SatIsofill(n, lines, domains)
        self.on = [d.pool.id(("on", i)) for i in range(len(pool))]
        for i, line in enumerate(pool):
            d.add_line(line, self.on[i])
        for cl in legality_clauses(pool, diag, overlap, lambda i: self.on[i], d.pool):
            d.solver.add_clause(cl)
        # Lines on by default: more lines break more grids.
        d.solver.set_phases(self.on)
        self.check = SatIsofill(n, lines, domains)
        self.check_on = {}
        self.seen = set()
        self.keys = set()
        self.forced = None
        self.clauses = 0

    def add(self, grid, relabel=True):
        """`grid`, and with `relabel` its relabelings, as draw clauses.
        False when an unbreakable grid forces a target that contradicts one
        forced before (the draw is then unsatisfiable)."""
        grids, fails = class_killers(self.pool, grid, self.lines, relabel)
        for r in range(len(grids)):
            packed = grids[r].tobytes()
            if packed in self.seen:
                continue
            self.seen.add(packed)
            killers = np.flatnonzero(fails[r])
            if len(killers) == 0:
                g = tuple(map(tuple, grids[r].reshape(self.n, self.n).tolist()))
                if self.forced is not None and self.forced != g:
                    self.draw.solver.add_clause([])
                    return False
                self.forced = g
                for p, v in zip(self.draw.cells, grids[r].tolist(), strict=True):
                    self.draw.solver.add_clause([self.draw.x[p, v]])
                continue
            key = np.packbits(fails[r]).tobytes()
            if key in self.keys:
                continue
            self.keys.add(key)
            self.clauses += 1
            self.draw.solver.add_clause([self.on[i] for i in killers.tolist()])
        return True

    def fix(self, target):
        """Hold the target at `target`, a grid of the board: the draw then
        chooses lines only, and an unsatisfiable draw means no lines from the
        pool make `target` unique."""
        for r, row in enumerate(target):
            for c, v in enumerate(row):
                self.draw.solver.add_clause([self.draw.x[(r, c), v]])

    def draw_pair(self, deadline):
        """`(T, chosen line indices)`, False when no pair exists, or None at
        the deadline."""
        grid = self.draw.solve(deadline)
        if not grid:
            return grid
        model = self.draw.solver.get_model()
        chosen = [i for i, v in enumerate(self.on) if model[v - 1] > 0]
        return grid, chosen

    def seconds(self, target, chosen, deadline, batch):
        """Up to `batch` grids other than `target` with the `chosen` lines on;
        [] when there is none (unique), None at the deadline."""
        c = self.check
        for i in chosen:
            if i not in self.check_on:
                self.check_on[i] = c.pool.id(("on", i))
                c.add_line(self.pool[i], self.check_on[i])
        act = c.pool.id(("round", time.monotonic_ns()))
        not_t = [
            -c.x[(r, col), v]
            for r, row in enumerate(target)
            for col, v in enumerate(row)
        ]
        c.solver.add_clause([-act, *not_t])
        assume = [act, *(self.check_on[i] for i in chosen)]
        found = []
        while len(found) < batch:
            g = c.solve(deadline, assume)
            if g is None:
                if not found:
                    c.solver.add_clause([-act])
                    return None
                break
            if g is False:
                break
            found.append(g)
            c.solver.add_clause(
                [
                    -act,
                    *(
                        -c.x[(r, col), v]
                        for r, row in enumerate(g)
                        for col, v in enumerate(row)
                    ),
                ]
            )
        c.solver.add_clause([-act])
        return found


def trades(grid, lines):
    """Every valid two-cell trade of `grid`: two cells of different digits
    swapped, each next to a cell of the other's digit, the result a grid
    `rules.violations` passes (regions connected, `lines` holding)."""
    n = len(grid)

    def beside(p, digit):
        r, c = p
        return any(
            0 <= r + dr < n and 0 <= c + dc < n and grid[r + dr][c + dc] == digit
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
        )

    cells = [(r, c) for r in range(n) for c in range(n)]
    edge = {}
    for p in cells:
        d = grid[p[0]][p[1]]
        for e in range(n):
            if e != d and beside(p, e):
                edge.setdefault((d, e), []).append(p)
    out = []
    g = [list(r) for r in grid]
    for (d, e), ps in edge.items():
        if d > e:
            continue
        for p in ps:
            for q in edge.get((e, d), ()):
                g[p[0]][p[1]], g[q[0]][q[1]] = e, d
                if not violations(g, lines):
                    out.append(tuple(map(tuple, g)))
                g[p[0]][p[1]], g[q[0]][q[1]] = d, e
    return out


def build_pool(n, lines, sizes, diag_sizes, shared):
    taken = {c for line in lines for c in line}
    diag = diagonal_paths(n, taken, diag_sizes, shared) if diag_sizes else {}
    pool = connected_sets(n, taken, sizes, shared) + list(diag)
    return pool, diag


def add_pool_args(parser):
    """The flags `pool_and_domains` reads."""
    parser.add_argument("--sizes", default="3")
    parser.add_argument("--diagonal", default="3")
    parser.add_argument("--share-ends", action="store_true")
    parser.add_argument("--overlap", choices=["none", "ends", "any"], default="ends")
    parser.add_argument("--domains", type=Path)


def pool_and_domains(args, n, lines):
    """`(pool, diag, domains)` for the board with `lines`; `domains` is read
    from `--domains`, or computed."""
    sizes = {int(v) for v in args.sizes.split(",")} if args.sizes else set()
    diag_sizes = {int(v) for v in args.diagonal.split(",")} if args.diagonal else set()
    shared = (
        sorted({e for line in lines for e in ends(line)}) if args.share_ends else ()
    )
    pool, diag = build_pool(n, lines, sizes, diag_sizes, shared)
    return pool, diag, board_domains(n, lines, args.domains)


def steer(joint, min_lines=None, max_short=None, triangle=None):
    """Narrow the draw: at least `min_lines` lines, at most `max_short` of
    three cells, at least `triangle` wholly at row + column <= 7 (1-based)."""
    pool = joint.pool
    short = [joint.on[i] for i, line in enumerate(pool) if len(line) == 3]
    northwest = [
        joint.on[i] for i, line in enumerate(pool) if all(r + c <= 5 for r, c in line)
    ]
    for build, lits, bound in (
        (CardEnc.atleast, joint.on, min_lines),
        (CardEnc.atleast, northwest, triangle),
        (CardEnc.atmost, short, max_short),
    ):
        if bound is None:
            continue
        for cl in build(
            lits, bound=bound, vpool=joint.draw.pool, encoding=EncType.seqcounter
        ).clauses:
            joint.draw.solver.add_clause(cl)


def seed_phases(joint, rng):
    """Steer the first draw by `rng`: lines on, one digit literal in ten."""
    joint.draw.solver.set_phases(
        [*joint.on, *(v if rng.random() < 0.1 else -v for v in joint.draw.x.values())]
    )


def search(
    joint,
    base_lines,
    *,
    rounds,
    time_limit,
    batch=10,
    log=lambda record: None,
    relabel=False,
    trade_cuts=False,
    shrink=True,
):
    """The cut loop (module docstring) on `joint`, whose board has
    `base_lines`. Every solve gets `time_limit` seconds, `log` gets one record
    per round, and `shrink` drops each line of a hit the board stays unique
    without; a line whose removal times out is kept."""
    n, pool = joint.n, joint.pool
    for rnd in range(1, rounds + 1):
        t0 = time.monotonic()
        pair = joint.draw_pair(time.monotonic() + time_limit)
        draw_s = round(time.monotonic() - t0, 1)
        if pair is False:
            return Outcome("none", rnd)
        if pair is None:
            return Outcome("timeout", rnd, what="the draw")
        target, chosen = pair
        if trade_cuts:
            t0 = time.monotonic()
            local = trades(target, base_lines)
            live = [
                g
                for g in local
                if all(holds([g[r][c] for r, c in pool[i]]) for i in chosen)
            ]
            for g in local:
                joint.add(g, relabel=False)
            if live:
                log(
                    {
                        "round": rnd,
                        "lines": len(chosen),
                        "trades": len(local),
                        "trades_live": len(live),
                        "draw_s": draw_s,
                        "trades_s": round(time.monotonic() - t0, 1),
                        "clauses": joint.clauses,
                        "forced": joint.forced is not None,
                    }
                )
                continue
        t0 = time.monotonic()
        found = joint.seconds(target, chosen, time.monotonic() + time_limit, batch)
        check_s = round(time.monotonic() - t0, 1)
        if found is None:
            return Outcome("timeout", rnd, drawn=len(chosen), what="the check")
        if not found:
            kept = list(chosen)
            if shrink:
                for i in sorted(chosen, key=lambda i: -len(pool[i])):
                    trial = [j for j in kept if j != i]
                    deadline = time.monotonic() + time_limit
                    if joint.seconds(target, trial, deadline, 1) == []:
                        kept = trial
            assert not violations(target, base_lines + [pool[i] for i in kept])
            return Outcome("hit", rnd, target, tuple(kept), len(chosen))
        t0 = time.monotonic()
        for g in found:
            joint.add(g, relabel)
        log(
            {
                "round": rnd,
                "lines": len(chosen),
                "seconds": len(found),
                "diffs": [
                    sum(g[r][c] != target[r][c] for r in range(n) for c in range(n))
                    for g in found
                ],
                "draw_s": draw_s,
                "check_s": check_s,
                "add_s": round(time.monotonic() - t0, 1),
                "clauses": joint.clauses,
                "forced": joint.forced is not None,
            }
        )
    return Outcome("rounds", rounds)


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("board", type=Path, nargs="?")
    p.add_argument("out", type=Path)
    p.add_argument("--size", type=int, help="an empty board of this size, no BOARD")
    add_pool_args(p)
    p.add_argument("--batch", type=int, default=10)
    p.add_argument("--rounds", type=int, default=100000)
    p.add_argument("--time-limit", type=float, default=600.0)
    p.add_argument(
        "--relabel",
        action="store_true",
        help="add each second grid's relabelings too (memory: on a 6x6 with"
        " 2,087 lines, 515k clauses and 11 GB by round 78); without, a"
        " relabeling that matters comes back from the check",
    )
    p.add_argument("--seed", type=int, default=0, help="random first phases")
    p.add_argument(
        "--trades",
        action="store_true",
        help="add each drawn target's valid two-cell trades as cuts",
    )
    p.add_argument(
        "--min-lines",
        type=int,
        help="at least this many chosen lines (the draw alone takes few)",
    )
    p.add_argument(
        "--max-short",
        type=int,
        help="at most this many chosen lines of three cells",
    )
    p.add_argument(
        "--triangle",
        type=int,
        help="at least this many chosen lines wholly northwest of the"
        " r1c7-r7c1 diagonal (row + column at most 7), each holding a 3",
    )
    a = p.parse_args(argv)
    if a.size:
        n, lines = a.size, []
    else:
        n, lines = read_board(a.board)
    pool, diag, domains = pool_and_domains(a, n, lines)
    out = a.out.open("a")

    def log(rec):
        out.write(json.dumps(rec) + "\n")
        out.flush()
        print(json.dumps(rec)[:300], flush=True)

    t0 = time.monotonic()
    joint = Joint(n, lines, pool, diag, a.overlap, domains)
    steer(joint, a.min_lines, a.max_short, a.triangle)
    if a.seed:
        seed_phases(joint, random.Random(a.seed))
    log(
        {
            "start": True,
            "n": n,
            "pool": len(pool),
            "clauses": joint.clauses,
            "build_s": round(time.monotonic() - t0, 1),
        }
    )
    end = search(
        joint,
        lines,
        rounds=a.rounds,
        time_limit=a.time_limit,
        batch=a.batch,
        log=log,
        relabel=a.relabel,
        trade_cuts=a.trades,
    )
    if end.status == "hit":
        log(
            {
                "hit": True,
                "round": end.round,
                "size": n,
                "opener": [[cell_name(c) for c in line] for line in lines],
                "lines": [[cell_name(c) for c in drawn(pool[i])] for i in end.chosen],
                "drawn_lines": end.drawn,
                "grid": ["".join(map(str, r)) for r in end.grid],
            }
        )
    elif end.status == "none":
        log(
            {
                "round": end.round,
                "proof": "no target and lines from this pool are unique",
                "forced": joint.forced is not None,
            }
        )
    elif end.status == "timeout":
        log({"round": end.round, "timeout": end.what, "lines": end.drawn})
    out.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
