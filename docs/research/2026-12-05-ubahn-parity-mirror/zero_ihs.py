"""Fewest 0 givens of plain U-Bahn as an implicit hitting set (2026-12-07).

Unsound as written: it uses `zero_hunt.Hunt.cut` without `found` and the
rectangle seeds, which ban puzzles whose answer is the cut network (README,
"The cut was unsound"). Kept as the speed experiment only.

`zero_hunt.py` spends 93% of its time in the master, a SAT solve of "at most
K positions hitting every cut" (cProfile, 6x6 blank case through K=7: 71 of
77 s). Here the master is RC2 (MaxSAT): it returns a smallest set of
positions hitting every cut so far, and its cost is a lower bound for every
puzzle. The checks are `zero_hunt.Hunt`'s: build N under the conditions with
0 at those positions (a core cut when there is none), then look for a second
network (a cut in 8 images when there is one). The first set that passes
both is a puzzle of the fewest givens, proven: no set smaller than an
optimum of the cuts can pass.

`--pool N` samples N networks up front (random edge assumptions, as
`pool_brute.py` does) and cuts each, so the master starts from many cuts.

    uv run zero_ihs.py --n 6 --log LOG [--pool N] [zero_hunt.py's condition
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
from pysat.card import CardEnc, EncType
from pysat.examples.rc2 import RC2
from pysat.formula import WCNF


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--log", required=True)
    ap.add_argument("--no-lame", action="store_true")
    ap.add_argument("--max-zeros", type=int)
    ap.add_argument("--with-blank", action="store_true")
    ap.add_argument("--interesting", action="store_true")
    ap.add_argument("--branches", type=int, default=3)
    ap.add_argument("--pool", type=int, default=0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--minutes", type=float, default=60)
    a = ap.parse_args(argv)
    # zero_hunt.Hunt reads these; its own SAT master is replaced below.
    a.to, a.cuts = 1, None
    t0 = time.monotonic()
    deadline = t0 + 60 * a.minutes
    h = zero_hunt.Hunt(a)
    n, name = h.n, network.KIND_NAMES
    wcnf = WCNF()
    if a.max_zeros is not None:
        for line in {p[:2] for p in h.pick}:
            on = [v for p, v in h.pick.items() if p[:2] == line]
            for c in CardEnc.atmost(
                on, bound=a.max_zeros, vpool=h.pool, encoding=EncType.seqcounter
            ).clauses:
                wcnf.append(c)
    for v in h.pick.values():
        wcnf.append([-v], weight=1)
    h.master = RC2(wcnf, solver="cd19")
    h.seen = set()
    config = {k: v for k, v in vars(a).items() if k not in ("log", "minutes", "cuts")}
    phase = {"master": 0.0, "checks": 0.0}

    def log(**line):
        line = {
            **config,
            "cuts": len(h.seen),
            "seconds": round(time.monotonic() - t0, 1),
            "master_s": round(phase["master"], 1),
            "checks_s": round(phase["checks"], 1),
            **line,
        }
        with Path(a.log).open("a") as f:
            f.write(json.dumps(line) + "\n")
        print(json.dumps(line), flush=True)

    for net in zero_hunt.rectangle_loops(n):
        h.cut(net)
    rng = random.Random(a.seed)
    c = h.check
    edges = list(c.edge)
    sampled = 0
    while sampled < a.pool:
        lits = [c.edge[e] * rng.choice((1, -1)) for e in rng.sample(edges, 8)]
        if c._solve(lits, deadline):
            h.cut(sat_model.edges_on(c.solver, c.edge))
            sampled += 1
    log(event="seeded", sampled=sampled)

    rounds, bound = 0, -1
    while time.monotonic() < deadline:
        t = time.monotonic()
        model = h.master.compute()
        phase["master"] += time.monotonic() - t
        if model is None:
            return log(rounds=rounds, verdict="none")
        if h.master.cost > bound:
            bound = h.master.cost
            log(rounds=rounds, verdict="lower bound", k=bound)
        true = {lit for lit in model if lit > 0}
        chosen = [p for p, var in h.pick.items() if var in true]
        t = time.monotonic()
        built, found = h.build(chosen, deadline)
        if built:
            answer, other = h.second(found, chosen, deadline)
        phase["checks"] += time.monotonic() - t
        rounds += 1
        if built is None or (built and answer is None):
            break
        if not built:
            h.cut_core(found)
            continue
        if not answer:
            return log(
                rounds=rounds,
                verdict="found",
                k=len(chosen),
                givens=[f"{x}{i + 1}:{name[kd]}=0" for x, i, kd in chosen],
                drawing=network.drawing(found, n, n),
            )
        h.cut(other)
        if rounds % 2000 == 0:
            log(rounds=rounds, verdict="running", k=bound)
    return log(rounds=rounds, verdict="timeout", k=bound)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
