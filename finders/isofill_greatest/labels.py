"""The digit-label half of an isofill board's uniqueness: which relabelings
of a grid's regions its greatest lines allow, and the fewest new lines that
rule every one out.

    uv run finders/isofill_greatest/labels.py BOARD GRIDS.jsonl [--max-size K]
        [--time-limit S]

A relabeling is a permutation p of the digits 0..n-1 applied to every cell.
It keeps the regions, so it is a valid isofill grid; it is a second solution
exactly when every greatest line still holds on it. A region that touches no
line can swap digits with any other such region, so a board is unique only
when its lines leave the target the identity alone. That check is plain
Python, no solver: the region shapes are the solver's half (`model.py`).

`relabelings(grid, lines)` lists the non-identity permutations the lines
keep. It assigns the digits that appear on a line first, keeping only the
assignments every line survives, then lays the remaining values over the
off-line digits in every order, since no line reads those.

`candidates(grid, taken, sizes)` is every orthogonally connected set of
cells (a line, branches allowed) of a size in `sizes`, none of them in
`taken`, that holds on `grid`.

`fewest_lines(grid, lines, sizes, time_limit)` is the smallest set of
candidates, pairwise disjoint, such that every relabeling the board's lines
allow breaks at least one of them: a hitting set, one CP-SAT solve, proven
smallest when the status is OPTIMAL.

GRIDS.jsonl holds one `{"grid": [row strings]}` per line (what
`enumerate_grids.py` writes); the command reports, per grid, the relabelings
the board allows and the fewest lines that rule them out, with one such set.
"""

import argparse
import functools
import itertools
import json
import sys
from pathlib import Path

import numpy as np
from ortools.sat.python import cp_model

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from board import cell_name, read_board
from rules import greatest


@functools.cache
def _arrangements(n, k):
    """Every ordered choice of k distinct values of 0..n-1, one per row, in
    `itertools.permutations` order."""
    return np.array(list(itertools.permutations(range(n), k)), dtype=np.int16)


def relabelings_array(grid, lines):
    """`relabelings` as an array, one permutation per row, same order."""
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


def relabelings(grid, lines):
    return [tuple(p) for p in relabelings_array(grid, lines).tolist()]


def candidates(grid, taken, sizes):
    n = len(grid)
    free = {(r, c) for r in range(n) for c in range(n)} - set(taken)
    biggest = max(sizes)
    seen = set()
    layer = {frozenset([p]) for p in free}
    for size in range(2, biggest + 1):
        grown = set()
        for shape in layer:
            for r, c in shape:
                for q in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                    if q in free and q not in shape:
                        grown.add(shape | {q})
        layer = grown
        if size in sizes:
            seen |= layer
    return sorted(
        (tuple(sorted(s)) for s in seen if greatest(grid, sorted(s)) is not None),
        key=lambda s: (len(s), s),
    )


def fewest_lines(grid, lines, sizes, time_limit=60.0):
    """`(status, relabelings, chosen)`: the relabelings the board allows and
    the smallest set of new lines that breaks every one; `chosen` is None
    when the status is neither OPTIMAL nor FEASIBLE."""
    perms = relabelings(grid, lines)
    if not perms:
        return "OPTIMAL", perms, []
    taken = {c for line in lines for c in line}
    cands = candidates(grid, taken, sizes)
    m = cp_model.CpModel()
    use = [m.NewBoolVar(f"use{i}") for i in range(len(cands))]
    for p in perms:
        killers = [
            use[i]
            for i, line in enumerate(cands)
            if greatest([[p[v] for v in row] for row in grid], line) is None
        ]
        if not killers:
            return "INFEASIBLE", perms, None
        m.AddBoolOr(killers)
    on_cell = {}
    for i, line in enumerate(cands):
        for cell in line:
            on_cell.setdefault(cell, []).append(use[i])
    for users in on_cell.values():
        m.AddAtMostOne(users)
    m.Minimize(sum(use))
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = time_limit
    s.parameters.num_workers = 1
    status = s.Solve(m)
    name = s.StatusName(status)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return name, perms, None
    return name, perms, [cands[i] for i, u in enumerate(use) if s.Value(u)]


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("board", type=Path)
    p.add_argument("grids", type=Path)
    p.add_argument("--max-size", type=int, default=5)
    p.add_argument("--time-limit", type=float, default=60.0)
    a = p.parse_args(argv)
    _, lines = read_board(a.board)
    sizes = set(range(3, a.max_size + 1))
    for k, text in enumerate(a.grids.read_text().splitlines(), 1):
        rec = json.loads(text)
        if "grid" not in rec:
            continue
        grid = [[int(ch) for ch in row] for row in rec["grid"]]
        status, perms, chosen = fewest_lines(grid, lines, sizes, a.time_limit)
        out = {"grid": k, "relabelings": len(perms), "status": status}
        if chosen is not None:
            out["lines"] = len(chosen)
            out["chosen"] = [[cell_name(c) for c in line] for line in chosen]
        print(json.dumps(out), flush=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
