"""Fillomino uniqueness on PySAT with CaDiCaL and lazy cuts (#19).

The second engine against `examples/fillomino/generate.py`'s CP-SAT flow in
`caneff/sudokumaker-custom-constraints`. Rule, as there: every orthogonally
connected blob of one digit has as many cells as that digit; the digits run
1..cap. One boolean per (cell, digit). The rule is not encoded whole: the
clauses carry what each cell can say about its four neighbours, and a full
assignment is read by flood fill, which adds one clause per blob that has
the wrong size:

- a blob bigger than its digit: some `digit + 1` cells of it cannot all hold
  the digit;
- a blob smaller than its digit: its cells do not all hold the digit unless
  a cell beside the blob holds it too.

Both clauses are true of every valid grid, so a cut never removes one.
"""

from itertools import combinations

import lazy_search
from lazy_search import LazySearch, neighbours


def _search(side, cap, givens):
    base = lazy_search.board(side, range(1, cap + 1), givens)
    var, cells, digits = base.var, base.cells, base.digits
    clauses = list(base.clauses)
    # What a cell of a region of d cells sees of its neighbours: at least one
    # shares its digit (d > 1), and at most d - 1 do.
    for p in cells:
        near = neighbours(side, p)
        for d in digits:
            if d > 1:
                clauses.append([-var[p, d], *(var[q, d] for q in near)])
            clauses += [
                [-var[p, d], *(-var[q, d] for q in subset)]
                for subset in combinations(near, d)
            ]

    def cuts_of(true):
        grid = base.grid_of(true)
        cuts, seen = [], set()
        for start in cells:
            if start in seen:
                continue
            d = grid[start[0]][start[1]]
            order, edge = [start], set()
            blob = {start}
            for cell in order:
                for q in neighbours(side, cell):
                    if grid[q[0]][q[1]] != d:
                        edge.add(q)
                    elif q not in blob:
                        blob.add(q)
                        order.append(q)
            seen |= blob
            if len(blob) > d:
                # `order` is breadth-first, so any prefix is connected.
                cuts.append([-var[q, d] for q in order[: d + 1]])
            elif len(blob) < d:
                cuts.append([*(-var[q, d] for q in blob), *(var[q, d] for q in edge)])
        return cuts

    return LazySearch(clauses, var.values(), cuts_of), base.grid_of


def uniqueness(side, cap, givens, *, time_limit):
    """Whether exactly one grid matches `givens`. A timeout is never unique."""
    return lazy_search.uniqueness(_search(side, cap, givens), time_limit)


def grids(side, cap, givens, *, most, time_limit):
    """Up to `most` distinct grids matching `givens`, as tuples of row
    tuples. Raises TimeoutError when the limit ends the search first."""
    return lazy_search.grids(_search(side, cap, givens), most, time_limit)
