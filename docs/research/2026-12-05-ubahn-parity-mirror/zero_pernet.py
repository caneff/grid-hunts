"""Fewest 0 givens for each of many sampled networks (2026-12-07).

The global minimum (`zero_cegar.py`, `zero_hunt.py`, `zero_ihs.py`) slows
past 6x6: its master, a hitting set over every cut, takes over 90% of the
time. Here the network N is fixed first: sampled under the conditions
(`zero_hunt.Hunt`'s shape solver, random edge assumptions, one per symmetry
class), then a master picks at most K of N's own 0 positions, raising K from
1, and each second network found adds its cut. The first K with no second
network is N's fewest, proven for N; a K whose master has no answer means
no set of N's 0s of that size works. A network whose fullest allowed set is
not unique has no puzzle and is logged as such.

    uv run zero_pernet.py --n 7 --log LOG --count C [zero_hunt.py's condition
        flags: --with-blank --no-lame --max-zeros Z --interesting --branches B]
"""

import argparse
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / "finders" / "ubahn"))
import network
import sat_model
import zero_hunt
from pysat.card import CardEnc, EncType, ITotalizer
from pysat.formula import IDPool
from pysat.solvers import Cadical195


def shape_symmetric(net, n):
    """True when N, moved to the top-left corner, equals one of its 7 other
    images moved there too: a symmetric shape off the board's centre counts."""

    def corner(edges):
        r0 = min(r for e in edges for r, _ in e)
        c0 = min(c for e in edges for _, c in e)
        return frozenset(
            tuple(sorted((r - r0, c - c0) for r, c in e)) for e in edges
        )

    images = [
        frozenset(tuple(sorted((f(*a), f(*b)))) for a, b in net)
        for f in zero_hunt.cell_maps(n)
    ]
    base = corner(images[0])
    return any(corner(image) == base for image in images[1:])


