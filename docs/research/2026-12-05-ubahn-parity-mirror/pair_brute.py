"""Every two-given puzzle of the differ mirror, checked one by one (2026-12-06).

The exhaustive answer to cegar.py's k=2 question, with no master and no cuts:
each pair of outside-number positions, one per class under the four maps that
keep the diagonal pairing and the rule (identity, half turn, transpose,
anti-transpose: on positions, `(axis, i)` to `(axis, 5-i)`, the other axis,
or both), with each pair of values that is feasible one at a time, goes to
`sat_check.SatMirror.check`. With --no-empty-line a blank number of 6 is never
a given (Chris, 2026-12-05: "6 blanks given is too lame to be fun").

One JSON line per unique or timed-out puzzle and one summary line to OUT.

    uv run pair_brute.py OUT.jsonl [--no-empty-line] [--time-limit S]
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


def canonical(p, q, n):
    return min(
        tuple(sorted((a, b))) for a, b in zip(images(p, n), images(q, n), strict=True)
    )


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--no-empty-line", action="store_true")
    ap.add_argument("--time-limit", type=float, default=60)
    a = ap.parse_args(argv)
    cegar.RULE.update(parity="differ", nonzero="either")
    check = sat_check.SatMirror(cegar.finder())
    n = check.n
    t0 = time.monotonic()
    positions = list(check.at)

    def allowed(p, v):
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
    pairs = sorted(
        {canonical(p, q, n) for p, q in itertools.combinations(positions, 2)}
    )
    seen = collections.Counter()
    name = network.KIND_NAMES

    def write(line):
        with Path(a.out).open("a") as f:
            f.write(json.dumps(line) + "\n")
        print(json.dumps(line), flush=True)

    for p, q in pairs:
        for vp in feasible[p]:
            for vq in feasible[q]:
                status, found = check.check([p, q], {p: vp, q: vq}, a.time_limit)
                seen[status] += 1
                if status in ("unique", "timeout"):
                    write(
                        {
                            "status": status,
                            "givens": [
                                f"{x}{i + 1}:{name[k]}={v}"
                                for (x, i, k), v in ((p, vp), (q, vq))
                            ],
                            "drawing": network.drawing(found, n, n) if found else None,
                        }
                    )
    write(
        {
            "summary": True,
            "no_empty_line": a.no_empty_line,
            "pair_classes": len(pairs),
            "checks": dict(seen),
            "seconds": round(time.monotonic() - t0, 1),
        }
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
