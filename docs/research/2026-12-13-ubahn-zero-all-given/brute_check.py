"""Brute-force control for `zero_all.py` (2026-12-13).

Lists every network of an n x n board on clingo (the base rules of
`zero_all.lp`), groups them by zero pattern, and counts the symmetry classes
of networks alone in their pattern, under the answer conditions given. Then
runs `zero_all.py` with every cut on, and with the flip rules and the local
cuts off, and checks each lists the same classes.

    uv run brute_check.py N [--all-kinds] [--no-lame] [--max-zeros Z] [--asymmetric]
"""

import collections
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / "finders" / "ubahn"))
import network
import zero_all as z


def canon(net, n):
    return min(sorted(z.map_net(f, net)) for f in z.cell_maps(n))


def main(argv):
    n, flags = int(argv[0]), argv[1:]
    e = z.Engine(n)
    nets = []
    e.ctl.configuration.solve.models = 0
    e.ctl.solve(
        on_model=lambda m: nets.append(
            frozenset(x for x, lit in e.on.items() if m.is_true(lit))
        )
    )
    groups = collections.Counter(z.nonzero(net, n) for net in nets)
    want = set()
    for net in nets:
        if groups[z.nonzero(net, n)] != 1:
            continue
        kinds = set(network.kind_grid(net, n, n))
        pat = z.nonzero(net, n)
        if "--all-kinds" in flags and not {0, 1, 2, 3} <= kinds:
            continue
        if "--no-lame" in flags and any(
            (x, i, 0) not in pat for x in "rc" for i in (0, n - 1)
        ):
            continue
        if "--max-zeros" in flags:
            cap = int(flags[flags.index("--max-zeros") + 1])
            if any(
                sum((x, i, k) not in pat for k in range(4)) > cap
                for x in "rc"
                for i in range(n)
            ):
                continue
        if "--asymmetric" in flags and z.shape_symmetric(net, n):
            continue
        want.add(tuple(canon(net, n)))
    print(
        f"{n}x{n}: {len(nets)} networks, {len(groups)} patterns, "
        f"{len(want)} classes wanted",
        flush=True,
    )
    ok = True
    for control in ([], ["--no-flips"], ["--no-local"], ["--no-flips", "--no-local"]):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "log.jsonl"
            subprocess.run(
                [
                    sys.executable,
                    str(HERE / "zero_all.py"),
                    "--n",
                    str(n),
                    "--log",
                    str(log),
                    "--max-found",
                    "100000",
                    "--minutes",
                    "30",
                    *flags,
                    *control,
                ],
                check=True,
                capture_output=True,
            )
            recs = [json.loads(x) for x in log.read_text().splitlines()]
        got = {
            tuple(canon(network.from_drawing(r["drawing"]), n))
            for r in recs
            if r.get("verdict") == "found"
        }
        last = recs[-1]
        same = got == want and last["verdict"] == "done"
        ok &= same
        print(
            f"  {' '.join(control) or 'all cuts'}: {len(got)} classes, "
            f"rounds {last['rounds']}, local {last['local']}, "
            f"{last['seconds']} s, {'same' if same else 'DIFFERENT'}",
            flush=True,
        )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
