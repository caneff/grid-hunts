"""Time to the first grid of a board under three encodings (by hand, outside
both gates):

    uv run finders/isofill_greatest/time_encodings.py BOARD ENCODING [--limit S]

ENCODING is `flow` (model.py as it stands), `flow+facts` (the flow plus
redundant line facts: at most two cells of 5 or more on a line, since its
greatest and at most one other can be, the two largest others summing to at
most 8; and at most n * 5 - (cells of lines) ... read off: every line cell
not among a line's top two is at most 4), or `cuts` (digit counts and lines
only; each grid found is checked for connectivity in Python and every split
digit gets a cut: a component C of digit d short of n cells needs a cell of
d next to it, so not all of C is d or some neighbour of C is d; solved
again until a grid is connected). One worker each. Prints one line:
the encoding, the status, the seconds, and for `cuts` the rounds and cuts.
Every grid it reports is re-read by `rules.py`.
"""

import argparse
import sys
import time
from pathlib import Path

from ortools.sat.python import cp_model

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from board import connected, read_board
from model import IsofillModel
from rules import violations


def add_facts(board, lines):
    m, x = board.model, board.x
    for line in lines:
        high = []
        for p in line:
            h = m.NewBoolVar("")
            m.Add(x[p] >= 5).OnlyEnforceIf(h)
            m.Add(x[p] <= 4).OnlyEnforceIf(h.Not())
            high.append(h)
        m.Add(sum(high) <= 2)


def cuts_model(n, lines):
    """Digit counts and the lines, no connectivity."""
    board = IsofillModel.__new__(IsofillModel)
    board.n = n
    board.model = m = cp_model.CpModel()
    cells = [(r, c) for r in range(n) for c in range(n)]
    board.x = x = {p: m.NewIntVar(0, n - 1, "") for p in cells}
    board.holds = {}
    for d in range(n):
        h = {p: m.NewBoolVar("") for p in cells}
        for p in cells:
            m.Add(x[p] == d).OnlyEnforceIf(h[p])
            m.Add(x[p] != d).OnlyEnforceIf(h[p].Not())
        m.Add(sum(h.values()) == n)
        board.holds[d] = h
    board.lines = []
    for line in lines:
        board.add_line(line)
    return board


def components(cells):
    cells, out = set(cells), []
    while cells:
        start = cells.pop()
        comp, todo = {start}, [start]
        while todo:
            r, c = todo.pop()
            for q in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                if q in cells:
                    cells.discard(q)
                    comp.add(q)
                    todo.append(q)
        out.append(comp)
    return out


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("board", type=Path)
    p.add_argument("encoding", choices=["flow", "flow+facts", "cuts"])
    p.add_argument("--limit", type=float, default=300.0)
    a = p.parse_args(argv)
    n, lines = read_board(a.board)
    t0 = time.monotonic()
    if a.encoding != "cuts":
        board = IsofillModel(n, lines)
        if a.encoding == "flow+facts":
            add_facts(board, lines)
        s = cp_model.CpSolver()
        s.parameters.max_time_in_seconds = a.limit
        s.parameters.num_workers = 1
        status = s.Solve(board.model)
        secs = round(time.monotonic() - t0, 1)
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            grid = [[s.Value(board.x[r, c]) for c in range(n)] for r in range(n)]
            print(
                a.encoding,
                "found",
                secs,
                "s",
                "rules:",
                violations(grid, lines) or "ok",
            )
        else:
            print(a.encoding, s.StatusName(status), secs, "s")
        return
    board = cuts_model(n, lines)
    m, x, h = board.model, board.x, board.holds
    rounds = cuts = 0
    while True:
        rounds += 1
        left = a.limit - (time.monotonic() - t0)
        if left <= 0:
            print(
                "cuts timeout",
                round(time.monotonic() - t0, 1),
                "s",
                rounds,
                "rounds",
                cuts,
                "cuts",
            )
            return
        s = cp_model.CpSolver()
        s.parameters.max_time_in_seconds = left
        s.parameters.num_workers = 1
        status = s.Solve(m)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            print(
                "cuts",
                s.StatusName(status),
                round(time.monotonic() - t0, 1),
                "s",
                rounds,
                "rounds",
                cuts,
                "cuts",
            )
            return
        grid = [[s.Value(x[r, c]) for c in range(n)] for r in range(n)]
        split = False
        for d in range(n):
            cells = [(r, c) for r in range(n) for c in range(n) if grid[r][c] == d]
            comps = components(cells)
            if len(comps) == 1:
                continue
            split = True
            for comp in comps:
                border = {
                    q
                    for (r, c) in comp
                    for q in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1))
                    if 0 <= q[0] < n and 0 <= q[1] < n and q not in comp
                }
                m.AddBoolOr([h[d][p].Not() for p in comp] + [h[d][q] for q in border])
                cuts += 1
        if not split:
            assert all(
                connected(
                    [(r, c) for r in range(n) for c in range(n) if grid[r][c] == d]
                )
                for d in range(n)
            )
            print(
                "cuts found",
                round(time.monotonic() - t0, 1),
                "s",
                rounds,
                "rounds",
                cuts,
                "cuts",
                "rules:",
                violations(grid, lines) or "ok",
            )
            return


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
