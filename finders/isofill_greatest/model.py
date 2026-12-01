"""The isofill board with greatest lines as a CP-SAT model.

Isofill is exact digit counts plus one single-commodity flow per digit, the
model of sudokumaker-custom-constraints'
`examples/_shared/isofill_model.py`: the digit's first cell in reading order
is its root and sends n - 1 units, every other cell of the digit absorbs one,
and flow moves only between orthogonal neighbours that both hold the digit,
so a cut-off cell starves and a split region is infeasible. Pinning the root
to the first cell gives a grid one root per digit rather than one per cell.

A greatest line posts one literal per cell, exactly one true: under it, that
cell is at least one more than every pair of other cells on the line.

`check` is `sudoku_kit`'s five-status uniqueness (the board-question
driver's `unique_on`); `sample` is one solve steered by a random digit hint
per cell, the hunt's target. Neither reads a timeout as an answer.
"""

import itertools
import sys
from pathlib import Path
from typing import NamedTuple

from ortools.sat.python import cp_model
from sudoku_kit import cpsat

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "query"))

# isort: split
import query
from board import cell_name


class RuleCheck(NamedTuple):
    """One of `sudoku_kit.uniqueness`'s statuses (or `found` from `sample`),
    with its witness grids."""

    status: str
    first: tuple | None = None
    second: tuple | None = None


