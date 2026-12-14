"""`pattern_search.py`'s down moves, made fast (Chris, 2026-12-14: "do all
those speedups").

The same question per candidate zero set (exactly one network with exactly
these zeros, on `pattern_search.Checker`), with three speedups:

- **Clash memory.** When a zero set has no network, the solver's core names
  the clue conditions that clash on their own ("r3 branch 0, r3 cross 0, c2
  straight >= 1"). The core is shrunk and kept; any later candidate that
  meets every condition of a kept core has no network either and is skipped
  without a solve.
- **Shards.** --shard i of --shards n searches from seeds i, i+n, ..., so n
  processes run on separate seeds.
- **Masks.** A zero set is a 64-bit int; the filter (at most --max-zeros
  zeros a line, no border line with turn 0, every kind somewhere) is applied
  while moves are built, and border turns are never added.

Moves drop d+1 zeros and add d, for d from --down-min to --down-swap. Down
candidates are not deduplicated (repeats across seeds are rare and a set of
them would not fit in memory). A puzzle found below the seeds' count is
logged; the shard then searches from it.

    uv run pattern_fast.py --log runs/X.jsonl --start LOG... --down-swap 3
        [--down-min 3] [--shard 0 --shards 4] [--minutes M]
"""

import argparse
import json
import sys
import time
from itertools import combinations, islice
from pathlib import Path

from pattern_search import EVERY, TURN, Checker, N, label

# isort: split
import network  # on the path once pattern_search is imported
from zero_all import shape_symmetric, zeros_of

BIT = {g: 1 << i for i, g in enumerate(EVERY)}
LINES = [sum(BIT[x, i, k] for k in range(4)) for x in "rc" for i in range(N)]
KINDS = [sum(BIT[x, i, k] for x in "rc" for i in range(N)) for k in range(4)]
BORDER_TURN = sum(BIT[x, i, TURN] for x in "rc" for i in (0, N - 1))


def mask_of(pattern):
    return sum(BIT[g] for g in pattern)


def pattern_of(mask):
    return frozenset(g for g in EVERY if mask & BIT[g])


def ok(mask, max_zeros):
    if mask & BORDER_TURN:
        return False
    if any((mask & km) == km for km in KINDS):
        return False
    return all((mask & lm).bit_count() <= max_zeros for lm in LINES)


def bits(mask):
    return [i for i in range(64) if mask >> i & 1]


def downs(mask, dmin, dmax, max_zeros):
    """Masks that drop d+1 zeros and add d, d in [dmin, dmax], filter-clean."""
    zs = bits(mask)
    free = [i for i in range(64) if not (mask >> i & 1) and not (BORDER_TURN >> i & 1)]
    for d in range(dmin, dmax + 1):
        for drops in combinations(zs, d + 1):
            base = mask & ~sum(1 << i for i in drops)
            for adds in combinations(free, d):
                m = base | sum(1 << i for i in adds)
                if ok(m, max_zeros):
                    yield m


class Clashes:
    """Shrunk cores of zero sets with no network, as (must-be-0, must-be-nonzero) masks."""

    def __init__(self, checker):
        self.cores = []
        self.skipped = 0
        self.rebind(checker)

    def rebind(self, checker):
        """Point at a fresh solver; the cores are masks and carry over."""
        sat = checker.sat
        self.sat = sat
        self.lit = [sat.at[g][1] for g in EVERY]  # true: at least 1
        self.index = {v: i for i, v in enumerate(self.lit)}

    def assume(self, mask):
        return [-v if mask >> i & 1 else v for i, v in enumerate(self.lit)]

    def known(self, mask):
        for z, nz in self.cores:
            if mask & z == z and not mask & nz:
                self.skipped += 1
                return True
        return False

    def learn(self, deadline):
        sat = self.sat
        core = list(sat.solver.get_core() or [])
        for lit in list(core):
            trial = [x for x in core if x != lit]
            if sat._solve(trial, deadline) is False:
                core = trial
        z = sum(1 << self.index[-x] for x in core if -x in self.index)
        nz = sum(1 << self.index[x] for x in core if x in self.index)
        self.cores.append((z, nz))
        self.cores.sort(key=lambda c: (c[0] | c[1]).bit_count())


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--start", nargs="+", required=True)
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--check-seconds", type=float, default=10)
    ap.add_argument("--max-zeros", type=int, default=2)
    ap.add_argument("--down-swap", type=int, default=3)
    ap.add_argument("--down-min", type=int, default=0)
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--no-clashes", action="store_true", help="a control")
    ap.add_argument(
        "--skip", type=int, default=0, help="moves of the first seed already handled"
    )
    ap.add_argument(
        "--fresh-every",
        type=int,
        default=5000,
        help="checks between fresh solvers (each check leaves a dead bar clause)",
    )
    a = ap.parse_args(argv)

    seeds = []
    for log in a.start:
        for raw in Path(log).read_text().splitlines():
            rec = json.loads(raw)
            if rec.get("verdict") == "found":
                m = mask_of(zeros_of(network.from_drawing(rec["drawing"]), N))
                if m not in seeds:
                    seeds.append(m)
    best = min(m.bit_count() for m in seeds)
    seeds = [m for m in seeds if m.bit_count() == best][a.shard :: a.shards]

    checker = Checker()
    clashes = Clashes(checker)
    counts = {"checks": 0, "none": 0, "multi": 0, "timeout": 0, "filtered": 0}
    started = time.monotonic()
    stop = started + 60 * a.minutes
    last = started

    def log(**line):
        line |= counts | {"skipped": clashes.skipped, "cores": len(clashes.cores)}
        line |= {
            "best": best,
            "shard": a.shard,
            "seconds": round(time.monotonic() - started, 1),
        }
        with Path(a.log).open("a") as out:
            out.write(json.dumps(line) + "\n")

    def test(mask):
        nonlocal checker
        pattern = pattern_of(mask)
        counts["checks"] += 1
        if counts["checks"] % a.fresh_every == 0:
            checker = Checker()
            clashes.rebind(checker)
        deadline = time.monotonic() + a.check_seconds
        got = checker.unique(pattern, a.check_seconds)
        if got == "none" and not a.no_clashes:
            clashes.learn(deadline)
        if isinstance(got, str):
            counts[got] += 1
            return None
        if shape_symmetric(got, N):
            counts["filtered"] += 1
            return None
        return got

    queue = list(seeds)
    skip = a.skip
    while queue:
        seed = queue.pop(0)
        log(verdict="seed", seed=label(pattern_of(seed)), skip=skip)
        handled = skip
        for m in islice(downs(seed, a.down_min, a.down_swap, a.max_zeros), skip, None):
            counts["handled"] = handled  # moves of this seed fully dealt with
            now = time.monotonic()
            if now > stop:
                return log(verdict="timeout") or 0
            if now - last > 60:
                last = now
                log(verdict="running")
            handled += 1
            if not a.no_clashes and clashes.known(m):
                continue
            net = test(m)
            if net:
                pattern = pattern_of(m)
                assert zeros_of(net, N) == set(pattern)
                best = len(pattern)
                log(
                    verdict="found",
                    how="down",
                    n=N,
                    k=best,
                    zeros=best,
                    givens=label(pattern),
                    drawing=network.drawing(net, N, N),
                )
                queue = [m]
                skip = 0
                break
        else:
            skip = 0
            log(verdict="seed-done")
    log(verdict="exhausted")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
