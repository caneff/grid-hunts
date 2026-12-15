"""The data for the hunt's sorter page (2026-12-14): every found puzzle in
the given logs, deduplicated by its zero set under the 8 board symmetries,
checked unique on PySAT (`verify_links.check`) and given its Penpa+ link.

    uv run sorter_data.py OUT_DIR LOG...

Writes OUT_DIR/puzzles.json: one record per puzzle, with `net` the answer
as one digit a cell (1 = edge to the right, 2 = edge down, 3 = both), and
`name` on a puzzle that has one (Null-Bahn #0, Null-Bahn #00).
"""

import json
import sys
from pathlib import Path

import verify_links as v  # puts the U-Bahn modules on the path

import links  # isort: skip
import network  # isort: skip
from pattern_search import canon  # isort: skip
from zero_all import zeros_of  # isort: skip

N = 8
SOURCES = {
    "8x8-descend": "Full search",
    "8x8-near4": "Radius 4 around the 27",
    "8x8-climb": "Cluster climb",
    "8x8-near19": "Near the 19",
    "8x8-patterns": "Zero-pattern search",
    "8x8-sample": "Sampled",
    "8x8-fast3": "Three-swap search",
    "8x8-13": "Three-swap search",
    "8x8-far20": "Far hunt",
    "8x8-near13": "Near the 13",
    "8x8-cr": "Crosses on few lines",
    "8x8-casc": "Clash cascade",
    "8x8-sq": "Squeezed runs",
    "8x8-zs": "Zero-layout spread",
    "null-bahn-0": "Cluster climb",
}


def source(log):
    name = Path(log).stem
    return next((s for k, s in SOURCES.items() if name.startswith(k)), name)


def digits(net):
    out = []
    for r in range(N):
        for c in range(N):
            d = (((r, c), (r, c + 1)) in net) + 2 * (((r, c), (r + 1, c)) in net)
            out.append(str(d))
    return "".join(out)


def named():
    """Zero set to name, for the puzzles that have one."""
    out = {}
    for log, name in (
        ("null-bahn-0.jsonl", "Null-Bahn #0"),
        ("null-bahn-00.jsonl", "Null-Bahn #00"),
    ):
        rec = json.loads((v.HERE / log).read_text().splitlines()[0])
        out[frozenset(zeros_of(network.from_drawing(rec["drawing"]), N))] = name
    return out


def main(out_dir, logs):
    v.styled("U-Bahn", "")
    names = named()
    seen, puzzles = set(), []
    for log in logs:
        for raw in Path(log).read_text().splitlines():
            rec = json.loads(raw)
            if rec.get("verdict") != "found":
                continue
            net = network.from_drawing(rec["drawing"])
            zeros = frozenset(zeros_of(net, N))
            key = canon(zeros)
            if key in seen:
                continue
            seen.add(key)
            assert not network.why_not_network(net, N, N)
            assert v.check(N, net, zeros), f"not unique: {log}"
            givens = sorted(zeros)
            url = links.link(N, net, givens, v.RULE, blank=False)
            grid = network.kind_grid(net, N, N)
            kinds = {
                name: sum(1 for g in grid if g == i)
                for i, name in enumerate(network.KIND_NAMES)
            }
            labels = [f"{x}{i + 1}:{network.KIND_NAMES[k]}" for x, i, k in givens]
            puzzles.append(
                {
                    "k": len(zeros),
                    "g": labels,
                    "net": digits(net),
                    "src": source(log),
                    "cells": N * N - kinds["blank"],
                    "cross": kinds["cross"],
                    "branch": kinds["branch"],
                    "link": url,
                }
            )
            if zeros in names:
                puzzles[-1]["name"] = names[zeros]
            print(log, len(zeros), flush=True)
    puzzles.sort(key=lambda p: p["k"])
    count = {}
    for p in puzzles:
        count[p["k"]] = count.get(p["k"], 0) + 1
        p["id"] = f"{p['k']}-{count[p['k']]}"
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    Path(out_dir, "puzzles.json").write_text(json.dumps(puzzles))
    print(len(puzzles), "puzzles")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
