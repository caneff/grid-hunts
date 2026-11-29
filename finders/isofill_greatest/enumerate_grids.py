"""Every grid of a board, written one per line as found:
`uv run finders/isofill_greatest/enumerate_grids.py BOARD OUT.jsonl [--cap N]
[--workers K] [--time-limit S]`.

Each solve forbids the grids already found (a blocking clause on the digits),
so a grid is one line however many flow assignments realise it. The last
line is `{"end": "exhausted"}` when a solve came back infeasible (the list
is complete), `{"end": "cap"}` at `--cap` grids, or `{"end": "timeout"}`:
only `exhausted` says the list holds every grid. A rerun on the same OUT
resumes: it reads the grids already there and forbids them first.
"""

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from board import read_board
from model import IsofillModel
from sudoku_kit import cpsat


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("board", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--cap", type=int, default=10000)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--time-limit", type=float, default=600.0)
    a = p.parse_args(argv)
    n, lines = read_board(a.board)
    board = IsofillModel(n, lines)
    found = []
    if a.out.exists():
        for line in a.out.read_text().splitlines():
            rec = json.loads(line)
            if "grid" in rec:
                found.append(rec["grid"])
    m, x = board.model, board.x
    for grid in found:
        cpsat.forbid(
            m, x, {(r, c): int(grid[r][c]) for r in range(n) for c in range(n)}
        )
    with a.out.open("a") as f:
        while True:
            if len(found) >= a.cap:
                end = "cap"
                break
            s = cpsat.solver(a.time_limit, workers=a.workers)
            t0 = time.monotonic()
            status = s.Solve(m)
            secs = round(time.monotonic() - t0, 2)
            if status == cpsat.cp_model.INFEASIBLE:
                end = "exhausted"
                break
            if status not in cpsat.SOLVED:
                end = "timeout"
                break
            grid = ["".join(str(s.Value(x[r, c])) for c in range(n)) for r in range(n)]
            found.append(grid)
            f.write(json.dumps({"k": len(found), "s": secs, "grid": grid}) + "\n")
            f.flush()
            print(len(found), secs, flush=True)
            cpsat.forbid(
                m, x, {(r, c): int(grid[r][c]) for r in range(n) for c in range(n)}
            )
        f.write(json.dumps({"end": end, "grids": len(found)}) + "\n")
    print("end", end, len(found))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
