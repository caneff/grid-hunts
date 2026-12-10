"""The isofill board with greatest lines on PySAT with CaDiCaL, after the
U-Bahn finder's PySAT engines (`finders/ubahn/sat_model.py`). On Chris's
drawn 10x10 board a full uniqueness answer takes 5.2 s on one core, where
CP-SAT's flow model found no grid in 300 s (decision log,
`docs/research/2026-11-28-isofill-greatest-decision-log.md`).

Variables: `x[p, d]`, cell p holds digit d, exactly one per cell; and the
order encoding `o[p, v]`, cell p holds at least v (v = 1..n-1), channelled
from `x`. Each digit is on exactly n cells (a cardinality constraint).

A greatest line has one literal per cell, exactly one true; under it, the
cell is above the sum of every pair of other cells: for each pair (a, b) and
values va, vb, the cell is at least va + vb + 1 when a is at least va and b
at least vb, and no such pair reaches n - 1 or more.

Three redundant clause families, each kept by every isofill grid: a cell
shares its digit with an orthogonal neighbour; two regions never take the
two diagonals of a 2x2; and two cells n or more steps apart never share a
digit, since a region of n connected cells spans at most n - 1 steps.

Connectivity by a propagator in CaDiCaL (IPASIR-UP, PySAT's
`connect_propagator`), after U-Bahn's `_Watcher` (`finders/ubahn/hybrid_sat.py`).
It watches every `x` literal; on each `propagate`, for each digit whose
literals changed, `connectivity.c` grows a component from each cell set to
the digit through the cells not ruled out for it. A component short of n
cells, or two components that both hold set cells, is refused by a clause:
not that set cell (or not both), or some cell next to the component takes
the digit. The propagator forces no literals: forcing them was 2.6 times
slower over 12 boards. On those boards (10 grids each, one core) the run took
59.5 s in total, against 304.6 s for the distance encoding it replaced
(every cell of a digit within n - 1 steps of the digit's first cell) and
10.6 s for no connectivity at all. Both count every 4x4 and 5x5 grid,
2,808 and 480,720 (decision log, "A connectivity propagator on PySAT,
measured" and "The flood in C, forcing, and the interface cost").

Lazy cuts stay as a safety net: each full assignment is flood filled per
digit, and a component C of digit d short of n cells gets a cut, not all
of C is d or some cell next to C is d. With the propagator none fires.

`connectivity.c` is built with the system `gcc` on first import, or when it
is newer than the build, into the git-ignored `target/` beside this file
(`finders/hunt/c_library.py`). Boards up to 11x11 (cells as bits of a
128-bit mask).

The solver is incremental, so learned clauses stay for the next solve.
`check` is two solves on one solver, the first grid then that grid
forbidden; `second_to(target)` is one, when the target is already known.
"""

import ctypes
import itertools
import sys
import time
from pathlib import Path

from pysat.card import CardEnc, EncType
from pysat.engines import Propagator
from pysat.formula import IDPool
from pysat.solvers import Cadical195

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))

# isort: split
import c_library
from model import RuleCheck

MAX_N = 11
_WORD = (1 << 64) - 1


def _load():
    lib = c_library.load(HERE / "connectivity.c", HERE / "target" / "connectivity.so")
    lib.refuse.restype = ctypes.c_int
    lib.refuse.argtypes = [ctypes.c_int, *[ctypes.c_uint64] * 4]
    lib.refuse.argtypes.append(ctypes.POINTER(ctypes.c_uint64))
    return lib


_lib = _load()

# CaDiCaL takes no wall-clock limit through PySAT, so a solve runs in slices
# of this many conflicts with the clock read between them.
CONFLICTS_PER_SLICE = 2000


def _nbrs(n, r, c):
    return [
        (r + dr, c + dc)
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
        if 0 <= r + dr < n and 0 <= c + dc < n
    ]


