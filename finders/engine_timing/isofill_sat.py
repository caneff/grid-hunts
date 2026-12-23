"""Isofill uniqueness on PySAT with CaDiCaL and lazy cuts (#19).

The second engine against `examples/isofill/verify.py`'s CP-SAT flow, one
flow network per digit, in `caneff/sudokumaker-custom-constraints`. Rule, as
there: an n x n board of the digits lo .. lo + n - 1, each digit on exactly
n cells, and the cells of each digit orthogonally connected.

One boolean per (cell, digit), one digit per cell, a cardinality constraint
per digit. Connectivity is not encoded: a full assignment is flood filled
per digit, and each part of a split digit gets the clause "these cells do
not all hold the digit unless a cell beside them does". It is true of every
valid grid, because a part smaller than n has to reach the rest of its
digit through a neighbour.
"""

from itertools import combinations, product

import lazy_search
from lazy_search import LazySearch, neighbours
from pysat.card import CardEnc


def _greatest_lines(base, lines):
    """Clauses for greatest lines, from the rule alone: one literal per cell of
    a line, exactly one true; a cell holding X with its literal true is above
    every pair of others, so no pair of others reaches X."""
    var, pool, digits = base.var, base.pool, base.digits
    clauses = []
    for k, line in enumerate(lines):
        great = {p: pool.id(("great", k, p)) for p in line}
        clauses.append(list(great.values()))
        clauses += [[-a, -b] for a, b in combinations(great.values(), 2)]
        for p in line:
            for a, b in combinations([q for q in line if q != p], 2):
                for x, y, z in product(digits, repeat=3):
                    if x <= y + z:
                        clauses.append(
                            [-great[p], -var[p, x], -var[a, y], -var[b, z]]
                        )
    return clauses


def _search(n, lo, givens, lines=()):
    base = lazy_search.board(n, range(lo, lo + n), givens)
    var, cells, digits = base.var, base.cells, base.digits
    clauses = list(base.clauses) + _greatest_lines(base, lines)
    for d in digits:
        clauses += CardEnc.equals(
            [var[p, d] for p in cells], bound=n, vpool=base.pool
        ).clauses

    def cuts_of(true):
        grid = base.grid_of(true)
        cuts, seen = [], set()
        for start in cells:
            if start in seen:
                continue
            d = grid[start[0]][start[1]]
            part, beside = {start}, set()
            stack = [start]
            while stack:
                for q in neighbours(n, stack.pop()):
                    if grid[q[0]][q[1]] != d:
                        beside.add(q)
                    elif q not in part:
                        part.add(q)
                        stack.append(q)
            seen |= part
            if len(part) < n:
                cuts.append([*(-var[q, d] for q in part), *(var[q, d] for q in beside)])
        return cuts

    return LazySearch(clauses, var.values(), cuts_of), base.grid_of


def uniqueness(n, lo, givens, *, time_limit, lines=()):
    """Whether exactly one grid matches `givens` and the greatest `lines`. A
    timeout is never unique."""
    return lazy_search.uniqueness(_search(n, lo, givens, lines), time_limit)


def grids(n, lo, givens, *, most, time_limit, lines=()):
    """Up to `most` distinct grids matching `givens`, as tuples of row
    tuples. Raises TimeoutError when the limit ends the search first."""
    return lazy_search.grids(_search(n, lo, givens, lines), most, time_limit)
