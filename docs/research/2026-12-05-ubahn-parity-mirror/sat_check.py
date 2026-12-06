"""The parity mirror's uniqueness check on PySAT/CaDiCaL (2026-12-05).

One incremental solver holds the board's rules (`sat_model.network_rules`),
a unary counter per line and kind, and the parity mirror as clauses over the
counters. A check's givens are assumptions only, so one solver serves every
check and keeps what it learned. Connectivity is a lazy loop: solve, flood
fill the network, add `sat_model.cut_clauses` and solve again (the cuts hold
for every given set, so they stay). The second solve of a uniqueness check
forbids the first network behind a fresh selector literal, assumed only then.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hunt  # puts finders/ubahn on the path
import network
import sat_model
from pysat.solvers import Cadical195


def line_cells(n, axis, i):
    return [(i, c) for c in range(n)] if axis == "r" else [(r, i) for r in range(n)]


class SatMirror:
    def __init__(self, finder):
        self.finder = finder
        n = self.n = finder.n
        pool, self.edge, self.kind, clauses = sat_model.network_rules(n, n)
        self.pool = pool
        self.blank = {
            (r, c): self.kind[(r, c), network.BLANK] for r in range(n) for c in range(n)
        }
        self.solver = Cadical195(bootstrap_with=clauses)
        # at[axis, i, k][j]: the line holds at least j cells of kind k.
        self.at = {}
        for axis in "rc":
            for i in range(n):
                for k in network.KINDS:
                    xs = [self.kind[cell, k] for cell in line_cells(n, axis, i)]
                    self.at[axis, i, k] = self._counter(xs)
        self._mirror()
        self.cuts = 0

    def _var(self):
        return self.pool.id(("aux", len(self.pool.obj2id)))

    def _counter(self, xs):
        """Unary counter with full equivalence: s[j] <-> at least j of xs."""
        add = self.solver.add_clause
        true = self._var()
        add([true])
        prev = [true] + [-true] * len(xs)  # literals for 0 items seen
        for x in xs:
            cur = [true]
            for j in range(1, len(xs) + 1):
                s = self._var()
                a, b = prev[j], prev[j - 1]
                # s <-> a or (x and b)
                add([-a, s])
                add([-x, -b, s])
                add([-s, a, x])
                add([-s, a, b])
                cur.append(s)
            prev = cur
        return prev

    def _exactly(self, s, v):
        """Literals asserting the count is exactly v."""
        lits = [s[v]] if v > 0 else []
        if v + 1 < len(s):
            lits.append(-s[v + 1])
        return lits

    def _features(self, s):
        """(odd, nonzero) literals of a counter."""
        n = len(s) - 1
        odd = self._var()
        add = self.solver.add_clause
        # odd <-> some exact odd count: exact_j = s[j] and not s[j+1].
        exacts = []
        for j in range(1, n + 1, 2):
            e = self._var()
            add([-e, s[j]])
            if j + 1 <= n:
                add([-e, -s[j + 1]])
                add([e, -s[j], s[j + 1]])
            else:
                add([e, -s[j]])
            exacts.append(e)
        add([-odd, *exacts])
        for e in exacts:
            add([-e, odd])
        return odd, s[1]

    def _mirror(self):
        f = self.finder
        if f.parity == "none":
            return  # plain U-Bahn
        add = self.solver.add_clause
        for i in range(self.n):
            j = hunt.partner(i, self.n, f.pair)
            for k in f.kinds:
                pa, na = self._features(self.at["r", i, k])
                pb, nb = self._features(self.at["c", j, k])
                guard = {"all": [], "both": [-na, -nb]}
                if f.nonzero == "either":
                    # held unless both zero: guard is (na or nb); add via aux.
                    h = self._var()
                    add([-h, na, nb])
                    add([h, -na])
                    add([h, -nb])
                    g = [-h]
                else:
                    g = guard[f.nonzero]
                if f.parity == "differ":
                    sa, sb = self.at["r", i, k], self.at["c", j, k]
                    for v in range(len(sa)):
                        # not (a == v and b == v)
                        clause = list(g)
                        for s in (sa, sb):
                            if v > 0:
                                clause.append(-s[v])
                            if v + 1 < len(s):
                                clause.append(s[v + 1])
                        add(clause)
                elif f.parity == "opposite":
                    add([*g, pa, pb])
                    add([*g, -pa, -pb])
                else:
                    add([*g, -pa, pb])
                    add([*g, pa, -pb])

    def _solve(self, assumptions, deadline):
        """A connected network under the assumptions: True, False or None."""
        while True:
            while True:
                if time.monotonic() >= deadline:
                    return None
                self.solver.conf_budget(sat_model.CONFLICTS_PER_SLICE)
                answer = self.solver.solve_limited(assumptions=assumptions)
                if answer is not None:
                    break
            if not answer:
                return False
            on = sat_model.edges_on(self.solver, self.edge)
            cuts = sat_model.cut_clauses(self.edge, self.blank, on)
            if not cuts:
                return True
            self.cuts += len(cuts)
            for c in cuts:
                self.solver.add_clause(c)

    def check(self, givens, values, time_limit):
        """Uniqueness of the network under the rule and these givens:
        (status, network) as `model.network_uniqueness` returns them."""
        deadline = time.monotonic() + time_limit
        assume = [lit for g in givens for lit in self._exactly(self.at[g], values[g])]
        answer = self._solve(assume, deadline)
        if answer is None:
            return "timeout", None
        if not answer:
            return "infeasible", None
        found = sat_model.edges_on(self.solver, self.edge)
        sel = self._var()
        self.solver.add_clause(
            [-sel] + [-v if e in found else v for e, v in self.edge.items()]
        )
        answer = self._solve([*assume, sel], deadline)
        self.solver.add_clause([-sel])
        status = {None: "timeout", False: "unique", True: "not_unique"}[answer]
        return status, found
