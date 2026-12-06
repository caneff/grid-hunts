"""Every K-given puzzle of the differ mirror, screened by a network pool (2026-12-06).

The same question and answer as `pair_brute.py`, with far fewer SAT calls.
Most value sets are not unique, and proving that took a SAT check each. Here
a pool of networks under the rule (sampled with random edge assumptions, each
kept in its four images under the maps that keep the pairing, and grown by
every network a check finds) settles those first: a value set two pool
networks share is not unique, with no check. Only a value set that at most one
pool network holds goes to `sat_check.SatMirror`, so the result is exact.

The pool is one row of outside numbers per network (numpy, uint8). For each
position class, a group-by on the pool's numbers there counts the networks
per value set.

    uv run pool_brute.py OUT.jsonl --k K [--no-lame] [--no-blank]
        [--no-empty-line | --no-full-line] [--parity none] [--max-big M]
        [--max-zeros Z]
        [--sample N] [--start I] [--stop J]
"""

import argparse
import collections
import itertools
import json
import random
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cegar
import network
import pair_brute
import sat_check
import sat_model


def net_images(net, n):
    maps = (
        lambda r, c: (r, c),
        lambda r, c: (n - 1 - r, n - 1 - c),
        lambda r, c: (c, r),
        lambda r, c: (n - 1 - c, n - 1 - r),
    )
    return {frozenset(tuple(sorted((f(*a), f(*b)))) for a, b in net) for f in maps}


class Pool:
    """Outside numbers of known networks: a fixed array plus recent rows."""

    def __init__(self, n, positions):
        self.n, self.positions = n, positions
        self.seen = set()
        self.base = np.zeros((0, len(positions)), dtype=np.uint8)
        self.recent = []

    def add(self, net):
        """Add the network and its images; return the new rows."""
        new = []
        for image in net_images(net, self.n):
            if image not in self.seen:
                self.seen.add(image)
                rows, cols = network.outside_numbers(image, self.n, self.n)
                new.append(
                    [(rows if a == "r" else cols)[i][k] for a, i, k in self.positions]
                )
        self.recent += new
        if len(self.recent) >= 20000:
            self.merge()
        return new

    def merge(self):
        if self.recent:
            self.base = np.vstack([self.base, np.array(self.recent, dtype=np.uint8)])
            self.recent = []

    def __len__(self):
        return len(self.base) + len(self.recent)