class IsofillModel:
    """An n x n isofill board, digits 0..n-1, with its greatest lines."""

    def __init__(self, n, lines=()):
        self.n = n
        self.model = m = cp_model.CpModel()
        cells = [(r, c) for r in range(n) for c in range(n)]
        self.holds, self.root = {}, {}
        self.x = x = {p: m.NewIntVar(0, n - 1, cell_name(p)) for p in cells}
        edges = [
            ((r, c), (r + dr, c + dc))
            for r, c in cells
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
            if 0 <= r + dr < n and 0 <= c + dc < n
        ]
        for d in range(n):
            holds = {p: m.NewBoolVar(f"h{d}_{cell_name(p)}") for p in cells}
            for p in cells:
                m.Add(x[p] == d).OnlyEnforceIf(holds[p])
                m.Add(x[p] != d).OnlyEnforceIf(holds[p].Not())
            m.Add(sum(holds.values()) == n)
            root, earlier = {}, None
            for p in cells:
                root[p] = m.NewBoolVar(f"root{d}_{cell_name(p)}")
                if earlier is None:
                    m.Add(root[p] == holds[p])
                    earlier = holds[p]
                    continue
                m.AddBoolAnd([holds[p], earlier.Not()]).OnlyEnforceIf(root[p])
                m.AddBoolOr([holds[p].Not(), earlier]).OnlyEnforceIf(root[p].Not())
                seen = m.NewBoolVar(f"seen{d}_{cell_name(p)}")
                m.AddMaxEquality(seen, [earlier, holds[p]])
                earlier = seen
            m.AddExactlyOne(root.values())
            self.holds[d], self.root[d] = holds, root
            flow = {e: m.NewIntVar(0, n - 1, f"f{d}_{e}") for e in edges}
            for (p, q), f in flow.items():
                m.Add(f <= (n - 1) * holds[p])
                m.Add(f <= (n - 1) * holds[q])
            for p in cells:
                inflow = sum(f for (_, q), f in flow.items() if q == p)
                outflow = sum(f for (q, _), f in flow.items() if q == p)
                m.Add(inflow - outflow == holds[p] - n * root[p])
        self.lines = []
        for line in lines:
            self.add_line(line)

    def strengthen(self, neighbour=False, crossing=False, perimeter=False, depth=False):
        """Redundant constraints every isofill grid keeps, each a
        deduction of sudokumaker-custom-constraints' IsofillComponent.js put
        as CP-SAT constraints; none removes a grid:

        - neighbour: a cell shares its digit with an orthogonal neighbour
          (a region of n > 1 cells is connected);
        - crossing: two regions never take the two diagonals of a 2x2;
        - perimeter: two regions never interleave round the border, so four
          border cells in cyclic order never read a, b, a, b;
        - depth: each cell but its digit's root has a neighbour of its digit
          one step nearer the root, at most n - 1 steps.
        """
        m, x, n, h = self.model, self.x, self.n, self.holds

        def nbrs(r, c):
            return [
                (r + dr, c + dc)
                for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
                if 0 <= r + dr < n and 0 <= c + dc < n
            ]

        if neighbour:
            for d in range(n):
                for p in x:
                    m.AddBoolOr([h[d][p].Not()] + [h[d][q] for q in nbrs(*p)])
        if crossing:
            for r in range(n - 1):
                for c in range(n - 1):
                    a, b, cc, dd = (r, c), (r, c + 1), (r + 1, c), (r + 1, c + 1)
                    for e in range(n):
                        for f in range(n):
                            if e != f:
                                m.AddBoolOr(
                                    [
                                        h[e][a].Not(),
                                        h[e][dd].Not(),
                                        h[f][b].Not(),
                                        h[f][cc].Not(),
                                    ]
                                )
        if perimeter:
            ring = [(0, c) for c in range(n)] + [(r, n - 1) for r in range(1, n)]
            ring += [(n - 1, c) for c in range(n - 2, -1, -1)]
            ring += [(r, 0) for r in range(n - 2, 0, -1)]
            same = {}
            for i in range(len(ring)):
                for j in range(i + 1, len(ring)):
                    b = m.NewBoolVar("")
                    m.Add(x[ring[i]] == x[ring[j]]).OnlyEnforceIf(b)
                    m.Add(x[ring[i]] != x[ring[j]]).OnlyEnforceIf(b.Not())
                    same[i, j] = b
            k = len(ring)
            for i in range(k):
                for j in range(i + 1, k):
                    for a in range(j + 1, k):
                        for b in range(a + 1, k):
                            m.AddBoolOr(
                                [same[i, a].Not(), same[j, b].Not(), same[i, j]]
                            )
        if depth:
            dist = {p: m.NewIntVar(0, n - 1, "") for p in x}
            for p in x:
                is_root = sum(self.root[d][p] for d in range(n))
                parents = []
                for q in nbrs(*p):
                    par = m.NewBoolVar("")
                    m.Add(x[q] == x[p]).OnlyEnforceIf(par)
                    m.Add(dist[q] == dist[p] - 1).OnlyEnforceIf(par)
                    parents.append(par)
                m.Add(sum(parents) >= 1 - is_root)
                for d in range(n):
                    m.Add(dist[p] == 0).OnlyEnforceIf(self.root[d][p])

    def add_line(self, line):
        """Post one greatest line, a tuple of (row, column) cells."""
        m, x = self.model, self.x
        tag = len(self.lines)
        great = {p: m.NewBoolVar(f"g{tag}_{cell_name(p)}") for p in line}
        m.AddExactlyOne(great.values())
        for p in line:
            others = [q for q in line if q != p]
            for a, b in itertools.combinations(others, 2):
                m.Add(x[p] >= x[a] + x[b] + 1).OnlyEnforceIf(great[p])
        self.lines.append(tuple(line))

    def variables(self):
        """The digits by cell name, as the board-question driver reads them."""
        return {cell_name(p): v for p, v in self.x.items()}

    def grid(self, solution):
        """A `{name: value}` solution as a tuple of rows."""
        n = self.n
        return tuple(
            tuple(solution[cell_name((r, c))] for c in range(n)) for r in range(n)
        )

    def _copy(self, hint):
        m = self.model.clone()
        m.ClearHints()
        x = {p: m.GetIntVarFromProtoIndex(v.Index()) for p, v in self.x.items()}
        if hint is not None:
            for (r, c), var in x.items():
                m.AddHint(var, hint[r][c])
        return m, x

    def check(self, time_limit=10.0, hint=None):
        """The five-status uniqueness of the grid, on one CP-SAT worker.
        `hint`, a grid, warm-starts both solves and changes no verdict."""
        m, x = self._copy(hint)
        status, solutions = query.unique_on(
            m, {cell_name(p): v for p, v in x.items()}, time_limit
        )
        return RuleCheck(status, *map(self.grid, solutions))

    def sample(self, rng, time_limit=10.0):
        """One grid steered by a random digit hint per cell, on one worker:
        `found` with the grid, `infeasible`, or `timeout`."""
        n = self.n
        m, x = self._copy(
            tuple(tuple(rng.randrange(n) for _ in range(n)) for _ in range(n))
        )
        solver = cpsat.solver(time_limit)
        # Presolve's symmetry breaking pins the grid whatever the hints say.
        solver.parameters.symmetry_level = 0
        status = solver.Solve(m)
        if status in cpsat.SOLVED:
            values = {cell_name(p): solver.Value(v) for p, v in x.items()}
            return RuleCheck("found", self.grid(values))
        if status == cp_model.INFEASIBLE:
            return RuleCheck("infeasible")
        if status == cpsat.UNKNOWN:
            return RuleCheck("timeout")
        raise ValueError(f"sampling got solver status {solver.StatusName(status)}")
