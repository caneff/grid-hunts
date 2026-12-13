"""Climb from puzzle cluster to puzzle cluster (2026-12-13).

Puzzles bunch: within 4 edges of Null-Bahn #0 (27 zeros) were 27 puzzles
with 24 to 26 (`runs/8x8-near4-r4.jsonl`), where two full searches at K = 26
found none in 3.5 hours. So: take every puzzle with the fewest zeros found so
far as a seed, run `zero_all.py --descend` in the ball of radius R around
each, below that count; a lower puzzle restarts the climb from the new seeds
at the first radius, and a round with none moves to the next radius.

    uv run climb.py --log runs/climb.jsonl --start runs/8x8-near4-r4.jsonl
        [--radii 4 6 8] [--ball-minutes 10] [--minutes 120] [filter flags]

Each ball's lines go to the climb log with its seed and radius; the found
records are zero_all.py's.
"""

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import zero_all as z
from zero_all import network


def canon(net, n):
    return tuple(min(sorted(z.map_net(f, net)) for f in z.cell_maps(n)))


def found(path):
    for raw in Path(path).read_text().splitlines():
        rec = json.loads(raw)
        if rec.get("verdict") == "found":
            yield rec


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--start", nargs="+", required=True)
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--radii", type=int, nargs="+", default=[4, 6, 8])
    ap.add_argument("--ball-minutes", type=float, default=10)
    ap.add_argument("--minutes", type=float, default=120)
    ap.add_argument("--filter", nargs=argparse.REMAINDER, default=[])
    a = ap.parse_args(argv)
    n = a.n
    deadline = time.monotonic() + 60 * a.minutes
    pool = {}
    for path in a.start:
        for rec in found(path):
            pool.setdefault(canon(network.from_drawing(rec["drawing"]), n), rec)
    done = set()  # (seed, radius) balls already searched
    ri = 0
    while ri < len(a.radii) and time.monotonic() < deadline:
        best = min(r["zeros"] for r in pool.values())
        seeds = [(c, r) for c, r in pool.items() if r["zeros"] == best]
        radius = a.radii[ri]
        lowered = False
        for key, rec in seeds:
            if (key, radius) in done or time.monotonic() >= deadline:
                continue
            done.add((key, radius))
            with tempfile.TemporaryDirectory() as tmp:
                seed_file = Path(tmp) / "seed.jsonl"
                seed_file.write_text(json.dumps(rec) + "\n")
                ball_log = Path(tmp) / "ball.jsonl"
                minutes = min(a.ball_minutes, (deadline - time.monotonic()) / 60)
                cmd = [
                    sys.executable,
                    str(HERE / "zero_all.py"),
                    "--n",
                    str(n),
                    "--log",
                    str(ball_log),
                    "--descend",
                    "--to",
                    str(best - 1),
                    "--near",
                    str(seed_file),
                    "--radius",
                    str(radius),
                    "--minutes",
                    str(minutes),
                    *a.filter,
                ]
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
                lines = ball_log.read_text().splitlines() if ball_log.exists() else []
            with Path(a.log).open("a") as f:
                for raw in lines:
                    line = json.loads(raw)
                    if line["verdict"] == "running":
                        continue
                    line["seed_zeros"], line["radius"] = best, radius
                    line["seed"] = rec["drawing"]
                    f.write(json.dumps(line) + "\n")
                    if line["verdict"] == "found":
                        net = network.from_drawing(line["drawing"])
                        pool.setdefault(canon(net, n), line)
                        lowered |= line["zeros"] < best
            last = json.loads(lines[-1]) if lines else {}
            print(
                f"seed {best} r{radius}: {last.get('verdict')} "
                f"best now {min(r['zeros'] for r in pool.values())}",
                flush=True,
            )
            if lowered:
                break
        ri = 0 if lowered else ri + 1
    best = min(r["zeros"] for r in pool.values())
    with Path(a.log).open("a") as f:
        f.write(json.dumps({"verdict": "climb-done", "best": best}) + "\n")
    print("best", best)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
