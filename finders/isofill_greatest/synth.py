"""Find new greatest lines that make a board unique: for each target grid, the
fewest new lines, by a counterexample-guided set cover.

    uv run finders/isofill_greatest/synth.py BOARD OUT.jsonl
        [--targets K] [--seed S] [--sizes 3,4,5] [--hits-per-target H]
        [--seed-grids FILE]... [--time-limit T]

Every solve is the SAT engine's (`sat_model.py`), one core.

Targets. Each target is a grid of the board drawn by the SAT engine with a
cell's phase set to a random preferred digit, under one extra condition: every high digit (5 and up) but at most
one touches, orthogonally, a cell off every line that holds 0, 1 or 2. A 6,
7 or 8 that is not its line's greatest sits only beside cells of at most 2,
and one that is the greatest needs the two largest others below it, so a
region with no such neighbour off the lines is one no new line can reach
and no new line can tell apart from another high region. The condition
picks targets; it is no claim about the board.

Per target T, with T fixed. The pool is every orthogonally connected set of
cells off the board's lines, of a size in `--sizes`, that holds on T; with
`--share-ends`, also each such set grown by one end cell of a board line
(`board.ends`) that it touches at one cell, so the new line ends there. Every
other grid of the board is a counterexample G, and the chosen lines must
include one that fails on G; which pool lines fail on G is read in Python
(`rules.greatest`), so the cover is a pure Boolean model: one switch per
pool line, one clause per distinct set of lines killing a G, no cell on two
chosen lines, fewest switched on (`Cover`, one CaDiCaL solver kept across
rounds). Each G enters with its whole
relabeling class (`labels.relabelings`: every digit permutation the board's
own lines survive), T's own class first, so every swap of the free regions
is ruled out in one round. A target whose own class no pool set covers is
logged `unseparable` and skipped before any counterexample is read. A cover is checked by one SAT solve with T forbidden, on one solver per
target kept across rounds: each chosen line is added once behind a switch
literal and a round assumes its lines' switches, so clauses learnt in
earlier rounds are kept: a `not_unique` adds the second grid and its class; a `unique` is a hit, and
since each round's cover is a lower bound, the first hit for T uses the
fewest lines the pool allows for T. The hit's set is then forbidden and the
next asked, up to `--hits-per-target`. An infeasible cover means no set of
the pool works for T, a proof for that pool.

Each line of OUT is one event: `target`, `round` (lines chosen,
counterexamples, seconds), `hit` (the lines and T), `no cover`, or
`timeout`. A timeout is never a hit.
"""

import argparse
import itertools
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
from pysat.card import CardEnc, EncType, ITotalizer
from pysat.formula import IDPool
from pysat.solvers import Cadical195

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from board import cell_name, ends, read_board
from labels import relabelings_array
from model import RuleCheck
from rules import greatest, violations
from sat_model import SatIsofill


def _path_order(start, shape):
    """`shape` from `start` in breadth-first order, so each cell touches an
    earlier one and `board.ends` reads it as drawn."""
    order, seen = [start], {start}
    for r, c in order:
        for q in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            if q in shape and q not in seen:
                seen.add(q)
                order.append(q)
    return tuple(order)


def shape_ends(shape):
    """The cells of `shape` with exactly one orthogonal neighbour in it."""
    cells = set(shape)
    return {
        (r, c)
        for r, c in cells
        if sum(q in cells for q in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)))
        == 1
    }


def connected_sets(n, taken, sizes, shared=()):
    """Every orthogonally connected set of cells off `taken`, size in `sizes`;
    and, for each cell of `shared` (ends of the board's lines), every such set
    one smaller that touches it at exactly one cell, plus that cell as the new
    line's end, written from that end."""
    free = {(r, c) for r in range(n) for c in range(n)} - set(taken)
    found, layer = [], {frozenset([p]) for p in free}
    for size in range(1, max(sizes) + 1):
        if size > 1:
            grown = set()
            for shape in layer:
                for r, c in shape:
                    for q in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                        if q in free and q not in shape:
                            grown.add(shape | {q})
            layer = grown
        if size in sizes:
            found += [tuple(sorted(s)) for s in layer]
        if size + 1 in sizes:
            for e in shared:
                r, c = e
                near = {(r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)}
                found += [
                    (e, *_path_order(next(iter(s & near)), s))
                    for s in layer
                    if len(s & near) == 1
                ]
    return sorted(found, key=lambda s: (len(s), s))


