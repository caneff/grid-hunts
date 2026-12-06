"""Every K-given puzzle (default 2) of the differ mirror, checked one by one (2026-12-06).

The exhaustive answer to cegar.py's k=2 question, with no master and no cuts:
each pair of outside-number positions, one per class under the four maps that
keep the diagonal pairing and the rule (identity, half turn, transpose,
anti-transpose: on positions, `(axis, i)` to `(axis, 5-i)`, the other axis,
or both), with each pair of values that is feasible one at a time, goes to
`sat_check.SatMirror.check`. With --no-empty-line a blank number of 6 is never
a given (Chris, 2026-12-05: "6 blanks given is too lame to be fun"); with
--no-full-line no 6 of any kind is (Chris, 2026-12-06: "6 anything too lame
as a given digit").

One JSON line per unique or timed-out puzzle and one summary line to OUT.

With --k 3 (or more), a value set is checked only if each pair in it is
feasible on its own; any subset of a feasible set is feasible, so this skips
nothing that could be a puzzle.

    uv run pair_brute.py OUT.jsonl [--k K] [--no-empty-line | --no-full-line]
        [--time-limit S]
"""

import argparse
import collections
import itertools
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cegar
import network
import sat_check


def images(pos, n):
    axis, i, k = pos
    other = "c" if axis == "r" else "r"
    return [(axis, i, k), (axis, n - 1 - i, k), (other, i, k), (other, n - 1 - i, k)]


def canonical(ps, n):
    return min(
        tuple(sorted(image)) for image in zip(*(images(p, n) for p in ps), strict=True)
    )


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--k", type=int, default=2)
    ap.add_argument("--no-empty-line", action="store_true")
    ap.add_argument("--no-full-line", action="store_true")
    ap.add_argument("--time-limit", type=float, default=60)
    a = ap.parse_args(argv)
    cegar.RULE.update(parity="differ", nonzero="either")
    check = sat_check.SatMirror(cegar.finder())
    n = check.n
    t0 = time.monotonic()
    positions = list(check.at)
    seen = collections.Counter()
    name = network.KIND_NAMES

    def allowed(p, v):
        if a.no_full_line:
            return v < n
        return not (a.no_empty_line and p[2] == network.BLANK and v == n)

    feasible = {
        p: [
            v
            for v in range(n + 1)
            if allowed(p, v)
            and check.check([p], {p: v}, a.time_limit)[0] != "infeasible"
        ]
        for p in positions
    }
    pair_ok = {}

    def pairs_feasible(given):
        """No two of these givens rule each other out (cached, k > 2)."""
        for (p, vp), (q, vq) in itertools.combinations(given, 2):
            key = (p, vp, q, vq)
            if key not in pair_ok:
                status, _ = check.check([p, q], {p: vp, q: vq}, a.time_limit)
                seen["pair " + status] += 1
                pair_ok[key] = status != "infeasible"
            if not pair_ok[key]:
                return False
        return True

    classes = sorted(
        {canonical(ps, n) for ps in itertools.combinations(positions, a.k)}
    )

    def write(line):
        with Path(a.out).open("a") as f:
            f.write(json.dumps(line) + "\n")
        print(json.dumps(line), flush=True)

    for done, ps in enumerate(classes, 1):
        for vs in itertools.product(*(feasible[p] for p in ps)):
            given = list(zip(ps, vs, strict=True))
            if a.k > 2 and not pairs_feasible(given):
                seen["pruned"] += 1
                continue
            status, found = check.check(list(ps), dict(given), a.time_limit)
            seen[status] += 1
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
            "classes": len(classes),
            "checks": dict(seen),
            "seconds": round(time.monotonic() - t0, 1),
        }
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
