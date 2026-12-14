"""Uniqueness of found puzzles on a third engine: the U-Bahn finder's
CP-SAT model (`model.build`, flow connectivity, `network_uniqueness`), with
every zero held at 0 and every other piece count at least 1 (2026-12-14).

    uv run cpsat_check.py LOG...
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "2026-12-05-ubahn-parity-mirror"))
# isort: split
import hunt  # noqa: F401  puts finders/ubahn on the path
import model
import network
from zero_all import zeros_of

N = 8


def cells(x, i):
    return [(i, c) for c in range(N)] if x == "r" else [(r, i) for r in range(N)]


def check(net):
    zeros = zeros_of(net, N)
    built = model.build(N, N, "flow")
    for x in "rc":
        for i in range(N):
            for k in range(4):
                total = sum(built.kind[cell, k] for cell in cells(x, i))
                built.m.add(total == 0 if (x, i, k) in zeros else total >= 1)
    status, first = model.network_uniqueness(built, time_limit=300, workers=1)
    return len(zeros), status, first == net


def main(logs):
    for log in logs:
        for raw in Path(log).read_text().splitlines():
            rec = json.loads(raw)
            if rec.get("verdict") == "found":
                print(log, *check(network.from_drawing(rec["drawing"])), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