KING = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


def _segment(p, q):
    """A diagonal step p-q as (top-left cell of its 2x2, slope): slope 1 runs
    top-left to bottom-right, -1 the other diagonal. Two lines cross exactly
    where they hold the two slopes of one 2x2 (Chris, 2026-11-29: crossing
    only diagonally)."""
    (r1, c1), (_, c2) = sorted((p, q))
    return ((r1, min(c1, c2)), 1 if c2 > c1 else -1)


def _orth_connected(cells):
    cells = set(cells)
    start = next(iter(cells))
    seen, todo = {start}, [start]
    while todo:
        r, c = todo.pop()
        for q in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            if q in cells and q not in seen:
                seen.add(q)
                todo.append(q)
    return len(seen) == len(cells)


def diagonal_paths(n, taken, sizes, shared=()):
    """New lines with diagonal steps: simple paths of king steps off `taken`
    whose cells are not orthogonally connected (those are `connected_sets`'
    already, drawn with no diagonal), that do not cross themselves; a path
    may start on a cell of `shared`. Returns {path: its diagonal segments},
    keeping per cell set only the drawings with the fewest crossings
    possible (segment sets no other drawing's is a proper subset of)."""
    free = {(r, c) for r in range(n) for c in range(n)} - set(taken)
    best = {}

    def walk(path, segs):
        if len(path) in sizes and segs and not _orth_connected(path):
            key = frozenset(path)
            fs = frozenset(segs)
            if path[0] > path[-1] and path[0] not in shared and path[-1] not in shared:
                pass  # the same path walked from its other end
            else:
                best.setdefault(key, {}).setdefault(fs, tuple(path))
        if len(path) == max(sizes):
            return
        r, c = path[-1]
        for dr, dc in KING:
            q = (r + dr, c + dc)
            if q not in free or q in path:
                continue
            if dr and dc:
                seg = _segment(path[-1], q)
                if (seg[0], -seg[1]) in segs:
                    continue
                walk([*path, q], segs | {seg})
            else:
                walk([*path, q], segs)

    for p in free:
        walk([p], frozenset())
    for e in shared:
        walk([e], frozenset())
    return {
        path: fs
        for drawings in best.values()
        for fs, path in drawings.items()
        if not any(o < fs for o in drawings)
    }


def line_ends(line, diag):
    """A pool line's ends: a diagonal path's two ends, else `shape_ends`."""
    return {line[0], line[-1]} if line in diag else shape_ends(line)


def _swapped(values, a, b):
    return [b if v == a else a if v == b else v for v in values]


def _holds(values):
    top = sorted(values, reverse=True)
    return top[0] > top[1] + top[2]


def add_witnesses(board, triples, pairs):
    """For each digit pair (a, b) of `pairs`, require a set of `triples` that
    holds on the grid and fails once a and b swap: a three-cell line that
    would tell the two regions apart."""
    x, pool, add = board.x, board.pool, board.solver.add_clause
    n = board.n
    patterns = {}
    for values in itertools.product(range(n), repeat=3):
        if _holds(values):
            told = [ab for ab in pairs if not _holds(_swapped(values, *ab))]
            if told:
                patterns[values] = told
    witnesses = {ab: [] for ab in pairs}
    for t in triples:
        for values, told in patterns.items():
            y = pool.id(("witness", t, values))
            for p, v in zip(t, values, strict=True):
                add([-y, x[p, v]])
            for ab in told:
                witnesses[ab].append(y)
    for ab, ys in witnesses.items():
        if not ys:
            raise ValueError(f"no three cells can tell {ab[0]} from {ab[1]}")
        add(ys)


