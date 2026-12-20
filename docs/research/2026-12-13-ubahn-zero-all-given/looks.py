"""Score each answer network by how it looks."""

import json
import statistics as st
import sys

N = 8
P = json.load(open(sys.argv[1]))


def edges(net):
    E = set()
    for i, ch in enumerate(net):
        r, c, d = i // N, i % N, int(ch)
        if d & 1:
            E.add(((r, c), (r, c + 1)))
        if d & 2:
            E.add(((r, c), (r + 1, c)))
    return E


SYMS = [
    lambda r, c: (r, N - 1 - c),
    lambda r, c: (N - 1 - r, c),
    lambda r, c: (N - 1 - r, N - 1 - c),
    lambda r, c: (c, r),
    lambda r, c: (N - 1 - c, N - 1 - r),
    lambda r, c: (c, N - 1 - r),
    lambda r, c: (N - 1 - c, r),
]


def arms(E):
    A = {(r, c): set() for r in range(N) for c in range(N)}
    for a, b in E:
        if a[0] == b[0]:
            A[a].add("R")
            A[b].add("L")
        else:
            A[a].add("D")
            A[b].add("U")
    return A


GLY = {
    frozenset(): "·",
    frozenset("LR"): "─",
    frozenset("UD"): "│",
    frozenset("RD"): "┌",
    frozenset("LD"): "┐",
    frozenset("UR"): "└",
    frozenset("UL"): "┘",
    frozenset("LRD"): "┬",
    frozenset("LRU"): "┴",
    frozenset("UDR"): "├",
    frozenset("UDL"): "┤",
    frozenset("UDLR"): "┼",
}


def feats(p):
    E = edges(p["net"])
    A = arms(E)
    used = [q for q in A if A[q]]
    faces = len(E) - len(used) + 1
    empty = {q for q in A if not A[q]}
    best_rect = 0
    for r0 in range(N):
        for c0 in range(N):
            for r1 in range(r0, N):
                for c1 in range(c0, N):
                    if all(
                        (r, c) in empty
                        for r in range(r0, r1 + 1)
                        for c in range(c0, c1 + 1)
                    ):
                        best_rect = max(best_rect, (r1 - r0 + 1) * (c1 - c0 + 1))
    run = 0
    for r in range(N):
        cur = 0
        for c in range(N - 1):
            cur = cur + 1 if ((r, c), (r, c + 1)) in E else 0
            run = max(run, cur)
    for c in range(N):
        cur = 0
        for r in range(N - 1):
            cur = cur + 1 if ((r, c), (r + 1, c)) in E else 0
            run = max(run, cur)
    sym = 0
    for f in SYMS:
        F = {tuple(sorted((f(*a), f(*b)))) for a, b in E}
        sym = max(sym, len(E & F) / len(E | F))
    wins = [
        tuple(frozenset(A[(r + i, c + j)]) for i in range(2) for j in range(2))
        for r in range(N - 1)
        for c in range(N - 1)
    ]
    nonblank = [w for w in wins if any(w)]
    rep = 1 - len(set(nonblank)) / len(nonblank)
    grid = ["".join(GLY[frozenset(A[(r, c)])] for c in range(N)) for r in range(N)]
    return dict(
        cells=len(used),
        faces=faces,
        cross=p["cross"],
        branch=p["branch"],
        hole=best_rect,
        run=run,
        sym=round(sym, 2),
        rep=round(rep, 2),
    ), grid


rows = [(p, *feats(p)) for p in P]
W = {
    "faces": 1,
    "cross": 1,
    "branch": 0.5,
    "cells": 0.5,
    "hole": -1,
    "run": -0.7,
    "sym": -1,
    "rep": -1,
}
mu = {k: st.mean(f[k] for _, f, _ in rows) for k in W}
sd = {k: st.pstdev(f[k] for _, f, _ in rows) or 1 for k in W}
for p, f, g in rows:
    p["score"] = round(sum(W[k] * (f[k] - mu[k]) / sd[k] for k in W), 2)
rows.sort(key=lambda t: -t[0]["score"])
json.dump(
    [
        {
            "id": p["id"],
            "name": p.get("name"),
            "k": p["k"],
            "src": p["src"],
            "score": p["score"],
            **f,
            "grid": g,
        }
        for p, f, g in rows
    ],
    open(sys.argv[2], "w"),
    indent=1,
)
for rank, (p, f, g) in enumerate(rows, 1):
    if rank <= 12 or p.get("name") or p["id"] == "13-1":
        print(rank, p["id"], p.get("name") or "", p["src"], p["score"], f)
