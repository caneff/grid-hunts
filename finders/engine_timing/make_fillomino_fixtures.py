"""Fillomino fixtures for the timing (#19): per seed, a minimal unique clue
set, and the same set with one clue dropped.

    uv run finders/engine_timing/make_fillomino_fixtures.py OUT_DIR \\
        [--seeds 3:14] [--side 9] [--limit 600] [--source CHECKOUT]

A seed draws a grid the way `examples/fillomino/generate.py`'s `sample` does:
four cells pinned to random digits, the first grid the solver gives, retried
while the grid is dull (`is_striped` is that file's). The clue set is then
the greedy minimal one: the cells go in a seeded shuffled order, and a clue
stays removed when exactly one grid still matches. The drop-one fixture takes
one clue out of the minimal set, so it has more than one grid. Both are made
with the PySAT engine and are claims until a timing run has CP-SAT agree.
"""

import argparse
import json
import random
import sys
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# isort: split
import fillomino_sat
import time_uniqueness

MAX_TRIES = 50
PINS = 4


def _grid(side, rng, is_striped, limit):
    cells = list(product(range(side), repeat=2))
    for _ in range(MAX_TRIES):
        pins = {p: rng.randint(1, side) for p in rng.sample(cells, PINS)}
        found = fillomino_sat.grids(side, side, pins, most=1, time_limit=limit)
        if found and not is_striped([list(row) for row in found[0]]):
            return [list(row) for row in found[0]]
    raise RuntimeError(f"no grid that is not dull in {MAX_TRIES} tries")


def make(side, seed, is_striped, limit):
    """A fixture document: the grid, its minimal unique `clues`. The digits
    run 1..side. Raises TimeoutError when a solve has no verdict in `limit`."""
    rng = random.Random(seed)
    grid = _grid(side, rng, is_striped, limit)
    order = list(product(range(side), repeat=2))
    rng.shuffle(order)
    kept = set(order)
    for cell in order:
        trial = {p: grid[p[0]][p[1]] for p in kept - {cell}}
        proof = fillomino_sat.uniqueness(side, side, trial, time_limit=limit)
        if proof.status == "timeout":
            raise TimeoutError(f"seed {seed}: no verdict stripping {cell}")
        if proof.status == "unique":
            kept.discard(cell)
    return {"grid": grid, "clues": sorted(map(list, kept)), "cap": side, "seed": seed}


def drop_one(doc, seed):
    """`doc` with one clue, chosen by `seed`, taken out."""
    clues = [list(c) for c in doc["clues"]]
    clues.remove(random.Random(seed).choice(clues))
    return {**doc, "clues": clues, "dropped": True}


def write(out_dir, side, seeds, is_striped, limit):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for seed in seeds:
        doc = make(side, seed, is_striped, limit)
        for name, body in (
            (f"fillomino-seed{seed:02d}", doc),
            (f"fillomino-seed{seed:02d}-drop1", drop_one(doc, seed)),
        ):
            (out_dir / f"{name}.json").write_text(json.dumps(body) + "\n")


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--seeds", default="3:14", help="first:last, both included")
    parser.add_argument("--side", type=int, default=9)
    parser.add_argument("--limit", type=float, default=600.0)
    parser.add_argument("--source", type=Path, default=time_uniqueness.default_source())
    args = parser.parse_args(argv)
    first, last = (int(n) for n in args.seeds.split(":"))
    generate = time_uniqueness.load_module(
        args.source, "sm_fillomino_generate", "examples/fillomino/generate.py"
    )
    write(
        args.out_dir,
        args.side,
        range(first, last + 1),
        generate.is_striped,
        args.limit,
    )


if __name__ == "__main__":
    main(sys.argv[1:])
