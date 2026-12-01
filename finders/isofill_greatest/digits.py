"""The digit map of a board, in two tiers. Every line cell and every cell
next to a line gets its full set of possible digits, each shown by a
solution and every other one proven impossible. Every other cell gets only
the two questions a new greatest line needs answered: can it be at most 4,
and can it be at most 2 (a new line of k cells holds at least k - 2 cells
of 0..4, and a 6, 7 or 8 that is not a line's greatest sits only beside
cells of at most 2). The line cells and their neighbours go first, since
their proofs are the quick ones.

    uv run finders/isofill_greatest/digits.py BOARD OUT.jsonl
        [--witnesses FILE]... [--workers K] [--time-limit S]

Witness-driven, one solve per question: a cell's digits seen so far in any
solution are its `possible` set; the cell is asked for a solution holding a
digit outside that set. Infeasible proves every other digit impossible at
once, and settles the cell; a solution marks every cell's digit in it as
possible and the cell is asked again. Most cells settle on one quick
infeasibility proof, which is what makes this cheaper than sampling.

`--witnesses` files are JSONL with a `grid` (row strings) on some lines,
such as `enumerate_grids.py`'s output; each grid is checked against the
rules by `rules.py` before it counts, and one that breaks them is refused.

OUT gets one line per solution found (`{"grid": [...]}`) and one per cell
settled: a full cell as `{"cell", "digits"}`, or with `"timeout": true` and
the digits seen so far when a solve gave no verdict (its map is then not
proven); any other cell as `{"cell", "low": {"4": V, "2": V}}`, each V
`true`, `false` (proven) or `"timeout"`. A rerun on the same OUT resumes.
The last lines printed are the map, one row per board row: a full cell its
possible digits, `?` after an unproven one; any other cell `<=2`, `<=4` or
`high` for the lowest bound it can reach, `?` when a question timed out.
"""

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from board import cell_name, read_board
from model import IsofillModel
from rules import violations
from sudoku_kit import cpsat


def read_grids(path, n, lines):
    grids = []
    for k, text in enumerate(path.read_text().splitlines(), 1):
        rec = json.loads(text)
        if "grid" not in rec:
            continue
        grid = [[int(ch) for ch in row] for row in rec["grid"]]
        broken = violations(grid, lines)
        if broken:
            raise ValueError(f"{path}:{k}: the grid breaks the rules: {broken[0]}")
        grids.append(grid)
    return grids


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("board", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--witnesses", type=Path, action="append", default=[])
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--time-limit", type=float, default=600.0)
    a = p.parse_args(argv)
    n, lines = read_board(a.board)
    cells = [(r, c) for r in range(n) for c in range(n)]
    possible = {q: set() for q in cells}
    settled = {}

    def witness(grid):
        for r, c in cells:
            possible[r, c].add(grid[r][c])

    for path in a.witnesses:
        for grid in read_grids(path, n, lines):
            witness(grid)
    if a.out.exists():
        for grid in read_grids(a.out, n, lines):
            witness(grid)
        for text in a.out.read_text().splitlines():
            rec = json.loads(text)
            if "cell" in rec:
                settled[rec["cell"]] = rec
    with a.out.open("a") as f:

        def write(rec):
            f.write(json.dumps(rec) + "\n")
            f.flush()

        def solve(cell, extra):
            board = IsofillModel(n, lines)
            extra(board.model, board.x[cell])
            s = cpsat.solver(a.time_limit, workers=a.workers)
            t0 = time.monotonic()
            status = s.Solve(board.model)
            secs = round(time.monotonic() - t0, 1)
            if status in cpsat.SOLVED:
                grid = [[s.Value(board.x[r, c]) for c in range(n)] for r in range(n)]
                witness(grid)
                write(
                    {
                        "grid": ["".join(map(str, row)) for row in grid],
                        "asked": cell_name(cell),
                    }
                )
                return "found", grid, secs
            if status == cpsat.cp_model.INFEASIBLE:
                return "infeasible", None, secs
            return "timeout", None, secs

        def full(cell):
            name = cell_name(cell)
            while True:
                seen = sorted(possible[cell])
                status, grid, secs = solve(
                    cell, lambda m, x, seen=seen: [m.Add(x != d) for d in seen]
                )
                if status == "found":
                    print(
                        f"{name}: solution with {grid[cell[0]][cell[1]]} ({secs} s)",
                        flush=True,
                    )
                    continue
                rec = {"cell": name, "digits": sorted(possible[cell]), "seconds": secs}
                if status == "timeout":
                    rec["timeout"] = True
                write(rec)
                print(f"{name}: {rec['digits']} {status} ({secs} s)", flush=True)
                return

        def lows(cell):
            name = cell_name(cell)
            low = {}
            for bound in (4, 2):
                if min(possible[cell], default=n) <= bound:
                    low[str(bound)] = True
                    continue
                if low.get("4") is False:
                    low[str(bound)] = False
                    continue
                status, _, secs = solve(cell, lambda m, x, b=bound: m.Add(x <= b))
                low[str(bound)] = {"found": True, "infeasible": False}.get(
                    status, "timeout"
                )
                print(f"{name}: <= {bound} {status} ({secs} s)", flush=True)
            write({"cell": name, "low": low})
            settled[name] = {"low": low}

        near = {c for line in lines for c in line}
        near |= {
            (r + dr, c + dc)
            for r, c in near
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
            if 0 <= r + dr < n and 0 <= c + dc < n
        }
        for cell in [c for c in cells if c in near] + [
            c for c in cells if c not in near
        ]:
            if cell_name(cell) in settled:
                continue
            (full if cell in near else lows)(cell)
            if cell in near:
                settled[cell_name(cell)] = {}

    def show(cell):
        name = cell_name(cell)
        if cell in near:
            rec = settled.get(name, {})
            return "".join(map(str, sorted(possible[cell]))) + (
                "?" if rec.get("timeout") else ""
            )
        low = settled.get(name, {}).get("low", {})
        mark = "?" if "timeout" in low.values() else ""
        if low.get("2") is True:
            return "<=2" + mark
        if low.get("4") is True:
            return "<=4" + mark
        return "high" + mark

    for r in range(n):
        print(" ".join(show((r, c)).ljust(11) for c in range(n)))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
