"""Isofill uniqueness on PySAT with CaDiCaL and lazy cuts (#19).

The second engine against `examples/isofill/verify.py`'s CP-SAT flow in
`caneff/sudokumaker-custom-constraints`. Rule: an n x n board of the digits
lo .. lo + n - 1, each on exactly n orthogonally connected cells. The cut on
a split digit is true of every valid grid: a part smaller than n must reach
the rest through a neighbour.
"""

import lazy_search
from lazy_search import LazySearch, neighbours
from pysat.card import CardEnc


def _search(n, lo, givens):
    base = lazy_search.board(n, range(lo, lo + n), givens)
    var, cells, digits = base.var, base.cells, base.digits
    clauses = list(base.clauses)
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


def uniqueness(n, lo, givens, *, time_limit):
    """Whether exactly one grid matches `givens`. A timeout is never unique."""
    return lazy_search.uniqueness(_search(n, lo, givens), time_limit)


def grids(n, lo, givens, *, most, time_limit):
    """Up to `most` distinct grids matching `givens`, as tuples of row
    tuples. Raises TimeoutError when the limit ends the search first."""
    return lazy_search.grids(_search(n, lo, givens), most, time_limit)
