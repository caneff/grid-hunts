"""Fewest givens of plain U-Bahn when every given is 0 (2026-12-07).

Chris, 2026-12-07: "only 0 clues. what is the minimal amount, and dont give
blanks as clues". Plain 6x6 U-Bahn (no mirror rule), the four standard
numbers (turn, straight, branch, cross), every given a 0.

A puzzle is a set S of positions (line, kind), each given as 0. A master solve
picks a network N and at most K positions where N's number is 0. A check looks
for a second network with 0 at every chosen position. A second network N'
yields a cut that holds for every grid and every K: S must hold a position
where N''s number is not 0. So the cut bans every subset of N''s zero set at
once, and a master with no answer at K proves no unique zero-only puzzle has
K or fewer givens. The cuts are carried from one K to the next.

Both sides are `sat_check.SatMirror` with parity "none" (CaDiCaL, lazy
connectivity cuts).

    uv run zero_cegar.py --log zero-k.jsonl [--from K] [--to K] [--no-lame] [--max-zeros Z] [--with-blank]

`--no-lame` drops the border turn positions (turn 0 on row or column 1 or 6
only says the line is empty; Chris, 2026-12-06). `--max-zeros Z` allows at
most Z givens on one line (Chris's earlier wall ban, 2026-12-06). `--with-blank`
adds the blank number as a fifth kind, so blank=0 (a full line) may be given
(Chris, 2026-12-07).
"""

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cegar
import network
import sat_check
import sat_model
from pysat.card import CardEnc, EncType


def build(k, no_lame, cuts, max_zeros=None):
    master = sat_check.SatMirror(cegar.finder())
    n = master.n
    positions = [
        p
        for p in master.at
        if p[2] in master.finder.kinds
        and not (no_lame and p[2] == network.TURN and p[1] in (0, n - 1))
    ]
    pick = {p: master._var() for p in positions}
    for p, var in pick.items():
        master.solver.add_clause([-var, -master.at[p][1]])  # chosen -> count 0
    card = CardEnc.atmost(
        list(pick.values()), bound=k, vpool=master.pool, encoding=EncType.seqcounter
    )
    for c in card.clauses:
        master.solver.add_clause(c)
    if max_zeros is not None:
        for line in {p[:2] for p in pick}:
            on = [var for p, var in pick.items() if p[:2] == line]
            enc = CardEnc.atmost(
                on, bound=max_zeros, vpool=master.pool, encoding=EncType.seqcounter
            )
            for c in enc.clauses:
                master.solver.add_clause(c)
    for cut in cuts:
        master.solver.add_clause([pick[p] for p in cut if p in pick])
    return master, pick


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--from", dest="lo", type=int, default=1)
    ap.add_argument("--to", dest="hi", type=int, default=20)
    ap.add_argument("--no-lame", action="store_true")
    ap.add_argument("--max-zeros", type=int, help="at most this many givens a line")
    ap.add_argument(
        "--with-blank", action="store_true", help="a blank number of 0 may be given"
    )
    ap.add_argument("--minutes", type=float, default=60)
    a = ap.parse_args(argv)
    cegar.RULE.update(parity="none", nonzero="either", with_blank=a.with_blank)
    t0 = time.monotonic()
    deadline = t0 + 60 * a.minutes
    check = sat_check.SatMirror(cegar.finder())
    n = check.n
    cuts = []  # each: the positions where a found network is not 0
    name = network.KIND_NAMES

    def log(**line):
        line = {
            "with_blank": a.with_blank,
            "no_lame": a.no_lame,
            "max_zeros": a.max_zeros,
            "cuts": len(cuts),
            "seconds": round(time.monotonic() - t0, 1),
            **line,
        }
        with Path(a.log).open("a") as f:
            f.write(json.dumps(line) + "\n")
        print(json.dumps(line), flush=True)

    def nonzero(net):
        rows, cols = network.outside_numbers(net, n, n)
        return [
            (x, i, k)
            for x, nums in (("r", rows), ("c", cols))
            for i in range(n)
            for k in check.finder.kinds
            if nums[i][k] != 0
        ]

    for k in range(a.lo, a.hi + 1):
        master, pick = build(k, a.no_lame, cuts, a.max_zeros)
        rounds = 0
        while True:
            answer = master._solve([], deadline)
            if answer is None:
                return log(k=k, rounds=rounds, verdict="timeout")
            if answer is False:
                log(k=k, rounds=rounds, verdict="none")
                break
            true = {lit for lit in master.solver.get_model() if lit > 0}
            found = sat_model.edges_on(master.solver, master.edge)
            chosen = [p for p, var in pick.items() if var in true]
            assume = [lit for p in chosen for lit in check._exactly(check.at[p], 0)]
            sel = check._var()
            check.solver.add_clause(
                [-sel] + [-v if e in found else v for e, v in check.edge.items()]
            )
            second = check._solve([*assume, sel], deadline)
            other = sat_model.edges_on(check.solver, check.edge) if second else None
            check.solver.add_clause([-sel])
            rounds += 1
            if second is None:
                return log(k=k, rounds=rounds, verdict="timeout")
            if not second:
                return log(
                    k=k,
                    rounds=rounds,
                    verdict="found",
                    givens=[f"{x}{i + 1}:{name[kd]}=0" for x, i, kd in chosen],
                    drawing=network.drawing(found, n, n),
                )
            cut = nonzero(other)
            cuts.append(cut)
            master.solver.add_clause([pick[p] for p in cut if p in pick])
    return None


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