def add_coverage(board, triples):
    """Require every cell of `triples` to lie in one of them that holds on
    the grid, so no cell is out of every three-cell line's sight."""
    x, pool, add, n = board.x, board.pool, board.solver.add_clause, board.n
    patterns = [v for v in itertools.product(range(n), repeat=3) if _holds(v)]
    seen_by = {}
    for t in triples:
        h = pool.id(("holds", t))
        ys = []
        for values in patterns:
            y = pool.id(("pattern", t, values))
            for p, v in zip(t, values, strict=True):
                add([-y, x[p, v]])
            ys.append(y)
        add([-h, *ys])
        for p in t:
            seen_by.setdefault(p, []).append(h)
    for hs in seen_by.values():
        add(hs)


def blind_second(n, lines, target, seen, time_limit):
    """Another grid of the board agreeing with `target` on every cell of
    `seen`: one no line within `seen` can tell from the target. None when
    there is none, or on a timeout (then the second item is False)."""
    board = SatIsofill(n, lines)
    for r, c in seen:
        board.solver.add_clause([board.x[(r, c), target[r][c]]])
    board.forbid(target)
    grid = board.solve(time.monotonic() + time_limit)
    return (None, grid is False) if grid in (None, False) else (grid, True)


class SightedDraw:
    """Targets drawn so that no grid found indistinguishable from an earlier
    target stays so for the next: a counterexample loop over the screens.

    Each set of `sets` gets a switch that, when on, puts it on the grid as a
    line (`SatIsofill.add_line`), so a switched-on set holds. `block(G)`
    requires a switched-on set that fails on G. Any target made unique by
    lines of these sets meets every block, so False from `draw` means none
    is; a target meeting the blocks can still fail the screens."""

    def __init__(self, n, lines, sets, rng, borders="none"):
        """`borders` adds the border condition: `high`, every border between
        two regions of 5-9 has a free cell in sight; `all`, every border
        along a free cell does. A cell is in sight when a switched-on set
        holds it."""
        self.board = b = SatIsofill(n, lines)
        self.switch = {}
        on = {}
        for t in sets:
            self.switch[t] = b.pool.id(("holds", t))
            b.add_line(t, self.switch[t])
            for p in t:
                on.setdefault(p, []).append(self.switch[t])
        if borders != "none":
            self._borders(n, lines, on, borders)
        prefer = {p: rng.randrange(n) for p in b.cells}
        b.solver.set_phases([v if d == prefer[p] else -v for (p, d), v in b.x.items()])
        self.blocks = 0

    def _borders(self, n, lines, on, mode):
        b, add = self.board, self.board.solver.add_clause
        sight = {}
        for p, hs in on.items():
            sight[p] = b.pool.id(("sight", p))
            add([-sight[p], *hs])
        taken = {c for line in lines for c in line}
        low = 5 if mode == "high" else 0
        for r in range(n):
            for c in range(n):
                for q in ((r + 1, c), (r, c + 1)):
                    p = (r, c)
                    if q[0] >= n or q[1] >= n or (p in taken and q in taken):
                        continue
                    seen = [sight[x] for x in (p, q) if x in sight]
                    for d1 in range(low, n):
                        for d2 in range(low, n):
                            if d1 != d2:
                                add([-b.x[p, d1], -b.x[q, d2], *seen])

    def draw(self, deadline):
        return self.board.solve(deadline)

    def block(self, grid):
        """Require a switched-on set that fails on `grid`, so a line could
        tell the next target from it. False when no set fails on it: no
        target but `grid` itself can then be told from it."""
        self.blocks += 1
        clause = [h for t, h in self.switch.items() if greatest(grid, t) is None]
        self.board.solver.add_clause(clause)
        return bool(clause)


