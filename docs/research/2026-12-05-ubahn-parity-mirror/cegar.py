"""The fewest givens over all grids, by counterexample cuts (2026-12-05).

A master solve picks a network N under the rule and at most K of the 60
outside-number positions; the givens are N's numbers there. A check looks for
a second network under the rule and those givens. When one turns up, N', the
master gets a clause that holds for every grid and every K: either N is N'
itself, or some chosen position's number in N differs from N''s. So a master
with no answer at K proves that no grid has a unique puzzle with K or fewer
givens; a check that finds no second network is a puzzle of that size.

Both sides are `sat_check.SatMirror` solvers (CaDiCaL, lazy connectivity
cuts). The selection literal d[p, v] stands for "p is chosen and N's number
at p is not v", one per position and value, shared by every cut.

    uv run cegar.py --k 4 --minutes 30 --log cegar-k4.jsonl

One JSON line per 500 rounds and one at the end: rounds, cuts, seconds, and
the verdict ("found" with the givens, "none" for a proof, "timeout").
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hunt  # puts finders/ubahn on the path
import network
import sat_check
from pysat.card import CardEnc, EncType

RULE = {"parity": "opposite", "nonzero": "both"}


def finder():
    """The puzzle's rule; `main` sets RULE from its flags."""
    return hunt.MirrorFinder(
        6, "diag", RULE["parity"], RULE.get("with_blank", True), 60, RULE["nonzero"]
    )


class Master(sat_check.SatMirror):
    def __init__(self, k, no_empty_line=False, no_full_line=False):
        super().__init__(finder())
        self.positions = list(self.at)
        self.pick = {p: self._var() for p in self.positions}
        if no_empty_line:
            # A blank number equal to the line's length (an empty line) is
            # never a given (Chris, 2026-12-05: "6 blanks given is too lame").
            for p in self.positions:
                if p[2] == network.BLANK:
                    self.solver.add_clause([-self.pick[p], -self.at[p][self.n]])
        if no_full_line:
            # No given is 6, of any kind (Chris, 2026-12-06: "6 anything too
            # lame as a given digit").
            for p in self.positions:
                self.solver.add_clause([-self.pick[p], -self.at[p][self.n]])
        card = CardEnc.atmost(
            list(self.pick.values()),
            bound=k,
            vpool=self.pool,
            encoding=EncType.seqcounter,
        )
        for c in card.clauses:
            self.solver.add_clause(c)
        self.differs = {}

    def _differs(self, p, v):
        """d -> p chosen and N's number at p is not v."""
        if (p, v) not in self.differs:
            d = self._var()
            s = self.at[p]
            self.solver.add_clause([-d, self.pick[p]])
            # not exactly v: not s[v] or s[v+1]
            clause = [-d]
            if v > 0:
                clause.append(-s[v])
            if v + 1 < len(s):
                clause.append(s[v + 1])
            self.solver.add_clause(clause)
            self.differs[p, v] = d
        return self.differs[p, v]

    def cut(self, other):
        """N is `other`, or a chosen number tells them apart."""
        n = self.n
        rows, cols = network.outside_numbers(other, n, n)
        value = {("r", i, k): rows[i][k] for i in range(n) for k in network.KINDS}
        value |= {("c", i, k): cols[i][k] for i in range(n) for k in network.KINDS}
        same = self._var()
        for e, var in self.edge.items():
            self.solver.add_clause([-same, var if e in other else -var])
        self.solver.add_clause(
            [same] + [self._differs(p, value[p]) for p in self.positions]
        )

    def propose(self, deadline):
        answer = self._solve([], deadline)
        if not answer:
            return answer, None, None
        true = {lit for lit in self.solver.get_model() if lit > 0}
        found = sat_check.sat_model.edges_on(self.solver, self.edge)
        chosen = [p for p, var in self.pick.items() if var in true]
        return True, found, chosen


def second(check, found, givens, values, deadline):
    """Another network under the rule and the givens, None if there is none,
    or "timeout"."""
    assume = [lit for g in givens for lit in check._exactly(check.at[g], values[g])]
    sel = check._var()
    check.solver.add_clause(
        [-sel] + [-v if e in found else v for e, v in check.edge.items()]
    )
    answer = check._solve([*assume, sel], deadline)
    other = sat_check.sat_model.edges_on(check.solver, check.edge) if answer else None
    check.solver.add_clause([-sel])
    return "timeout" if answer is None else other


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--minutes", type=float, default=30)
    p.add_argument("--log", required=True)
    p.add_argument("--parity", default="opposite")
    p.add_argument("--nonzero", default="both")
    p.add_argument("--no-empty-line", action="store_true")
    p.add_argument("--no-full-line", action="store_true")
    a = p.parse_args(argv)
    RULE.update(parity=a.parity, nonzero=a.nonzero)
    t0 = time.monotonic()
    deadline = t0 + 60 * a.minutes
    master, check = (
        Master(a.k, a.no_empty_line, a.no_full_line),
        sat_check.SatMirror(finder()),
    )
    n, rounds = master.n, 0

    def log(**line):
        line = {
            "k": a.k,
            **RULE,
            "no_empty_line": a.no_empty_line,
            "no_full_line": a.no_full_line,
            "rounds": rounds,
            "seconds": round(time.monotonic() - t0, 1),
            "master_cuts": master.cuts,
            **line,
        }
        with Path(a.log).open("a") as f:
            f.write(json.dumps(line) + "\n")
        print(json.dumps(line), flush=True)

    while True:
        answer, found, chosen = master.propose(deadline)
        if answer is None:
            return log(verdict="timeout")
        if answer is False:
            return log(verdict="none")
        rows, cols = network.outside_numbers(found, n, n)
        values = {p: (rows if p[0] == "r" else cols)[p[1]][p[2]] for p in chosen}
        other = second(check, found, chosen, values, deadline)
        rounds += 1
        if other == "timeout":
            return log(verdict="timeout")
        if other is None:
            name = network.KIND_NAMES
            return log(
                verdict="found",
                givens=[
                    f"{x}{i + 1}:{name[k]}={values[(x, i, k)]}" for x, i, k in chosen
                ],
                drawing=network.drawing(found, n, n),
            )
        master.cut(other)
        if rounds % 500 == 0:
            log(verdict="running")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
