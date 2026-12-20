"""Cluster puzzles by their zero sets: distance = 1 - Jaccard, best of 8 symmetries."""

import json
import sys
from collections import Counter

N = 8
m = N - 1
P = json.load(open(sys.argv[1]))
K = int(sys.argv[2])
CM = [
    lambda r, c: (r, c),
    lambda r, c: (c, m - r),
    lambda r, c: (m - r, m - c),
    lambda r, c: (m - c, r),
    lambda r, c: (r, m - c),
    lambda r, c: (m - r, c),
    lambda r, c: (c, r),
    lambda r, c: (m - c, m - r),
]


def map_line(f, x, i):
    a, b = ((i, 0), (i, 1)) if x == "r" else ((0, i), (1, i))
    (r1, c1), (r2, _) = f(*a), f(*b)
    return ("r", r1) if r1 == r2 else ("c", c1)


Z = []
for p in P:
    z = set()
    for g in p["g"]:
        l, k = g.split(":")
        z.add((l[0], int(l[1:]) - 1, k))
    Z.append([frozenset((*map_line(f, x, i), k) for x, i, k in z) for f in CM])
n = len(P)
D = [[0.0] * n for _ in range(n)]
for i in range(n):
    for j in range(i + 1, n):
        A = Z[i][0]
        D[i][j] = D[j][i] = min(1 - len(A & B) / len(A | B) for B in Z[j])
cl = {i: [i] for i in range(n)}


def link(a, b):
    return sum(D[x][y] for x in cl[a] for y in cl[b]) / (len(cl[a]) * len(cl[b]))


while len(cl) > K:
    keys = list(cl)
    _, a, b = min(
        (link(a, b), a, b) for ai, a in enumerate(keys) for b in keys[ai + 1 :]
    )
    cl[a] += cl.pop(b)
shape = {
    x["id"]: fi
    for fi, f in enumerate(json.load(open(sys.argv[3])), 1)
    for x in [{"id": i} for i in f["ids"]]
}
for members in sorted(cl.values(), key=len, reverse=True):
    med = min(members, key=lambda i: sum(D[i][j] for j in members))
    mp = P[med]
    lines = Counter()
    for x, i, k in Z[med][0]:
        lines[f"{x}{i + 1}"] += 1
    print(
        f"size {len(members)} zeros {min(P[i]['k'] for i in members)}-{max(P[i]['k'] for i in members)} "
        f"spread {sum(D[med][j] for j in members) / len(members):.2f} medoid {mp['id']} "
        f"shape-families {dict(Counter(shape.get(P[i]['id']) for i in members).most_common(4))} "
        f"named {[P[i].get('name') for i in members if P[i].get('name')] + (['the 13'] if any(P[i]['id'] == '13-1' for i in members) else [])}"
    )
    print("   medoid zeros:", " ".join(sorted(mp["g"])))