def fewest(h, net, deadline):
    """N's fewest 0 givens: (k, chosen), (None, "no puzzle") or (None, "timeout")."""
    zeros = [p for p in h.positions if p not in h.nonzero(net)]
    pool = IDPool()
    pick = {p: pool.id(p) for p in zeros}
    m = Cadical195()
    if h.a.max_zeros is not None:
        for line in {p[:2] for p in pick}:
            on = [v for p, v in pick.items() if p[:2] == line]
            for c in CardEnc.atmost(
                on, bound=h.a.max_zeros, vpool=pool, encoding=EncType.seqcounter
            ).clauses:
                m.add_clause(c)
    top = pool.top
    tot = ITotalizer(lits=list(pick.values()), ubound=len(pick), top_id=top)
    pool.occupy(top + 1, tot.top_id)
    for c in tot.cnf.clauses:
        m.add_clause(c)
    for p in h.forced:
        m.add_clause([pick[p]])
    for k in range(1, len(pick) + 1):
        bound = [-tot.rhs[k]] if k < len(tot.rhs) else []
        while True:
            if time.monotonic() >= deadline:
                return None, "timeout"
            if not m.solve(assumptions=bound):
                break  # no set of size k: try k + 1
            true = {lit for lit in m.get_model() if lit > 0}
            chosen = [p for p, v in pick.items() if v in true]
            answer, other = h.second(net, chosen, deadline)
            if answer is None:
                return None, "timeout"
            if not answer:
                return k, chosen
            for image in zero_hunt.images(other, h.n):
                if image != frozenset(net):  # an image of M can be N itself
                    m.add_clause([pick[p] for p in h.nonzero(image) if p in pick])
    return None, "no puzzle"


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=7)
    ap.add_argument("--log", required=True)
    ap.add_argument("--count", type=int, default=50)
    ap.add_argument("--no-lame", action="store_true")
    ap.add_argument("--max-zeros", type=int)
    ap.add_argument("--with-blank", action="store_true")
    ap.add_argument("--interesting", action="store_true")
    ap.add_argument("--branches", type=int, default=3)
    ap.add_argument("--cross-branch", action="store_true")
    ap.add_argument("--turn-free-rows", action="store_true")
    ap.add_argument("--min-cols", type=int, help="N touches at least this many columns")
    ap.add_argument(
        "--asymmetric",
        action="store_true",
        help="skip N whose shape equals any image of itself, wherever it sits",
    )
    ap.add_argument(
        "--rect-cuts",
        action="store_true",
        help="N must be 0 at a givable position of every rectangle loop's nonzero set",
    )
    ap.add_argument(
        "--learn",
        action="store_true",
        help="cut the sampler with each network that beats N's fullest set",
    )
    ap.add_argument("--edges", type=int, default=12, help="random edge assumptions")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument(
        "--max-cells",
        type=int,
        help="sample only networks using at most this many cells",
    )
    ap.add_argument("--per-net-seconds", type=float, default=120)
    ap.add_argument("--minutes", type=float, default=30)
    a = ap.parse_args(argv)
    a.to, a.cuts = 1, None
    t0 = time.monotonic()
    deadline = t0 + 60 * a.minutes
    h = zero_hunt.Hunt(a)
    n, name = h.n, network.KIND_NAMES
    config = {
        k: v for k, v in vars(a).items() if k not in ("log", "minutes", "cuts", "to")
    }
    rng = random.Random(a.seed)
    s = h.shape
    if a.max_cells is not None:
        cells = [(r, c) for r in range(n) for c in range(n)]
        for c in CardEnc.atleast(
            [s.kind[cell, network.BLANK] for cell in cells],
            bound=n * n - a.max_cells,
            vpool=s.pool,
            encoding=EncType.seqcounter,
        ).clauses:
            s.solver.add_clause(c)
    if a.min_cols is not None:
        touched = []
        for c in range(n):
            t = s._var()
            s.solver.add_clause([-t] + [-s.kind[(r, c), network.BLANK] for r in range(n)])
            touched.append(t)
        for c in CardEnc.atleast(
            touched, bound=a.min_cols, vpool=s.pool, encoding=EncType.seqcounter
        ).clauses:
            s.solver.add_clause(c)
    if a.rect_cuts:
        # Necessary for a puzzle: a rectangle loop R is a second network for
        # every set of 0 givens inside N's zero set unless N is 0 at some
        # givable position where R is not.
        for rect in zero_hunt.rectangle_loops(n):
            s.solver.add_clause(
                [-s.at[p][1] for p in h.nonzero(rect) if p in h.pick]
            )
    edges = list(s.edge)
    seen, tried, learned = set(), 0, 0
    while tried < a.count and time.monotonic() < deadline:
        lits = [s.edge[e] * rng.choice((1, -1)) for e in rng.sample(edges, a.edges)]
        if not s._solve(lits, deadline):
            continue
        net = sat_model.edges_on(s.solver, s.edge)
        key = min(sorted(image) for image in zero_hunt.images(net, n))
        if tuple(key) in seen:
            continue
        seen.add(tuple(key))
        if a.asymmetric and shape_symmetric(net, n):
            continue  # N's shape is its own image under some symmetry
        if a.learn:
            # The fullest allowed set: if a second network M has 0 there too,
            # N has no puzzle, and neither has any N' that is 0 at no givable
            # position where M is not: cut that, in M's 8 images.
            full = [p for p in h.positions if p not in h.nonzero(net)]
            answer, other = h.second(net, full, deadline)
            if answer:
                learned += 1
                for image in zero_hunt.images(other, n):
                    s.solver.add_clause(
                        [-s.at[p][1] for p in h.nonzero(image) if p in h.pick]
                    )
                continue
        tried += 1
        t = time.monotonic()
        k, chosen = fewest(h, net, min(deadline, t + a.per_net_seconds))
        line = {
            **config,
            "net": tried,
            "learned": learned,
            "seconds": round(time.monotonic() - t, 1),
            "k": k,
            "verdict": "found" if k else chosen,
            "used_cells": sum(
                1 for row in network.drawing(net, n, n) for ch in row if ch != " "
            ),
            "givens": [f"{x}{i + 1}:{name[kd]}=0" for x, i, kd in chosen]
            if k
            else None,
            "drawing": network.drawing(net, n, n),
        }
        with Path(a.log).open("a") as f:
            f.write(json.dumps(line) + "\n")
        print(
            json.dumps(
                {x: line[x] for x in ("net", "k", "verdict", "seconds", "used_cells")}
            ),
            flush=True,
        )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
