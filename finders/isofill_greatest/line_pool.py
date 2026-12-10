"""The pool of candidate lines and what is true of it: the line shapes, which
sets of them may be drawn together, and which of them fail on a grid or its
relabelings.
"""

import functools
import itertools
import sys
from pathlib import Path

import numpy as np
from pysat.card import CardEnc, EncType

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from board import connected, neighbours, walk

KING = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


def leaf_cells(shape):
    """The cells of `shape` with exactly one orthogonal neighbour in it: the
    ends of a pool line that is a cell set with no drawn order."""
    cells = set(shape)
    return {c for c in cells if sum(q in cells for q in neighbours(c)) == 1}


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
                    for q in neighbours((r, c)):
                        if q in free and q not in shape:
                            grown.add(shape | {q})
            layer = grown
        if size in sizes:
            found += [tuple(sorted(s)) for s in layer]
        if size + 1 in sizes:
            for e in shared:
                near = set(neighbours(e))
                found += [
                    (e, *walk(next(iter(s & near)), s))
                    for s in layer
                    if len(s & near) == 1
                ]
    return sorted(found, key=lambda s: (len(s), s))


def _segment(p, q):
    """A diagonal step p-q as (top-left cell of its 2x2, slope): slope 1 runs
    top-left to bottom-right, -1 the other diagonal. Two lines cross exactly
    where they hold the two slopes of one 2x2 (Chris, 2026-11-29: crossing
    only diagonally)."""
    (r1, c1), (_, c2) = sorted((p, q))
    return ((r1, min(c1, c2)), 1 if c2 > c1 else -1)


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
        if len(path) in sizes and segs and not connected(path):
            key = frozenset(path)
            fs = frozenset(segs)
            # Without a shared end, the same path walked from its other end
            # is skipped.
            if path[0] < path[-1] or path[0] in shared or path[-1] in shared:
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
    """A pool line's ends: a diagonal path's two ends, else its leaf cells."""
    return {line[0], line[-1]} if line in diag else leaf_cells(line)


def holds(values):
    """Whether a line carrying `values` has a greatest cell: the finder's own
    reading, kept apart from `rules.greatest`, which checks it."""
    top = sorted(values, reverse=True)
    return top[0] > top[1] + top[2]


def crossed_twice(lines):
    """The first of `lines` that other diagonals cross more than once, or
    None: a crossing is the two diagonals of one 2x2."""
    segs = [
        {
            _segment(p, q)
            for p, q in itertools.pairwise(line)
            if not connected(line) and p[0] != q[0] and p[1] != q[1]
        }
        for line in lines
    ]
    drawn_segs = set().union(*segs)
    for line, own in zip(lines, segs, strict=True):
        if sum((box, -slope) in drawn_segs for box, slope in own) > 1:
            return line
    return None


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


@functools.cache
def _arrangements(n, k):
    """Every ordered choice of k distinct values of 0..n-1, one per row, in
    `itertools.permutations` order."""
    return np.array(list(itertools.permutations(range(n), k)), dtype=np.int16)


def relabelings_array(grid, lines):
    """The relabelings of `grid` that `lines` allow, one per row: each
    permutation p of the digits, applied to every cell, under which every line
    still holds, the identity left out. It keeps the regions, so each is a
    valid isofill grid."""
    n = len(grid)
    on = sorted({grid[r][c] for line in lines for r, c in line})
    off = [d for d in range(n) if d not in on]
    images = _arrangements(n, len(on))
    where = {d: j for j, d in enumerate(on)}
    keep = np.ones(len(images), dtype=bool)
    for line in lines:
        # A line holds when its largest value beats the next two, cells with
        # equal digits counted as often as they appear.
        cols = [where[grid[r][c]] for r, c in line]
        values = np.sort(images[:, cols], axis=1)
        keep &= values[:, -1] > values[:, -2] + values[:, -3]
    images = images[keep]
    free = np.ones((len(images), n), dtype=bool)
    free[np.arange(len(images))[:, None], images] = False
    rest = np.nonzero(free)[1].reshape(len(images), len(off))
    tails = _arrangements(len(off), len(off))
    out = np.empty((len(images), len(tails), n), dtype=np.int16)
    out[:, :, on] = images[:, None, :]
    out[:, :, off] = rest[:, tails]
    out = out.reshape(-1, n)
    return out[(out != np.arange(n)).any(axis=1)]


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
