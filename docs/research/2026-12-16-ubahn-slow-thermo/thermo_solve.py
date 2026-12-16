"""Solve a U-Bahn board whose outside numbers carry slow thermometers
(2026-12-16).

The board comes as Penpa+ draws it: `pu.nx`, `pu.ny`, `pu.nx0` and, from the
question and solution layers, `thermo` (lists of cell indices, bulb first) and
`number` (index -> [text, style, ...]). The layout is `finders/ubahn/penpa.py`'s
with no blank strip: four strips above and left of the grid, from the outside
in cross, branch, straight, turn; index = x + y * nx0 with the table's first
cell at (2, 2).

Rules held: every thermometer is slow (each number equal to or above the one
before it, the bulb lowest); a digit typed in a number cell is a given.

The answer: how many networks (up to a cap), and when more than one, the
outside numbers and edges every network shares, found by one solve per fact
still seen with a single value.

    uv run thermo_solve.py BOARD.json        # prints the answer as JSON
"""

import json
import sys
import time
from itertools import pairwise
from pathlib import Path

from ortools.sat.python import cp_model

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "finders" / "ubahn"))
# isort: split
import model
import network

MARGIN = 2
STRIP_KINDS = (network.CROSS, network.BRANCH, network.STRAIGHT, network.TURN)
STRIPS = len(STRIP_KINDS)
COUNT_CAP = 50
TIME_LIMIT = 20.0


class Board:
    """Penpa+'s cell indices read as number cells and grid cells."""

    def __init__(self, nx, ny, nx0):
        self.nx0 = nx0
        self.rows, self.cols = ny - STRIPS, nx - STRIPS
        self.g = MARGIN + STRIPS

    def number_cell(self, index):
        """('r', row, kind) or ('c', col, kind), or None when the index is no
        number cell."""
        x, y = index % self.nx0, index // self.nx0
        g = self.g
        if MARGIN <= x < g and g <= y < g + self.rows:
            return ("r", y - g, STRIP_KINDS[x - MARGIN])
        if g <= x < g + self.cols and MARGIN <= y < g:
            return ("c", x - g, STRIP_KINDS[y - MARGIN])
        return None

    def index(self, cell):
        r, c = cell
        return self.g + c + (self.g + r) * self.nx0

    def number_cells(self):
        g = self.g
        out = []
        for y in range(MARGIN, g + self.rows):
            for x in range(MARGIN, g + self.cols):
                i = x + y * self.nx0
                if self.number_cell(i) is not None:
                    out.append(i)
        return out


def _cells_of(board, line, i):
    if line == "r":
        return [(i, c) for c in range(board.cols)]
    return [(r, i) for r in range(board.rows)]


def _solve(m, time_limit, workers):
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_workers = workers
    status = solver.Solve(m)
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return "found", solver
    if status == cp_model.INFEASIBLE:
        return "infeasible", None
    return "timeout", None


def solve(board_json, *, cap=COUNT_CAP, time_limit=TIME_LIMIT, workers=1):
    start = time.monotonic()
    board = Board(board_json["nx"], board_json["ny"], board_json["nx0"])
    warnings = []

    built = model.build(board.rows, board.cols, "flow")
    m = built.m
    count = {}
    for i in board.number_cells():
        line, at, kind = board.number_cell(i)
        cells = _cells_of(board, line, at)
        var = m.new_int_var(0, len(cells), f"n{i}")
        m.add(var == sum(built.kind[cell, kind] for cell in cells))
        count[i] = var

    givens = {}
    for key, value in board_json.get("number", {}).items():
        i = int(key)
        text = str(value[0]).strip()
        if i in count and text.isdigit():
            givens[i] = int(text)
            m.add(count[i] == int(text))

    thermos = []
    for thermo in board_json.get("thermo", []):
        cells = [int(i) for i in thermo]
        off = [i for i in cells if i not in count]
        if off:
            warnings.append(
                f"thermometer {cells}: cells {off} are not number cells; skipped"
            )
            continue
        thermos.append(cells)
        for a, b in pairwise(cells):
            m.add(count[a] <= count[b])

    covered = {i for t in thermos for i in t} | set(givens)
    uncovered = [
        i for i in count if board.number_cell(i)[2] == network.TURN and i not in covered
    ]
    if uncovered:
        warnings.append(f"{len(uncovered)} turn number cells are on no thermometer")

    facts = {("n", i): var for i, var in count.items()}
    facts.update({("e", e): var for e, var in built.edge.items()})
    seen = {key: set() for key in facts}

    def record(solver):
        for key, var in facts.items():
            seen[key].add(solver.Value(var))

    status, solver = _solve(m, time_limit, workers)
    result = {
        "rows": board.rows,
        "cols": board.cols,
        "thermos": len(thermos),
        "givens": len(givens),
        "warnings": warnings,
    }
    if status != "found":
        result.update(status=status, count=0 if status == "infeasible" else None)
        result["seconds"] = round(time.monotonic() - start, 2)
        return result
    record(solver)
    first = {key: solver.Value(var) for key, var in facts.items()}

    # Forced facts: try to move each fact off the one value seen so far.
    unknown = []
    for key, var in facts.items():
        if len(seen[key]) > 1:
            continue
        (value,) = seen[key]
        lit = m.new_bool_var(f"off{key}")
        m.add(var != value).only_enforce_if(lit)
        m.clear_assumptions()
        m.add_assumptions([lit])
        s, solver = _solve(m, time_limit, workers)
        if s == "found":
            record(solver)
        elif s == "timeout":
            unknown.append(key)
    m.clear_assumptions()

    forced_numbers = {
        str(i): first["n", i]
        for i in count
        if len(seen["n", i]) == 1 and ("n", i) not in unknown
    }
    forced_edges = [
        sorted((board.index(a), board.index(b)))
        for (a, b) in built.edge
        if len(seen["e", (a, b)]) == 1
        and ("e", (a, b)) not in unknown
        and first["e", (a, b)]
    ]
    unknown_edges = [k for k in unknown if k[0] == "e"]
    forced_blank_edges = sum(
        1
        for e in built.edge
        if len(seen["e", e]) == 1 and ("e", e) not in unknown and not first["e", e]
    )

    # Count networks: forbid each one found on its edges, up to the cap.
    edges = list(built.edge)
    networks = 0
    count_status = "exact"
    while networks < cap:
        s, solver = _solve(m, time_limit, workers)
        if s == "infeasible":
            break
        if s == "timeout":
            count_status = "timeout"
            break
        networks += 1
        on = [built.edge[e] for e in edges if solver.Value(built.edge[e])]
        off = [built.edge[e] for e in edges if not solver.Value(built.edge[e])]
        m.add_bool_or([v.Not() for v in on] + off)
    else:
        count_status = "capped"

    result.update(
        status="found",
        count=networks,
        count_status=count_status,
        forced_numbers=forced_numbers,
        forced_edges=forced_edges,
        forced_blank_edges=forced_blank_edges,
        unknown_facts=len(unknown),
        unknown_edges=len(unknown_edges),
        seconds=round(time.monotonic() - start, 2),
    )
    return result


def main(argv):
    board = json.loads(Path(argv[1]).read_text())
    print(json.dumps(solve(board), indent=1))


if __name__ == "__main__":
    main(sys.argv)
