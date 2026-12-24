"""counting shaded, all visible: search shaded cell shapes directly.

    uv run finders/counting_shaded/shapes.py --seconds 120 --seed 1 --out DIR

A shape fixes its givens: each shaded cell shows its shaded-neighbour count. So the
search needs no grid variables. A shape is admissible when its counts are
1-8, distinct within every row, column and box, the shaded cells form one
orthogonally connected region. An 8 is demanded only when REQUIRE_EIGHT. Each
admissible shape goes to a bitmask sudoku counter that stops at `cap`
solutions. The climb anneals: it toggles shaded cells, keeps a move that leaves the
shape admissible and does not raise the capped solution count, and sometimes
one that does; a count of 1 is a hit.
"""

import argparse
import json
import math
import random
import time
from pathlib import Path

from ortools.sat.python import cp_model

N = 9
CELLS = [(r, c) for r in range(N) for c in range(N)]
BOX = [(r // 3) * 3 + c // 3 for r, c in CELLS]
NEIGH = [
    [
        (r + a) * 9 + c + b
        for a in (-1, 0, 1)
        for b in (-1, 0, 1)
        if (a or b) and 0 <= r + a < N and 0 <= c + b < N
    ]
    for r, c in CELLS
]
PEERS = [
    {
        j
        for j in range(81)
        if j != i
        and (
            CELLS[i][0] == CELLS[j][0] or CELLS[i][1] == CELLS[j][1] or BOX[i] == BOX[j]
        )
    }
    for i in range(81)
]


ORTH = [
    [
        (r + a) * 9 + c + b
        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))
        if 0 <= r + a < N and 0 <= c + b < N
    ]
    for r, c in CELLS
]


def connected(shape):
    """One orthogonally connected shaded cell region?"""
    if not shape:
        return False
    start = next(iter(shape))
    seen, stack = {start}, [start]
    while stack:
        for j in ORTH[stack.pop()]:
            if j in shape and j not in seen:
                seen.add(j)
                stack.append(j)
    return len(seen) == len(shape)


def add_flow_connectivity(m, g, cap=81):
    """One root shaded cell supplies a unit of flow to every other shaded cell.

    `cap` is the largest possible shaded cell count. Sizing the flow domains to it
    rather than to 81 matters: `joint.py --maximize` proves no connected
    all-visible shape exceeds 26 shaded cells, so 0..81 arcs hand the solver three
    times the range it can ever use.
    """
    root = [m.new_bool_var(f"r{i}") for i in range(81)]
    m.add_exactly_one(root)
    arcs = {}
    for i in range(81):
        m.add_implication(root[i], g[i])
        for j in ORTH[i]:
            f = m.new_int_var(0, cap, f"f{i}_{j}")
            m.add(f <= cap * g[i])
            m.add(f <= cap * g[j])
            arcs[i, j] = f
    for i in range(81):
        supply = m.new_int_var(0, cap, f"s{i}")
        m.add(supply <= cap * root[i])
        m.add(
            sum(arcs[j, i] for j in ORTH[i]) + supply
            == sum(arcs[i, j] for j in ORTH[i]) + g[i]
        )


def givens(shape):
    """{cell: digit} for a shape (a set of cell indices), or None if it breaks a pin or
    is inadmissible.

    A pin is broken by a forced cell left out or a banned cell shaded (`pins`).
    Inadmissible covers: an isolated shaded cell, a repeated given in a house, and a
    shaded cell region that is not orthogonally connected."""
    if FORCE - shape or BAN & shape:
        return None
    if not connected(shape):
        return None
    out = {}
    for i in shape:
        n = sum(j in shape for j in NEIGH[i])
        if n == 0:
            return None
        out[i] = n
    for i, d in out.items():
        if any(out.get(j) == d for j in PEERS[i]):
            return None
    return out


def count_solutions(given, cap, varying=None, store=None):
    """Solutions of the sudoku with these givens, stopping at cap.

    If `varying` is a set, it receives the cells whose digit differs between
    the first solution found and any later one. If `store` is a list, it
    receives every solution found (81 digits)."""
    rows, cols, boxes = [0] * 9, [0] * 9, [0] * 9
    grid = [0] * 81
    for i, d in given.items():
        bit = 1 << d
        r, c = CELLS[i]
        if rows[r] & bit or cols[c] & bit or boxes[BOX[i]] & bit:
            return 0
        rows[r] |= bit
        cols[c] |= bit
        boxes[BOX[i]] |= bit
        grid[i] = d
    empty = [i for i in range(81) if not grid[i]]
    full = 0b1111111110
    found = 0
    first = None

    def search():
        nonlocal found, first
        best, best_opts, best_n = -1, 0, 10
        for i in empty:
            if grid[i]:
                continue
            r, c = CELLS[i]
            opts = full & ~(rows[r] | cols[c] | boxes[BOX[i]])
            n = bin(opts).count("1")
            if n < best_n:
                best, best_opts, best_n = i, opts, n
                if n <= 1:
                    break
        if best < 0:
            found += 1
            if store is not None:
                store.append(grid[:])
            if varying is not None:
                if first is None:
                    first = grid[:]
                else:
                    varying.update(i for i in empty if grid[i] != first[i])
            return found >= cap
        if best_n == 0:
            return False
        r, c, b = CELLS[best][0], CELLS[best][1], BOX[best]
        opts = best_opts
        while opts:
            bit = opts & -opts
            opts ^= bit
            rows[r] |= bit
            cols[c] |= bit
            boxes[b] |= bit
            grid[best] = bit.bit_length() - 1
            stop = search()
            rows[r] ^= bit
            cols[c] ^= bit
            boxes[b] ^= bit
            grid[best] = 0
            if stop:
                return True
        return False

    search()
    return found


