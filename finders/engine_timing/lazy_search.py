"""A PySAT search whose connectivity is kept by lazy cuts (#19).

The shape `finders/ubahn/sat_model.py` uses for the U-Bahn network, with the
puzzle left to the caller: the caller gives the rules as clauses over one
variable per (cell, digit) and a `cuts_of` that reads a full assignment and
returns the clauses it breaks. CaDiCaL hands each full assignment to
`cuts_of`; a non-empty answer is added and the search goes on. Every grid
found is ruled out by one clause over those variables, and the cuts stay for
the next solve, so a uniqueness check runs both of its solves on one solver.

Also the setup the fillomino and isofill engines share: the cells and their
neighbours, one digit per cell, the givens, and the reading of a grid.
"""

import importlib.util
import sys
import time
from itertools import combinations, product
from pathlib import Path
from typing import NamedTuple

from pysat.formula import IDPool
from pysat.solvers import Cadical195

UBAHN = Path(__file__).resolve().parent.parent / "ubahn"
sys.path.insert(0, str(UBAHN))


def _load_ubahn_sat_model():
    """U-Bahn's `sat_model.py` under a name of its own: `isofill_greatest` has
    a `sat_model.py` too, and a caller that holds that one must not hand it
    to the import below."""
    spec = importlib.util.spec_from_file_location(
        "ubahn_sat_model", UBAHN / "sat_model.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_ubahn = _load_ubahn_sat_model()
LazyCuts, solve = _ubahn.LazyCuts, _ubahn.solve

ORTHOGONAL = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Proof(NamedTuple):
    """`status` is "unique", "not_unique", "infeasible" or "timeout"; `grid`
    is the first grid found, if any; `cuts` the cut clauses added (None for
    an engine that adds none)."""

    status: str
    grid: tuple | None
    cuts: int | None


def neighbours(size, cell):
    r, c = cell
    return [
        (r + dr, c + dc)
        for dr, dc in ORTHOGONAL
        if 0 <= r + dr < size and 0 <= c + dc < size
    ]


class Board(NamedTuple):
    """A `size` x `size` board of one digit per cell: the variable pool, the
    cells, the digits, `var[cell, digit]`, the clauses that give each cell
    one digit and fix the givens, and the reader of a grid."""

    pool: IDPool
    cells: list
    digits: range
    var: dict
    clauses: list

    def grid_of(self, true):
        """The grid whose cells hold the digit whose variable is in `true`."""
        size = int(len(self.cells) ** 0.5)
        return tuple(
            tuple(
                next(d for d in self.digits if self.var[(r, c), d] in true)
                for c in range(size)
            )
            for r in range(size)
        )


def board(size, digits, givens):
    """The shared clauses of a one-digit-per-cell board. Raises ValueError
    for a given outside `digits`."""
    pool = IDPool()
    cells = list(product(range(size), repeat=2))
    var = {(p, d): pool.id((p, d)) for p in cells for d in digits}
    clauses = []
    for p in cells:
        clauses.append([var[p, d] for d in digits])
        clauses += [[-var[p, a], -var[p, b]] for a, b in combinations(digits, 2)]
    for p, d in givens.items():
        if d not in digits:
            raise ValueError(
                f"given {p} = {d} is outside the digits {digits[0]}..{digits[-1]}"
            )
        clauses.append([var[p, d]])
    return Board(pool, cells, digits, var, clauses)


class LazySearch:
    """Grids that meet `clauses` and pass `cuts_of`, one at a time.

    `cell_vars` is every variable a grid is made of; two grids are the same
    when the same ones are true. `next` returns the frozenset of those that
    are true, None when no further grid exists, and raises TimeoutError at
    the deadline, so a clock that ran out is never read as "no further
    grid".
    """

    def __init__(self, clauses, cell_vars, cuts_of):
        self.cell_vars = list(cell_vars)
        self._solver = Cadical195(bootstrap_with=clauses)
        self._cuts = LazyCuts(cuts_of)
        self._solver.connect_propagator(self._cuts)
        for var in self.cell_vars:
            self._solver.observe(var)

    def close(self):
        self._solver.delete()

    @property
    def cuts(self):
        return self._cuts.cuts

    def next(self, deadline):
        answer = solve(self._solver, deadline)
        if answer is None:
            raise TimeoutError("the time limit ran out before a verdict")
        if not answer:
            return None
        true = {lit for lit in self._solver.get_model() if lit > 0}
        found = frozenset(var for var in self.cell_vars if var in true)
        self._solver.add_clause(
            [-var if var in found else var for var in self.cell_vars]
        )
        return found


def uniqueness(problem, time_limit):
    """Whether exactly one grid exists for `problem`, a `(search, grid_of)`
    pair. A timeout is never unique."""
    search, grid_of = problem
    deadline = time.monotonic() + time_limit
    try:
        first = search.next(deadline)
        if first is None:
            return Proof("infeasible", None, search.cuts)
        grid = grid_of(first)
        second = search.next(deadline)
        return Proof("unique" if second is None else "not_unique", grid, search.cuts)
    except TimeoutError:
        return Proof("timeout", None, search.cuts)
    finally:
        search.close()


def grids(problem, most, time_limit):
    """Up to `most` distinct grids of `problem`, as tuples of row tuples.
    Raises TimeoutError when the limit ends the search first."""
    search, grid_of = problem
    deadline = time.monotonic() + time_limit
    found = []
    try:
        while len(found) < most:
            one = search.next(deadline)
            if one is None:
                break
            found.append(grid_of(one))
    finally:
        search.close()
    return found