def checked(check, givens, values, time_limit):
    """`SatMirror.check`, also returning the second network when there is one."""
    deadline = time.monotonic() + time_limit
    assume = [lit for g in givens for lit in check._exactly(check.at[g], values[g])]
    answer = check._solve(assume, deadline)
    if answer is None:
        return "timeout", None, None
    if not answer:
        return "infeasible", None, None
    found = sat_model.edges_on(check.solver, check.edge)
    sel = check._var()
    check.solver.add_clause(
        [-sel] + [-v if e in found else v for e, v in check.edge.items()]
    )
    answer = check._solve([*assume, sel], deadline)
    other = sat_model.edges_on(check.solver, check.edge) if answer else None
    check.solver.add_clause([-sel])
    status = {None: "timeout", False: "unique", True: "not_unique"}[answer]
    return status, found, other


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--k", type=int, required=True)
    ap.add_argument("--no-empty-line", action="store_true")
    ap.add_argument("--no-full-line", action="store_true")
    ap.add_argument("--no-lame", action="store_true")
    ap.add_argument("--no-blank", action="store_true")
    ap.add_argument(
        "--parity", default="differ", help='"none" for plain U-Bahn, no mirror'
    )
    ap.add_argument("--max-big", type=int, help="at most this many givens of 4 or more")
    ap.add_argument("--max-zeros", type=int, help="at most this many 0 givens a line")
    ap.add_argument("--sample", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--stop", type=int)
    ap.add_argument("--rebuild", type=int, default=5000)
    ap.add_argument("--time-limit", type=float, default=60)
    a = ap.parse_args(argv)
    cegar.RULE.update(parity=a.parity, nonzero="either", with_blank=not a.no_blank)
    finder = cegar.finder()
    rng = random.Random(a.seed)
    t0 = time.monotonic()
    state = {"check": sat_check.SatMirror(finder), "checks": 0}
    n = state["check"].n
    positions = [p for p in state["check"].at if p[2] in finder.kinds]
    index = {p: j for j, p in enumerate(positions)}
    seen = collections.Counter()
    name = network.KIND_NAMES

    def run(givens, values):
        if state["checks"] >= a.rebuild:
            state.update(check=sat_check.SatMirror(finder), checks=0)
        state["checks"] += 1
        return checked(state["check"], givens, values, a.time_limit)

    def allowed(p, v):
        if a.no_lame:
            border = p[1] in (0, n - 1)
            return v < n and not (border and p[2] == network.TURN and v == 0)
        if a.no_full_line:
            return v < n
        return not (a.no_empty_line and p[2] == network.BLANK and v == n)

    def write(line):
        with Path(a.out).open("a") as f:
            f.write(json.dumps(line) + "\n")
        print(json.dumps(line), flush=True)

    # The pool: random edge assumptions, so each solve lands somewhere new.
    pool = Pool(n, positions)
    check = state["check"]
    edges = list(check.edge)
    while len(pool) < a.sample:
        lits = [check.edge[e] * rng.choice((1, -1)) for e in rng.sample(edges, 8)]
        if check._solve(lits, time.monotonic() + a.time_limit):
            pool.add(sat_model.edges_on(check.solver, check.edge))
    pool.merge()
    write({"pool": len(pool), "seconds": round(time.monotonic() - t0, 1)})

    feasible = {}
    for p in positions:
        held = set(pool.base[:, index[p]].tolist())
        feasible[p] = [
            v
            for v in range(n + 1)
            if allowed(p, v) and (v in held or run([p], {p: v})[0] != "infeasible")
        ]
    pair_ok = {}

    def pairs_feasible(given):
        for (p, vp), (q, vq) in itertools.combinations(given, 2):
            key = (p, vp, q, vq)
            if key not in pair_ok:
                rows = pool.base[:, [index[p], index[q]]]
                if ((rows[:, 0] == vp) & (rows[:, 1] == vq)).any():
                    pair_ok[key] = True
                else:
                    status, found, other = run([p, q], {p: vp, q: vq})
                    seen["pair " + status] += 1
                    pair_ok[key] = status != "infeasible"
                    for net in (found, other):
                        if net:
                            pool.add(net)
            if not pair_ok[key]:
                return False
        return True

    classes = sorted(
        {pair_brute.canonical(ps, n) for ps in itertools.combinations(positions, a.k)}
    )
    weight = 7 ** np.arange(a.k, dtype=np.int64)
    for done, ps in enumerate(classes, 1):
        if done <= a.start:
            continue
        if a.stop is not None and done > a.stop:
            break
        pool.merge()
        cols = [index[p] for p in ps]
        keys = pool.base[:, cols].astype(np.int64) @ weight
        values, counts = np.unique(keys, return_counts=True)
        count = dict(zip(values.tolist(), counts.tolist(), strict=True))
        grid = np.array(list(itertools.product(*(feasible[p] for p in ps))))
        if a.max_big is not None and len(grid):
            grid = grid[(grid >= 4).sum(axis=1) <= a.max_big]
        if a.max_zeros is not None and len(grid):
            for line in {p[:2] for p in ps}:
                on = [j for j, p in enumerate(ps) if p[:2] == line]
                grid = grid[(grid[:, on] == 0).sum(axis=1) <= a.max_zeros]
        if len(grid) == 0:
            continue
        for row, key in zip(grid.tolist(), (grid @ weight).tolist(), strict=True):
            if count.get(key, 0) >= 2:
                seen["pool not_unique"] += 1
                continue
            given = list(zip(ps, row, strict=True))
            if a.k > 2 and not pairs_feasible(given):
                seen["pruned"] += 1
                continue
            status, found, other = run(list(ps), dict(given))
            seen[status] += 1
            for net in (found, other):
                if net:
                    for new in pool.add(net):
                        k2 = int(np.array([new[c] for c in cols]) @ weight)
                        count[k2] = count.get(k2, 0) + 1
            if status in ("unique", "timeout"):
                write(
                    {
                        "status": status,
                        "givens": [
                            f"{x}{i + 1}:{name[k]}={v}" for (x, i, k), v in given
                        ],
                        "drawing": network.drawing(found, n, n) if found else None,
                    }
                )
        if done % 500 == 0:
            write(
                {
                    "progress": done,
                    "of": len(classes),
                    "pool": len(pool),
                    "checks": dict(seen),
                    "seconds": round(time.monotonic() - t0, 1),
                }
            )
    write(
        {
            "summary": True,
            "k": a.k,
            "no_empty_line": a.no_empty_line,
            "no_full_line": a.no_full_line,
            "no_lame": a.no_lame,
            "no_blank": a.no_blank,
            "parity": a.parity,
            "max_big": a.max_big,
            "max_zeros": a.max_zeros,
            "start": a.start,
            "stop": a.stop,
            "classes": len(classes),
            "pool": len(pool),
            "checks": dict(seen),
            "seconds": round(time.monotonic() - t0, 1),
        }
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
