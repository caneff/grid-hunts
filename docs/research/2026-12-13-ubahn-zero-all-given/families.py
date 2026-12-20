"""Cluster answer networks by shape: distance = 1 - edge Jaccard, best of 8 symmetries."""

import json
import sys
from collections import Counter

N = 8
R = json.load(open(sys.argv[1]))  # looks.json


def edges_from_grid(g):
    E = set()
    right = set("─┌└┬┴├┼")
    down = set("│┌┐┬├┤┼")
    for r in range(N):
        for c in range(N):
            ch = g[r][c]
            if ch in right:
                E.add(((r, c), (r, c + 1)))
            if ch in down:
                E.add(((r, c), (r + 1, c)))
    return E


SYMS = [
    lambda r, c: (r, c),
    lambda r, c: (r, N - 1 - c),
    lambda r, c: (N - 1 - r, c),
    lambda r, c: (N - 1 - r, N - 1 - c),
    lambda r, c: (c, r),
    lambda r, c: (N - 1 - c, N - 1 - r),
    lambda r, c: (c, N - 1 - r),
    lambda r, c: (N - 1 - c, r),
]


def images(E):
    return [frozenset(tuple(sorted((f(*a), f(*b)))) for a, b in E) for f in SYMS]


IM = [images(edges_from_grid(x["grid"])) for x in R]
n = len(R)


def dist(i, j):
    A = IM[i][0]
    return min(1 - len(A & B) / len(A | B) for B in IM[j])


D = [[0.0] * n for _ in range(n)]
for i in range(n):
    for j in range(i + 1, n):
        D[i][j] = D[j][i] = dist(i, j)
# average-linkage agglomerative
cl = {i: [i] for i in range(n)}


def link(a, b):
    return sum(D[x][y] for x in cl[a] for y in cl[b]) / (len(cl[a]) * len(cl[b]))


K = int(sys.argv[2])
while len(cl) > K:
    keys = list(cl)
    best = min(
        ((link(a, b), a, b) for ai, a in enumerate(keys) for b in keys[ai + 1 :])
    )
    _, a, b = best
    cl[a] += cl.pop(b)
out = []
for members in sorted(cl.values(), key=len, reverse=True):
    med = min(members, key=lambda i: sum(D[i][j] for j in members))
    spread = sum(D[med][j] for j in members) / len(members)
    m = [R[i] for i in members]
    out.append(
        dict(
            size=len(m),
            medoid=R[med]["id"],
            spread=round(spread, 2),
            k=f"{min(x['k'] for x in m)}-{max(x['k'] for x in m)}",
            cells=round(sum(x["cells"] for x in m) / len(m)),
            hole=round(sum(x["hole"] for x in m) / len(m), 1),
            src=Counter(x["src"] for x in m).most_common(3),
            named=[x["name"] for x in m if x["name"]]
            + (["the 13"] if any(x["id"] == "13-1" for x in m) else []),
            grid=R[med]["grid"],
            ids=[x["id"] for x in m],
        )
    )
json.dump(out, open(sys.argv[3], "w"), indent=1)
for i, f in enumerate(out, 1):
    print(
        f"\n#{i} size {f['size']} zeros {f['k']} cells~{f['cells']} hole~{f['hole']} spread {f['spread']} medoid {f['medoid']} {f['named']}"
    )
    print("  ", f["src"])
    for row in f["grid"]:
        print("   ", row)
