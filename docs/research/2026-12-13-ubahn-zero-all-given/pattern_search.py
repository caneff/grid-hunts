"""Search over zero patterns instead of networks (Chris, 2026-12-14).

A puzzle here is its zero set: the (line, kind) pairs whose number is 0,
every other number at least 1. Neighbouring puzzles share most of their
zeros (the 19s near Null-Bahn #0 move 1 or 2), so this edits the zero set
directly and asks one question per candidate: does exactly one network have
exactly these zeros? That is a PySAT solve, a bar and a second solve, on
the parity mirror's `SatMirror` (as `verify_links.py` checks), with no
master loop.

From each puzzle at the best count it tries the next count down (drop one
zero, or more under --down-swap), then walks the plateau (drop one, add one,
or more under --plateau-swap) and
queues every puzzle it finds there. Patterns are deduplicated under the 8
board symmetries. The filter is the hunt's: at most --max-zeros zeros a
line, no border line with turn 0, every kind somewhere, and an asymmetric
network.

    uv run pattern_search.py --log runs/X.jsonl --start LOG... [--minutes M]
        [--check-seconds S] [--time-only N]

`--time-only N` times N plateau checks from the first seed and stops.
"""

import argparse
import json
import random
import sys
import time
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "2026-12-05-ubahn-parity-mirror"))
# isort: split
import hunt  # puts finders/ubahn on the path
import network
from sat_check import SatMirror
from zero_all import NAMES, pattern_images, shape_symmetric, zeros_of

N = 8
TURN = NAMES.index("turn")
EVERY = [(x, i, k) for x in "rc" for i in range(N) for k in range(4)]


def canon(pattern):
    return min(tuple(sorted(p)) for p in pattern_images(pattern, N))


def pattern_ok(pattern, max_zeros):
    for x in "rc":
        for i in range(N):
            if sum((x, i, k) in pattern for k in range(4)) > max_zeros:
                return False
            if i in (0, N - 1) and (x, i, TURN) in pattern:
                return False
    return all(
        any((x, i, k) not in pattern for x in "rc" for i in range(N)) for k in range(4)
    )


class Checker:
    def __init__(self):
        self.sat = SatMirror(hunt.MirrorFinder(N, "diag", "none", False, 60))

    def unique(self, pattern, seconds):
        """The one network with exactly these zeros, or 'none', 'multi', 'timeout'."""
        sat = self.sat
        assume = [-sat.at[g][1] if g in pattern else sat.at[g][1] for g in EVERY]
        deadline = time.monotonic() + seconds
        first = sat._solve(assume, deadline)
        if first is None:
            return "timeout"
        if not first:
            return "none"
        net = network_on(sat)
        sel = sat._var()
        sat.solver.add_clause(
            [-sel] + [-v if e in net else v for e, v in sat.edge.items()]
        )
        second = sat._solve([*assume, sel], deadline)
        sat.solver.add_clause([-sel])
        if second is None:
            return "timeout"
        return "multi" if second else net


def network_on(sat):
    true = {lit for lit in sat.solver.get_model() if lit > 0}
    return frozenset(e for e, v in sat.edge.items() if v in true)


def moves(p, drop_extra, swaps):
    """Patterns that drop d + drop_extra zeros and add d, for d up to swaps."""
    zs, ws = sorted(p), [w for w in EVERY if w not in p]
    for d in range(swaps + 1):
        for drops in combinations(zs, d + drop_extra):
            for adds in combinations(ws, d):
                if drops or adds:
                    yield (p - set(drops)) | set(adds)


def label(pattern):
    return sorted(f"{x}{i + 1}:{NAMES[k]}=0" for x, i, k in pattern)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--start", nargs="+", required=True)
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--check-seconds", type=float, default=10)
    ap.add_argument("--max-zeros", type=int, default=2)
    ap.add_argument("--time-only", type=int)
    ap.add_argument(
        "--down-swap", type=int, default=1, help="drop d+1 add d, d up to this"
    )
    ap.add_argument(
        "--plateau-swap", type=int, default=1, help="drop p add p, p up to this"
    )
    a = ap.parse_args(argv)

    seeds = []
    for log in a.start:
        for raw in Path(log).read_text().splitlines():
            rec = json.loads(raw)
            if rec.get("verdict") == "found":
                seeds.append(
                    frozenset(zeros_of(network.from_drawing(rec["drawing"]), N))
                )
    best = min(map(len, seeds))
    seeds = [s for s in seeds if len(s) == best]

    stop = time.monotonic() + 60 * a.minutes
    counts = {"checks": 0, "none": 0, "multi": 0, "timeout": 0, "filtered": 0}
    checker = Checker()
    started = time.monotonic()

    def log(**line):
        line.update(counts, best=best, seconds=round(time.monotonic() - started, 1))
        with Path(a.log).open("a") as out:
            out.write(json.dumps(line) + "\n")
        return line

    def test(pattern):
        """The network if this pattern is a puzzle that passes the filter."""
        nonlocal checker
        counts["checks"] += 1
        if counts["checks"] % 5000 == 0:  # each check leaves a dead bar clause
            checker = Checker()
        got = checker.unique(pattern, a.check_seconds)
        if isinstance(got, str):
            counts[got] += 1
            return None
        if shape_symmetric(got, N):
            counts["filtered"] += 1
            return None
        return got

    def found(pattern, net, how):
        assert zeros_of(net, N) == set(pattern)
        log(
            verdict="found",
            how=how,
            n=N,
            k=len(pattern),
            zeros=len(pattern),
            givens=label(pattern),
            drawing=network.drawing(net, N, N),
        )

    if a.time_only:
        p = seeds[0]
        trial = list(moves(p, 0, 1))
        random.Random(0).shuffle(trial)
        t = time.monotonic()
        for q in trial[: a.time_only]:
            if pattern_ok(q, a.max_zeros):
                test(q)
        log(
            verdict="timed",
            per_check=round((time.monotonic() - t) / counts["checks"], 3),
        )
        return 0

    seen = {canon(s) for s in seeds}
    queue = list(seeds)
    level = list(seeds)  # every known puzzle at the best count
    while queue:
        if time.monotonic() > stop:
            return log(verdict="timeout") and 0
        p = queue.pop(0)
        lowered = None
        for q in moves(p, 1, a.down_swap):
            if time.monotonic() > stop:
                return log(verdict="timeout") and 0
            c = canon(q)
            if c in seen or not pattern_ok(q, a.max_zeros):
                continue
            seen.add(c)
            net = test(q)
            if net:
                found(q, net, "down")
                lowered = q
                break
        if lowered:
            best = len(lowered)
            queue, level = [lowered], [lowered]
            log(verdict="lowered")
            continue
        for q in moves(p, 0, a.plateau_swap):
            c = canon(q)
            if c in seen or not pattern_ok(q, a.max_zeros):
                continue
            seen.add(c)
            net = test(q)
            if net:
                found(q, net, "plateau")
                queue.append(q)
                level.append(q)
        log(verdict="expanded", level=len(level), queue=len(queue))
    log(verdict="exhausted", level=len(level))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