def draw_target(n, lines, rng, time_limit, witness=None, coverage=None):
    """A grid of the board meeting the contact condition (module docstring),
    or with `witness` (triples, pairs) the witness condition instead
    (`add_witnesses`), drawn by the SAT engine with each cell's phase set to
    a random digit; None on a timeout. Raises when the board has no such
    grid."""
    board = SatIsofill(n, lines)
    if coverage is not None:
        add_coverage(board, coverage)
    if witness is not None:
        add_witnesses(board, *witness)
    if witness is not None or coverage is not None:
        return _draw(board, rng, time_limit)
    x, o, pool, add = board.x, board.o, board.pool, board.solver.add_clause
    on = {c for line in lines for c in line}
    free = [p for p in board.cells if p not in on]
    touches = []
    for d in range(5, n):
        pairs = []
        for r, c in free:
            for q in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                if q in free:
                    y = pool.id(("touch", d, (r, c), q))
                    add([-y, x[(r, c), d]])
                    add([-y, -o[q, 3]])
                    pairs.append(y)
        t = pool.id(("touches", d))
        add([-t, *pairs])
        touches.append(t)
    for cl in CardEnc.atleast(
        lits=touches, bound=len(touches) - 1, vpool=pool, encoding=EncType.seqcounter
    ).clauses:
        add(cl)
    return _draw(board, rng, time_limit)


def _draw(board, rng, time_limit):
    prefer = {p: rng.randrange(board.n) for p in board.cells}
    board.solver.set_phases(
        [v if d == prefer[p] else -v for (p, d), v in board.x.items()]
    )
    grid = board.solve(time.monotonic() + time_limit)
    if grid is False:
        raise ValueError("no grid of the board meets the target condition")
    return grid


def _packed(grid):
    return bytes(v for row in grid for v in row)


def legality_clauses(pool, diag, overlap, lit, vpool):
    """The clauses saying which lines of `pool` may be chosen together, the
    line `pool[i]` chosen when `lit(i)` is true: shared cells by `overlap`
    (`none`; `ends`, a cell that is an end of both, as `line_ends` reads it,
    at most two lines on it; or `any`), and each line crossed at most once,
    crossings being the two diagonals of one 2x2 (`diag`, from
    `diagonal_paths`)."""
    clauses = []
    on_cell = {}
    for i, line in enumerate(pool):
        for p in line:
            on_cell.setdefault(p, []).append(i)
    ends_of = [line_ends(s, diag) for s in pool]

    def atmost(lits, bound):
        clauses.extend(
            CardEnc.atmost(
                lits, bound=bound, vpool=vpool, encoding=EncType.seqcounter
            ).clauses
        )

    for p, users in on_cell.items():
        if len(users) < 2 or overlap == "any":
            continue
        groups = [[lit(i) for i in users]]
        if overlap == "ends":
            # A line through p (not ending there) excludes every other line
            # on p; lines ending at p, at most two of them. `end` stands for
            # "some line ends at p" in the at-most-one, which keeps the
            # encoding linear in the users (pairwise exclusions were
            # quadratic: ~1.5M clauses for a 3,700-line pool).
            at_end = [lit(i) for i in users if p in ends_of[i]]
            through = [lit(i) for i in users if p not in ends_of[i]]
            groups = [through]
            if at_end:
                end = vpool.id(("end", p))
                clauses.extend([-x, end] for x in at_end)
                groups = [[*through, end]]
                atmost(at_end, 2)
        for group in groups:
            if len(group) > 1:
                atmost(group, 1)
    # Crossings: at a 2x2, `slope[b, o]` is on when a chosen line holds slope
    # o there; a line with diagonals at several 2x2s is crossed at most at one.
    slope = {}
    for i, line in enumerate(pool):
        for seg in diag.get(line, ()):
            if seg not in slope:
                slope[seg] = vpool.id(("slope", seg))
            clauses.append([-lit(i), slope[seg]])
    for i, line in enumerate(pool):
        segs = diag.get(line, ())
        if len(segs) < 2:
            continue
        crossed = []
        for b, o in segs:
            other = slope.get((b, -o))
            if other is None:
                continue
            x = vpool.id(("crossed", i, b))
            clauses.append([-lit(i), -other, x])
            crossed.append(x)
        if len(crossed) > 1:
            atmost(crossed, 1)
    return clauses


