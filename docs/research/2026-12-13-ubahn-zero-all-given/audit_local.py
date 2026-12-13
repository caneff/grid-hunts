"""Audit of `zero_all.py`'s moved local cuts (2026-12-13).

Runs the master and checker as the hunt does, and for each swap (N, M) the
checker returns, at every offset where `Engine.local_cut` places it, asks a
fresh control for up to S networks N' that meet the cut's body; the swap
moved there must turn each into a valid network M' != N' with N''s 0s, or
the cut is unsound.

    uv run audit_local.py --n 8 --k 26 --swaps 40 --samples 3 [filter flags]
"""

import argparse
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import zero_all as z
from zero_all import network


def moved(net, dr, dc):
    return frozenset(((a[0] + dr, a[1] + dc), (b[0] + dr, b[1] + dc)) for a, b in net)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--k", type=int, default=26)
    ap.add_argument("--swaps", type=int, default=40)
    ap.add_argument("--samples", type=int, default=3)
    ap.add_argument("--all-kinds", action="store_true")
    ap.add_argument("--no-lame", action="store_true")
    ap.add_argument("--max-zeros", type=int)
    a = ap.parse_args(argv)
    n = a.n
    flags = ["flips."]
    flags += ["all_kinds."] * a.all_kinds + ["no_lame."] * a.no_lame
    if a.max_zeros is not None:
        flags.append(f"max_zeros({a.max_zeros}).")
    master = z.Engine(n, flags)
    check = z.Engine(n, nearest_seconds=2.0)
    probe = z.Engine(n)
    probe.ctl.configuration.solver.rand_freq = 0.2
    import clingo

    for b in range(65):
        master.ctl.assign_external(
            clingo.Function("bound", [clingo.Number(b)]), b == a.k
        )
    swaps = tested = 0
    rng = random.Random(1)
    while swaps < a.swaps:
        net = master.solve()
        if net is None:
            break
        pattern = z.nonzero(net, n)
        other = check.second(net, pattern)
        for image in z.pattern_images(pattern, n):
            master.bar_pattern(image)
        if other is None or not z.swap_keeps_connected(net, other, n):
            if other is None:
                print("unique", sorted(net))
            continue
        swaps += 1
        master.local_cut(net, other)
        changed = frozenset(c for e in net ^ other for c in e)
        kn = dict(zip(*z.kind_map(net, n), strict=True))
        km = dict(zip(*z.kind_map(other, n), strict=True))
        arms = {
            (c, d): tuple(sorted((c, (c[0] + d[0], c[1] + d[1])))) in net
            for c in changed
            for d in [(0, 1), (1, 0), (0, -1), (-1, 0)]
        }
        toggles = []
        for x, i in {("r", r) for r, _ in changed} | {("c", c) for _, c in changed}:
            on_line = [c for c in changed if (c[0] if x == "r" else c[1]) == i]
            before = {kn[c] for c in on_line} - {network.BLANK}
            after = {km[c] for c in on_line} - {network.BLANK}
            toggles += [(x, i, k) for k in before ^ after]
        local_n = frozenset(e for e in net if e[0] in changed or e[1] in changed)
        local_m = frozenset(e for e in other if e[0] in changed or e[1] in changed)
        rows = [r for r, _ in changed]
        cols = [c for _, c in changed]
        offsets = [
            (dr, dc)
            for dr in range(-min(rows), n - max(rows))
            for dc in range(-min(cols), n - max(cols))
        ]
        for dr, dc in rng.sample(offsets, min(4, len(offsets))):
            body = probe._placed(changed, arms, toggles, dr, dc)
            if body is None:
                continue
            for _ in range(a.samples):
                np_ = probe.solve(body)
                if np_ is None:
                    break
                mp = (np_ - moved(local_n, dr, dc)) | moved(local_m, dr, dc)
                why = network.why_not_network(mp, n, n)
                assert not why, (sorted(np_), dr, dc, why)
                assert mp != np_ and z.nonzero(mp, n) == z.nonzero(np_, n), (
                    sorted(np_),
                    dr,
                    dc,
                )
                tested += 1
                probe.bar_network(np_)
    print(f"swaps {swaps}, moved placements tested {tested}: all sound")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
