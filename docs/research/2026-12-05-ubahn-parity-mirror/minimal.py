"""Drop-one minimal givens for each grid of a parity mirror hunt (2026-12-05).

The parity mirror is a rule of the puzzle: every uniqueness check holds it.
A given is one outside number, (axis, line, kind) with its value read off the
grid, blank numbers included (Chris, 2026-12-05). Start from all of them,
try to drop each in a seeded order, and keep a given whose drop leaves a
second network or times out. The final set is re-proved on the tree
encoding. One JSON line per grid to OUT, appended as each grid finishes.

    uv run minimal.py HUNT_DIR OUT.jsonl [--order-seed S] [--timeout T]
"""

import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hunt  # puts finders/ubahn on the path
import model
import network


def lines(n, axis, i):
    return [(i, c) for c in range(n)] if axis == "r" else [(r, i) for r in range(n)]


def check(finder, givens, values, connectivity, timeout):
    n = finder.n
    built = model.build(n, n, connectivity)
    finder.constrain(built)
    for g in givens:
        axis, i, k = g
        built.m.add(sum(built.kind[cell, k] for cell in lines(n, axis, i)) == values[g])
    status, found = model.network_uniqueness(built, time_limit=timeout, workers=1)
    return status, found


def minimise(finder, found, rng, timeout):
    n = finder.n
    rows, cols = network.outside_numbers(found, n, n)
    values = {("r", i, k): rows[i][k] for i in range(n) for k in network.KINDS}
    values |= {("c", i, k): cols[i][k] for i in range(n) for k in network.KINDS}
    givens = list(values)
    t0 = time.time()
    status, other = check(finder, givens, values, "flow", timeout)
    if status != "unique" or other != found:
        return {"full_set": status, "seconds": round(time.time() - t0, 1)}
    order = givens[:]
    rng.shuffle(order)
    kept_on_timeout, checks = [], 1
    for g in order:
        trial = [x for x in givens if x != g]
        status, _ = check(finder, trial, values, "flow", timeout)
        checks += 1
        if status == "unique":
            givens = trial
        elif status == "timeout":
            kept_on_timeout.append(g)
    reproof, other = check(finder, givens, values, "tree", timeout)
    name = network.KIND_NAMES
    return {
        "full_set": "unique",
        "count": len(givens),
        "givens": [f"{a}{i + 1}:{name[k]}={values[(a, i, k)]}" for a, i, k in givens],
        "kept_on_timeout": [f"{a}{i + 1}:{name[k]}" for a, i, k in kept_on_timeout],
        "tree_reproof": reproof if other in (None, found) else "other network",
        "checks": checks,
        "seconds": round(time.time() - t0, 1),
    }


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("hunt_dir")
    p.add_argument("out")
    p.add_argument("--order-seed", type=int, default=0)
    p.add_argument("--timeout", type=float, default=60.0)
    a = p.parse_args(argv)
    run = json.loads((Path(a.hunt_dir) / "run.json").read_text())
    cfg = run.get("config", run)
    finder = hunt.MirrorFinder(
        cfg["rows"],
        cfg["pair"],
        cfg["parity"],
        cfg["with_blank"],
        a.timeout,
        cfg.get("nonzero", "all"),
    )
    with (Path(a.hunt_dir) / "examples.jsonl").open() as f:
        records = [json.loads(line) for line in f]
    for idx, rec in enumerate(records):
        cand = finder.candidate_from_record(rec)
        res = minimise(finder, cand.network, random.Random(a.order_seed), a.timeout)
        line = {"example": idx, "order_seed": a.order_seed, **res}
        with Path(a.out).open("a") as f:
            f.write(json.dumps(line) + "\n")
        print(json.dumps({k: line[k] for k in line if k != "givens"}), flush=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