def class_killers(pool, grid, base_lines, relabel=True):
    """`(grids, killers)` for `grid` and, with `relabel`, every relabeling the
    base lines allow: row r of `grids` is one of them flattened (uint8), and
    `killers[r, i]` says pool line i fails on it.

    A relabeling moves every line's digits the same way, so the pool lines
    carrying one digit multiset on `grid` hold or fail together: each
    multiset is tested once, for all relabelings at once."""
    n = len(grid)
    by_digits = {}
    for i, line in enumerate(pool):
        digits = tuple(sorted(grid[r][c] for r, c in line))
        by_digits.setdefault(digits, []).append(i)
    group_of = np.empty(len(pool), dtype=np.int64)
    for j, members in enumerate(by_digits.values()):
        group_of[members] = j
    width = max((len(d) for d in by_digits), default=3)
    # Index n is padding, valued below every digit so it sorts last.
    digits = np.full((max(len(by_digits), 1), width), n, dtype=np.int16)
    for j, d in enumerate(by_digits):
        digits[j, : len(d)] = d
    perms = np.arange(n, dtype=np.int16)[None]
    if relabel:
        perms = np.concatenate([perms, relabelings_array(grid, base_lines)])
    padded = np.concatenate(
        [perms, np.full((len(perms), 1), -4 * n, dtype=np.int16)], axis=1
    )
    values = np.sort(padded[:, digits], axis=2)
    fails = values[..., -1] <= values[..., -2] + values[..., -3]
    grids = perms[:, np.array(grid, dtype=np.int16).ravel()].astype(np.uint8)
    return grids, fails[:, group_of] if len(pool) else fails[:, :0]


class Cover:
    """The set cover for one fixed target, on one CaDiCaL solver kept across
    rounds: a switch per pool line, at most one chosen line per cell, one
    clause per distinct set of lines killing a counterexample, and "at most
    k lines" as an assumption on an incremental totalizer. k only grows, so
    each round starts from the last. `unbreakable` lists the
    counterexamples no pool line fails on."""

    MAX_LINES = 24

    def __init__(self, n, lines, target, sizes, shared=(), overlap="none", diag=None):
        """`overlap` says when two chosen lines may share a cell: `none`,
        `ends` (a cell that is an end of both, as `line_ends` reads it; at
        most two lines on it) or `any`. `diag`, from `diagonal_paths`, adds
        lines with diagonal steps; two chosen lines may cross where their
        diagonals make an X, and a line crosses at most once."""
        self.n, self.lines, self.target = n, lines, target
        diag = diag or {}
        taken = {c for line in lines for c in line}
        self.pool = [
            s
            for s in [*connected_sets(n, taken, sizes, shared), *diag]
            if greatest(target, s) is not None
        ]
        self.solver = Cadical195()
        vpool = IDPool(start_from=len(self.pool) + 1)
        for cl in legality_clauses(self.pool, diag, overlap, lambda i: i + 1, vpool):
            self.solver.add_clause(cl)
        self.total = ITotalizer(
            lits=list(range(1, len(self.pool) + 1)),
            ubound=self.MAX_LINES,
            top_id=vpool.top,
        )
        for cl in self.total.cnf.clauses:
            self.solver.add_clause(cl)
        self.k = 0
        # Grids as 100-byte strings: a target's checks reach a million
        # counterexamples, which as nested tuples ran the box out of memory.
        self.seen = {_packed(target)}
        self.empty = False
        self.unbreakable = []
        # Each clause's set of killing lines, as a bit pattern over the pool:
        # ~460 bytes, where a tuple of ~1,000 line numbers cost ~40 KB.
        self.clauses = set()
        self.kills = np.zeros(len(self.pool), dtype=np.int64)

    def add_class(self, grid, relabel=True):
        """`grid` and its relabeling class, less T; the number added. With
        `relabel` false, `grid` alone (a library grid: its relabelings come
        back from the check if they matter).

        A relabeling moves every line's digits the same way, so the pool
        lines carrying one digit multiset on `grid` hold or fail together:
        each multiset is tested once per relabeling, all relabelings at once
        in numpy, and each distinct failure pattern becomes one clause."""
        n = self.n
        grids, fails = class_killers(self.pool, grid, self.lines, relabel)
        added = 0
        for r in range(len(grids)):
            packed = grids[r].tobytes()
            if packed in self.seen:
                continue
            self.seen.add(packed)
            added += 1
            killers = fails[r]
            key = np.packbits(killers).tobytes()
            if not killers.any():
                self.empty = True
                self.unbreakable.append(
                    tuple(map(tuple, grids[r].reshape(n, n).tolist()))
                )
                continue
            if key in self.clauses:
                continue
            self.clauses.add(key)
            self.kills += killers
            self.solver.add_clause((np.flatnonzero(killers) + 1).tolist())
        return added

    def solve(self, strong=False):
        """The fewest pool lines killing every counterexample, or None when
        no set of the pool does. With `strong`, the solver's phases favour
        the lines killing the most known counterexamples, so ties tend to go
        to lines likely to kill the ones not found yet."""
        if self.empty:
            return None
        if strong:
            ranked = sorted(self.kills, reverse=True)
            bar = ranked[min(len(ranked) - 1, 4 * max(self.k, 1))] if ranked else 0
            self.solver.set_phases(
                [i + 1 if k > bar else -(i + 1) for i, k in enumerate(self.kills)]
            )
        while self.k < self.MAX_LINES:
            if self.solver.solve(assumptions=[-self.total.rhs[self.k]]):
                model = self.solver.get_model()
                return [self.pool[i] for i in range(len(self.pool)) if model[i] > 0]
            if not self.solver.solve():
                return None
            self.k += 1
        return None

    def forbid(self, chosen):
        self.solver.add_clause([-(self.pool.index(s) + 1) for s in chosen])


