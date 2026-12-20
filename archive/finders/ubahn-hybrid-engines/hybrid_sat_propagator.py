"""The pysat-propagator engine's connectivity, as `hybrid_sat.py` held it
until the engine was retired (issue #245). Not imported by anything and not
run by the gate: `hybrid_sat.listing` connected `_Watcher` to CaDiCaL with

    solver.connect_propagator(watcher)
    for var in edge.values():
        solver.observe(var)

and counted `watcher.conflicts` (raised with some edge still undecided) and
`watcher.late` (raised on a full set of edges, which `lazy` finds as a cut).
"""

from pysat.engines import Propagator


class _Watcher(Propagator):
    def __init__(self, edge):
        super().__init__()
        self.ends = {var: e for e, var in edge.items()}
        self.on = {}
        # The variables assigned at each decision level. One the solver has
        # fixed is on no level and outlives every backtrack.
        self.levels = [[]]
        self.fixed = set()
        self.changed = False
        self.pending = []
        self.conflicts = self.late = 0

    def on_assignment(self, lit, fixed=False):
        var = abs(lit)
        self.on[var] = lit > 0
        if fixed:
            self.fixed.add(var)
        else:
            self.levels[-1].append(var)
        self.changed = True

    def on_new_level(self):
        self.levels.append([])

    def on_backtrack(self, to):
        while len(self.levels) > to + 1:
            for var in self.levels.pop():
                if var not in self.fixed:
                    self.on.pop(var, None)

    def propagate(self):
        if self.changed:
            self.changed = False
            clause = self._refusal()
            if clause:
                self.pending.append(clause)
                if len(self.on) < len(self.ends):
                    self.conflicts += 1
                else:
                    self.late += 1
        return []

    def add_clause(self):
        return self.pending.pop() if self.pending else []

    def _refusal(self):
        """A clause the current assignment breaks, or None when the edges
        that are on can still be joined. With the cells one of them reaches
        over edges not turned off, and another edge that is on outside those
        cells: if both are on, some edge leaving those cells is on. That
        holds for every network, whatever is assigned."""
        on = [var for var, is_on in self.on.items() if is_on]
        if len(on) < 2:
            return None
        beside = {}
        for var, (a, b) in self.ends.items():
            if self.on.get(var, True):
                beside.setdefault(a, []).append(b)
                beside.setdefault(b, []).append(a)
        reach, stack = set(), [self.ends[on[0]][0]]
        while stack:
            cell = stack.pop()
            if cell not in reach:
                reach.add(cell)
                stack += beside[cell]
        apart = next((var for var in on if self.ends[var][0] not in reach), None)
        if apart is None:
            return None
        leaving = [
            var for var, (a, b) in self.ends.items() if (a in reach) != (b in reach)
        ]
        return [-on[0], -apart, *leaving]