REQUIRE_EIGHT = False  # set True to demand a shaded cell showing 8
FORCE = set()  # cell indices that must be shaded cells
BAN = set()  # cell indices that must not be shaded cells


def pins(force=(), ban=()):
    """Pin cells on (force) and off (ban), as row-major cell indices 0-80."""
    global FORCE, BAN
    FORCE, BAN = set(force), set(ban)


def eight_ok(given):
    """Admissible, and showing an 8 if REQUIRE_EIGHT."""
    return given is not None and (not REQUIRE_EIGHT or 8 in given.values())


def seed_shape(rng, min_shaded):
    """A random shape with a grid and an 8, from CP-SAT. Neither connectivity nor `pins` is posted, so `givens` may refuse it."""
    m = cp_model.CpModel()
    g = [m.new_bool_var(f"g{i}") for i in range(81)]
    x = [[m.new_bool_var(f"x{i}{d}") for d in range(9)] for i in range(81)]
    for i in range(81):
        m.add_exactly_one(x[i])
    for d in range(9):
        for k in range(9):
            m.add_exactly_one(x[k * 9 + c][d] for c in range(9))
            m.add_exactly_one(x[r * 9 + k][d] for r in range(9))
            m.add_exactly_one(x[i][d] for i in range(81) if BOX[i] == k)
    eight = []
    for i in range(81):
        digit = sum((d + 1) * x[i][d] for d in range(9))
        m.add(sum(g[j] for j in NEIGH[i]) == digit).only_enforce_if(g[i])
        e = m.new_bool_var(f"e{i}")
        m.add_implication(e, g[i])
        m.add_implication(e, x[i][7])
        eight.append(e)
    m.add_bool_or(eight)
    m.add(sum(g) >= min_shaded)
    for i in range(81):
        m.add_hint(x[i][rng.randrange(9)], 1)
    s = cp_model.CpSolver()
    s.parameters.num_workers = 1
    s.parameters.random_seed = rng.randrange(1 << 30)
    s.parameters.randomize_search = True
    s.parameters.max_time_in_seconds = 30
    assert s.solve(m) in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    return {i for i in range(81) if s.value(g[i])}


def climb(rng, deadline, cap, min_shaded):
    shape = seed_shape(rng, min_shaded)
    g = givens(shape)
    score = count_solutions(g, cap) if g else 0
    best = (score, shape, g)
    steps = 0
    temp = 0.1
    while time.monotonic() < deadline and score != 1:
        i = rng.randrange(81)
        move = {i}
        if rng.random() < 0.5:
            move.add(rng.choice(NEIGH[i]))
        trial = shape ^ move
        tg = givens(trial)
        steps += 1
        if not eight_ok(tg):
            continue
        ts = count_solutions(tg, cap)
        if ts == 0:
            continue
        worse = math.log(ts) - math.log(score)
        if worse <= 0 or rng.random() < math.exp(-worse / temp):
            shape, g, score = trial, tg, ts
            if score < best[0]:
                best = (score, shape, g)
        temp = max(0.01, temp * 0.9999)
    score, shape, g = best
    return shape, g, score, steps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--seconds", type=float, default=120)
    ap.add_argument("--climb-seconds", type=float, default=20)
    ap.add_argument("--cap", type=int, default=2000)
    ap.add_argument("--min-shaded", type=int, default=20)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.seed)
    t0 = time.monotonic()
    climbs = hits = 0
    while time.monotonic() - t0 < a.seconds:
        shape, g, score, steps = climb(
            rng,
            min(time.monotonic() + a.climb_seconds, t0 + a.seconds),
            a.cap,
            a.min_shaded,
        )
        climbs += 1
        rec = {
            "seed": a.seed,
            "climb": climbs,
            "shaded": len(shape),
            "solutions_capped": score,
            "steps": steps,
            "shape": sorted(shape),
            "givens": {str(k): v for k, v in (g or {}).items()},
        }
        if score == 1:
            hits += 1
            with (a.out / "hits.jsonl").open("a") as f:
                f.write(json.dumps(rec) + "\n")
        print(
            f"climb {climbs}: shaded cells={len(shape)} solutions={score}{'+' if score >= a.cap else ''} "
            f"steps={steps} t={time.monotonic() - t0:.0f}s",
            flush=True,
        )
    print(f"climbs={climbs} hits={hits}")


if __name__ == "__main__":
    main()