class Library:
    """Second grids shared by every process on one board, a JSONL file of
    `{"grid": [rows]}`: any grid of the board is a counterexample for every
    target it differs from, so each new target starts from all of them.
    Each line is written whole in one append, so processes can share it;
    a line that does not parse (one being written) is read next time."""

    def __init__(self, path, n, lines):
        self.path, self.n, self.lines = path, n, lines
        self.offset = 0
        self.have = set()
        path.touch()

    def pull(self):
        """The grids added since the last pull, each checked on the board."""
        new = []
        with self.path.open("rb") as f:
            f.seek(self.offset)
            for raw in f:
                if not raw.endswith(b"\n"):
                    break
                self.offset += len(raw)
                try:
                    rows = json.loads(raw)["grid"]
                except (ValueError, KeyError):
                    continue
                g = tuple(tuple(int(ch) for ch in row) for row in rows)
                if g not in self.have and not violations(g, self.lines):
                    self.have.add(g)
                    new.append(g)
        return new

    def push(self, grids):
        text = "".join(
            json.dumps({"grid": ["".join(map(str, r)) for r in g]}) + "\n"
            for g in grids
            if g not in self.have
        )
        if text:
            with self.path.open("a") as f:
                f.write(text)


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("board", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--targets", type=int, default=5)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--sizes", default="3,4,5")
    p.add_argument("--hits-per-target", type=int, default=3)
    p.add_argument("--seed-grids", type=Path, action="append", default=[])
    p.add_argument("--time-limit", type=float, default=1800.0)
    p.add_argument(
        "--witness",
        default="",
        help="digits, e.g. 5,6,7,8,9: draw targets where each pair of them has"
        " a three-cell pool line telling the two apart",
    )
    p.add_argument(
        "--coverage",
        action="store_true",
        help="draw targets where every free cell lies in a three-cell set that holds",
    )
    p.add_argument(
        "--sighted",
        default="",
        help="sizes, e.g. 3,4: draw targets by the sighted-draw loop"
        " (`SightedDraw`), its sight from sets of these sizes; --targets then"
        " counts targets that pass the screens, up to --max-draws draws",
    )
    p.add_argument("--max-draws", type=int, default=100000)
    p.add_argument(
        "--borders",
        choices=["none", "high", "all"],
        default="none",
        help="sighted draws: borders that must have a free cell in sight",
    )
    p.add_argument(
        "--overlap",
        choices=["none", "ends", "any"],
        default="none",
        help="when two new lines may share a cell (Cover)",
    )
    p.add_argument(
        "--strong",
        action="store_true",
        help="among the fewest lines, pick those killing most counterexamples",
    )
    p.add_argument(
        "--near",
        action="store_true",
        help="check solver prefers the target's digits: near counterexamples first",
    )
    p.add_argument(
        "--batch",
        type=int,
        default=10,
        help="second grids taken from the check per round, each forbidden",
    )
    p.add_argument(
        "--share-ends",
        action="store_true",
        help="let a new line end on an end cell of one of the board's lines",
    )
    p.add_argument(
        "--diagonal",
        default="",
        help="sizes, e.g. 3,4: new lines of these sizes may take diagonal"
        " steps and cross another line once, diagonally (Cover; sight too)",
    )
    p.add_argument(
        "--library",
        type=Path,
        help="JSONL of second grids shared by processes on this board: read at"
        " each new target, appended to with each batch",
    )
    a = p.parse_args(argv)
    n, lines = read_board(a.board)
    sizes = {int(v) for v in a.sizes.split(",")}
    shared = sorted({e for line in lines for e in ends(line)}) if a.share_ends else ()
    diag = {}
    if a.diagonal:
        diag = diagonal_paths(
            n,
            {c for line in lines for c in line},
            {int(v) for v in a.diagonal.split(",")},
            shared,
        )
    witness = None
    if a.witness:
        digits = [int(v) for v in a.witness.split(",")]
        triples = connected_sets(n, {c for line in lines for c in line}, {3}, shared)
        witness = (triples, list(itertools.combinations(digits, 2)))
    coverage = None
    if a.coverage:
        coverage = connected_sets(n, {c for line in lines for c in line}, {3}, shared)
    known = {}  # an ordered set of grids
    for path in a.seed_grids:
        for text in path.read_text().splitlines():
            rec = json.loads(text)
            for rows in [rec.get("grid"), *rec.get("cx", [])]:
                if rows is None:
                    continue
                g = tuple(tuple(int(ch) for ch in row) for row in rows)
                if not violations(g, lines):
                    known[g] = None
    library = Library(a.library, n, lines) if a.library else None
    out = a.out.open("a")

    cx = a.out.with_suffix(".counterexamples.jsonl").open("a")

    def dump(target, grids):
        """The target and the second grids its checks found, for offline
        experiments on why it has no cover."""
        rows = [["".join(map(str, r)) for r in g] for g in grids]
        cx.write(
            json.dumps({"grid": ["".join(map(str, r)) for r in target], "cx": rows})
            + "\n"
        )
        cx.flush()

    def log(rec):
        out.write(json.dumps(rec) + "\n")
        out.flush()
        print(json.dumps(rec)[:400], flush=True)

    rng = random.Random(a.seed)
    drawer = None
    if a.sighted:
        taken = {c for line in lines for c in line}
        sight_sizes = {int(v) for v in a.sighted.split(",")}
        sight_sets = connected_sets(n, taken, sight_sizes, shared) + [
            t for t in diag if len(t) in sight_sizes
        ]
        drawer = SightedDraw(n, lines, sight_sets, rng, a.borders)
    k, draws = 0, 0
    while k < a.targets and draws < a.max_draws:
        draws += 1
        seed = rng.randrange(1 << 30)
        t0 = time.monotonic()
        if drawer is not None:
            target = drawer.draw(time.monotonic() + a.time_limit)
            if target is False:
                log({"proof": "no grid passes the blocks", "draws": draws})
                break
        else:
            target = draw_target(
                n, lines, random.Random(seed), a.time_limit, witness, coverage
            )
        secs = round(time.monotonic() - t0, 1)
        if target is None:
            log({"target": k, "timeout": "drawing the target", "s": secs})
            k += drawer is None
            continue
        if drawer is not None:
            drawer.board.forbid(target)
        cover = Cover(n, lines, target, sizes, shared, a.overlap, diag)
        cover.add_class(target)
        if cover.solve() is None:
            log(
                {
                    "target": k,
                    "unseparable": "no pool lines break every swap of T's own digits",
                    "draw_s": secs,
                }
            )
            if drawer is not None:
                for g in cover.unbreakable:
                    drawer.block(g)
            k += drawer is None
            continue
        seen = {p for t in cover.pool for p in t}
        blind, settled = blind_second(n, lines, target, seen, a.time_limit)
        if blind is not None:
            log(
                {
                    "target": k,
                    "blind": "a second grid differs only where no pool line holds",
                    "cells": [
                        cell_name((r, c))
                        for r in range(n)
                        for c in range(n)
                        if blind[r][c] != target[r][c]
                    ],
                    "draw_s": secs,
                }
            )
            if drawer is not None:
                drawer.block(blind)
            else:
                k += 1
            continue
        if not settled:
            log({"target": k, "timeout": "the blind-spot screen"})
        if library is not None:
            known.update(dict.fromkeys(library.pull()))
        for g in known:
            cover.add_class(g, relabel=False)
        log(
            {
                "target": k,
                "seed": seed,
                "grid": ["".join(map(str, r)) for r in target],
                "pool": len(cover.pool),
                "counterexamples": len(cover.seen) - 1,
                "draw_s": secs,
            }
        )
        mine = []
        check_board = SatIsofill(n, lines)
        check_board.forbid(target)
        if a.near:
            check_board.solver.set_phases(
                [
                    v if target[p[0]][p[1]] == d else -v
                    for (p, d), v in check_board.x.items()
                ]
            )
        switches = {}
        hits, rnd = 0, 0
        while hits < a.hits_per_target:
            rnd += 1
            t0 = time.monotonic()
            chosen = cover.solve(a.strong)
            cover_s = round(time.monotonic() - t0, 1)
            if chosen is None:
                log(
                    {
                        "target": k,
                        "no cover": "no set of the pool rules out every counterexample",
                        "round": rnd,
                        "counterexamples": len(cover.seen) - 1,
                        "unbreakable": len(cover.unbreakable),
                    }
                )
                if drawer is not None:
                    for g in cover.unbreakable:
                        drawer.block(g)
                dump(target, mine)
                break
            t0 = time.monotonic()
            for line in chosen:
                if line not in switches:
                    switches[line] = check_board.pool.id(("switch", line))
                    check_board.add_line(line, switches[line])
            assume = [switches[s] for s in chosen]
            second = check_board.solve(time.monotonic() + a.time_limit, assume)
            batch = []
            while second and len(batch) < a.batch:
                # The cover makes every later choice kill `second`, so the
                # check solver may forbid it for good.
                batch.append(second)
                check_board.forbid(second)
                if len(batch) < a.batch:
                    more = check_board.solve(
                        time.monotonic() + a.time_limit / 10, assume
                    )
                    if not more:
                        break
                    second = more
            check = RuleCheck(
                "timeout"
                if second is None
                else "unique"
                if second is False
                else "not_unique",
                target,
                second or None,
            )
            csecs = round(time.monotonic() - t0, 1)
            names = [[cell_name(c) for c in s] for s in chosen]
            log(
                {
                    "target": k,
                    "round": rnd,
                    "lines": len(chosen),
                    "chosen": names,
                    "check": check.status,
                    "check_s": csecs,
                    "cover_s": cover_s,
                    "counterexamples": len(cover.seen) - 1,
                    "clauses": len(cover.clauses),
                }
            )
            if check.status == "not_unique":
                t1 = time.monotonic()
                for g in batch:
                    known[g] = None
                    mine.append(g)
                    cover.add_class(g)
                if library is not None:
                    library.push(batch)
                log(
                    {
                        "target": k,
                        "round": rnd,
                        "batch": len(batch),
                        "add_s": round(time.monotonic() - t1, 1),
                        "diffs": [
                            sum(
                                g[r][c] != target[r][c]
                                for r in range(n)
                                for c in range(n)
                            )
                            for g in batch
                        ],
                    }
                )
            elif check.status == "unique":
                hits += 1
                log(
                    {
                        "hit": True,
                        "target": k,
                        "lines": names,
                        "grid": ["".join(map(str, r)) for r in target],
                    }
                )
                cover.forbid(chosen)
            else:
                log({"target": k, "timeout": "the uniqueness check", "round": rnd})
                break
        k += 1
    out.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