class _Connectivity(Propagator):
    """Each digit's cells connected, n of them per component: see the module
    docstring. Per digit, two n*n-bit masks of the cells whose `x` literal
    is true and false; each decision level keeps the variables assigned on
    it, to clear on backtrack."""

    def __init__(self, n, x):
        super().__init__()
        self.n = n
        cells = n * n
        self.full = (1 << cells) - 1
        left = sum(1 << (r * n) for r in range(n))
        right = sum(1 << (r * n + n - 1) for r in range(n))
        self.not_left = self.full & ~left
        self.not_right = self.full & ~right
        self.lit = [[x[(i // n, i % n), d] for i in range(cells)] for d in range(n)]
        self.of = {v: (p[0] * n + p[1], d) for (p, d), v in x.items()}
        self.false = [0] * n
        self.true = [0] * n
        self.levels = [[]]
        self.fixed = set()
        self.dirty = set(range(n))
        self.pending = []
        self.out = (ctypes.c_uint64 * 4)()

    def on_assignment(self, lit, fixed=False):
        v = abs(lit)
        i, d = self.of[v]
        if lit > 0:
            self.true[d] |= 1 << i
        else:
            self.false[d] |= 1 << i
        if fixed:
            self.fixed.add(v)
        else:
            self.levels[-1].append(v)
        self.dirty.add(d)

    def on_new_level(self):
        self.levels.append([])

    def on_backtrack(self, to):
        while len(self.levels) > to + 1:
            for v in self.levels.pop():
                if v not in self.fixed:
                    i, d = self.of[v]
                    keep = ~(1 << i)
                    self.true[d] &= keep
                    self.false[d] &= keep
                    self.dirty.add(d)

    def _wall(self, comp, d):
        """The literals `x[q, d]` of the cells next to `comp`."""
        n = self.n
        around = (
            ((comp << 1) & self.not_left)
            | ((comp >> 1) & self.not_right)
            | ((comp << n) & self.full)
            | (comp >> n)
        ) & ~comp
        lit = self.lit[d]
        out = []
        while around:
            low = around & -around
            out.append(lit[low.bit_length() - 1])
            around ^= low
        return out

    def _refuse(self, d):
        sure = self.true[d]
        if not sure:
            return None
        open_ = self.full & ~self.false[d]
        o = self.out
        kind = _lib.refuse(
            self.n, open_ & _WORD, open_ >> 64, sure & _WORD, sure >> 64, o
        )
        if kind == 0:
            return None
        lit = self.lit[d]
        wall = self._wall(o[1] | (o[2] << 64), d)
        if kind == 1:
            return [-lit[o[0]], *wall]
        return [-lit[o[0]], -lit[o[3]], *wall]

    def propagate(self):
        for d in self.dirty:
            clause = self._refuse(d)
            if clause is not None:
                self.pending.append(clause)
        self.dirty.clear()
        return []

    def add_clause(self):
        return self.pending.pop() if self.pending else []

    def check_model(self, model):
        return True


class SatIsofill:
    def __init__(self, n, lines=(), domains=None):
        if n > MAX_N:
            raise ValueError(f"boards up to {MAX_N}x{MAX_N}, not {n}x{n}")
        self.n = n
        self.pool = pool = IDPool()
        self.cells = cells = [(r, c) for r in range(n) for c in range(n)]
        self.x = x = {(p, d): pool.id(("x", p, d)) for p in cells for d in range(n)}
        self.o = o = {(p, v): pool.id(("o", p, v)) for p in cells for v in range(1, n)}
        self.solver = Cadical195()
        self.cuts = 0
        add = self.solver.add_clause
        for p in cells:
            add([x[p, d] for d in range(n)])
            for d, e in itertools.combinations(range(n), 2):
                add([-x[p, d], -x[p, e]])
            for v in range(1, n):
                # o[p, v] <-> some digit >= v
                add([-o[p, v], *[x[p, d] for d in range(v, n)]])
                for d in range(v, n):
                    add([-x[p, d], o[p, v]])
            for d in range(n):
                add([-x[p, d], *[x[q, d] for q in _nbrs(n, *p)]])
        for d in range(n):
            card = CardEnc.equals(
                lits=[x[p, d] for p in cells],
                bound=n,
                vpool=pool,
                encoding=EncType.totalizer,
            )
            for cl in card.clauses:
                add(cl)
        for r in range(n - 1):
            for c in range(n - 1):
                a, b, cc, dd = (r, c), (r, c + 1), (r + 1, c), (r + 1, c + 1)
                for e in range(n):
                    for f in range(n):
                        if e != f:
                            add([-x[a, e], -x[dd, e], -x[b, f], -x[cc, f]])
        # A region of n connected cells spans at most n - 1 steps.
        for p, q in itertools.combinations(cells, 2):
            if abs(p[0] - q[0]) + abs(p[1] - q[1]) >= n:
                for d in range(n):
                    add([-x[p, d], -x[q, d]])
        self._connect(x)
        # `domains` ({cell: possible digits}, from `domains.py`): every other
        # digit of the cell is false. Every grid of the board keeps them.
        for p, possible in (domains or {}).items():
            for d in range(n):
                if d not in possible:
                    add([-x[p, d]])
        self.lines = []
        for line in lines:
            self.add_line(line)

    def _connect(self, x):
        """Connectivity in full: the propagator, watching every `x`."""
        self.connectivity = _Connectivity(self.n, x)
        self.solver.connect_propagator(self.connectivity)
        for v in x.values():
            self.solver.observe(v)

    def _at_least(self, p, v):
        """The literal `cell p >= v`, or None for v <= 0 (always true)."""
        return None if v <= 0 else self.o[p, v]

    def add_line(self, line, switch=None):
        """Put `line` on the board; with `switch`, a literal, only in solves
        that assume it true (`solve(..., assume=[switch])`)."""
        n = self.n
        guard = [] if switch is None else [-switch]

        def add(cl):
            self.solver.add_clause([*guard, *cl])

        g = {p: self.pool.id(("g", len(self.lines), p)) for p in line}
        for cl in CardEnc.equals(
            lits=list(g.values()), bound=1, vpool=self.pool, encoding=EncType.seqcounter
        ).clauses:
            add(cl)
        for p in line:
            others = [q for q in line if q != p]
            for a, b in itertools.combinations(others, 2):
                for va in range(n):
                    for vb in range(n):
                        body = [-g[p]]
                        for q, v in ((a, va), (b, vb)):
                            lit = self._at_least(q, v)
                            if lit is not None:
                                body.append(-lit)
                        need = va + vb + 1
                        if need <= n - 1:
                            add([*body, self.o[p, need]])
                        else:
                            add(body)
        self.lines.append(tuple(line))

    def grid(self, model):
        true = {lit for lit in model if lit > 0}
        n = self.n
        return tuple(
            tuple(
                next(d for d in range(n) if self.x[(r, c), d] in true) for c in range(n)
            )
            for r in range(n)
        )

    def _cut_clauses(self, grid):
        n, cuts = self.n, []
        for d in range(n):
            cells = {(r, c) for r in range(n) for c in range(n) if grid[r][c] == d}
            comps = []
            while cells:
                start = cells.pop()
                comp, todo = {start}, [start]
                while todo:
                    for q in _nbrs(n, *todo.pop()):
                        if q in cells:
                            cells.discard(q)
                            comp.add(q)
                            todo.append(q)
                comps.append(comp)
            if len(comps) == 1:
                continue
            for comp in comps:
                border = {q for p in comp for q in _nbrs(n, *p) if q not in comp}
                cuts.append(
                    [-self.x[p, d] for p in comp] + [self.x[q, d] for q in border]
                )
        return cuts

    def solve(self, deadline, assume=()):
        """The next connected grid, False when there is none (a proof), or
        None when the clock ran out first; under the literals `assume`."""
        while True:
            answer = None
            while time.monotonic() < deadline:
                self.solver.conf_budget(CONFLICTS_PER_SLICE)
                answer = self.solver.solve_limited(assumptions=list(assume))
                if answer is not None:
                    break
            if answer is None:
                return None
            if answer is False:
                return False
            grid = self.grid(self.solver.get_model())
            cuts = self._cut_clauses(grid)
            if not cuts:
                return grid
            self.cuts += len(cuts)
            for cl in cuts:
                self.solver.add_clause(cl)

    def forbid(self, grid):
        self.solver.add_clause(
            [
                -self.x[(r, c), v]
                for r, row in enumerate(grid)
                for c, v in enumerate(row)
            ]
        )

    def second_to(self, target, time_limit=10.0):
        """Whether `target`, a grid of the board, is its only grid: one solve
        with the target forbidden. `unique`, `not_unique` with the second
        grid, or `timeout`. Spends the solver: the target stays forbidden."""
        self.forbid(target)
        second = self.solve(time.monotonic() + time_limit)
        if second is None:
            return RuleCheck("timeout", target)
        if second is False:
            return RuleCheck("unique", target)
        return RuleCheck("not_unique", target, second)

    def check(self, time_limit=10.0):
        """The five-status uniqueness, as `model.IsofillModel.check` gives
        it, on this solver: it forbids the first grid it finds."""
        deadline = time.monotonic() + time_limit
        first = self.solve(deadline)
        if first is None:
            return RuleCheck("timeout")
        if first is False:
            return RuleCheck("infeasible")
        self.forbid(first)
        second = self.solve(deadline)
        if second is None:
            return RuleCheck("timeout", first)
        if second is False:
            return RuleCheck("unique", first)
        return RuleCheck("not_unique", first, second)
