"""Sample zero patterns at a target count (Chris, 2026-12-14).

Two samplers, to compare hit rates before running either for long:

- `network`: the SAT model with exactly --k zeros and the pattern filter
  (at most --max-zeros zeros a line, no border line with turn 0, every kind
  somewhere) asks for a network under random edge phases; its zero set is
  then checked for exactly one network. Each draw also forces --fix random
  edges on or off, since phases alone return the same network again. Every sample has at least one
  network, so a miss means a second one.
- `pattern`: a uniformly random set of --k (line, kind) pairs that passes
  the pattern filter, checked the same way.

The extra clauses are all functions of the zero set, so any second network
with the same zeros satisfies them too and the uniqueness check is
unchanged. An asymmetric network is required, as in the hunt. Found
puzzles are logged in the hunt's record shape, for `pattern_search.py
--start` and `verify_links.py`.

    uv run sample.py --log runs/X.jsonl --mode network|pattern --k K [--minutes M]
"""

import argparse
import json
import random
import sys
import time
from pathlib import Path

from pattern_search import EVERY, TURN, Checker, N, label, pattern_ok

# isort: split
import network  # on the path once pattern_search is imported
from pysat.card import CardEnc, EncType
from zero_all import shape_symmetric, zeros_of


def constrain(sat, k, max_zeros):
    """Exactly k zeros and the pattern filter, as clauses."""
    add, pool = sat.solver.add_clause, sat.pool
    zero = {g: -sat.at[g][1] for g in EVERY}

    def atmost(lits, bound):
        enc = CardEnc.atmost(lits, bound=bound, vpool=pool, encoding=EncType.seqcounter)
        for c in enc.clauses:
            add(c)

    enc = CardEnc.equals(
        list(zero.values()), bound=k, vpool=pool, encoding=EncType.seqcounter
    )
    for c in enc.clauses:
        add(c)
    for x in "rc":
        for i in range(N):
            atmost([zero[x, i, kd] for kd in range(4)], max_zeros)
            if i in (0, N - 1):
                add([-zero[x, i, TURN]])
    for kd in range(4):
        add([-zero[x, i, kd] for x in "rc" for i in range(N)])


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--mode", choices=["network", "pattern"], required=True)
    ap.add_argument("--k", type=int, required=True)
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--check-seconds", type=float, default=10)
    ap.add_argument("--max-zeros", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--fix", type=int, default=8, help="random edges forced per draw")
    a = ap.parse_args(argv)

    rng = random.Random(a.seed)
    checker = Checker()
    sat = checker.sat
    if a.mode == "network":
        constrain(sat, a.k, a.max_zeros)
    counts = {"samples": 0, "unique": 0, "multi": 0, "none": 0, "timeout": 0}
    counts |= {"symmetric": 0, "repeat": 0}
    seen = set()
    started = time.monotonic()
    stop = started + 60 * a.minutes
    last = started

    def log(**line):
        line |= counts | {"mode": a.mode, "k": a.k}
        line["seconds"] = round(time.monotonic() - started, 1)
        with Path(a.log).open("a") as out:
            out.write(json.dumps(line) + "\n")

    while time.monotonic() < stop:
        if a.mode == "network":
            edges = list(sat.edge.values())
            sat.solver.set_phases([v if rng.random() < 0.5 else -v for v in edges])
            fixed = [v if rng.random() < 0.5 else -v for v in rng.sample(edges, a.fix)]
            got = sat._solve(fixed, time.monotonic() + a.check_seconds)
            if not got:
                counts["timeout" if got is None else "none"] += 1
                continue
            true = {lit for lit in sat.solver.get_model() if lit > 0}
            first = frozenset(e for e, v in sat.edge.items() if v in true)
            pattern = frozenset(zeros_of(first, N))
        else:
            pattern = frozenset(rng.sample(EVERY, a.k))
            if not pattern_ok(pattern, a.max_zeros):
                continue
        counts["samples"] += 1
        # Only network draws repeat often enough to track; remembering every
        # random pattern (18,000 a second) filled 4 GB in 3 minutes.
        if a.mode == "network":
            if pattern in seen:
                counts["repeat"] += 1
                continue
            seen.add(pattern)
        got = checker.unique(pattern, a.check_seconds)
        if isinstance(got, str):
            counts[got] += 1
        elif shape_symmetric(got, N):
            counts["symmetric"] += 1
        else:
            counts["unique"] += 1
            log(
                verdict="found",
                how=f"sample-{a.mode}",
                n=N,
                zeros=len(pattern),
                givens=label(pattern),
                drawing=network.drawing(got, N, N),
            )
        if time.monotonic() - last > 30:
            last = time.monotonic()
            log(verdict="running")
    log(verdict="done", distinct=len(seen))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
