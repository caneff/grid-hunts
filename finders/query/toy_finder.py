"""Toy finder for the board-question driver's own suite (spec #65, #94): one
row of distinct digits.

Not a real finder rule: it exists so `test_query.py` can drive `query.py` end
to end on a model small enough to reason about by hand. The board file is
JSON:

    {"width": 3, "clues": [[0, 1]], "hold_after_builds": 1, "mint_fails": true,
     "hard_without": [0, 1], "counts": true, "count_clash": true}

A row of `width` cells, each 1..width, all different; each clue `[i, d]`
pins cell i to digit d. `hold_after_builds` (optional) makes every `build`
after that many sleep for a minute, so a test can kill a run between two
questions. `hard_without` (optional) names a clue: a `build` that leaves it
out also carries a market-split puzzle no short time limit solves, so a test
can time out one solve while the others finish. `counts` (optional) gives the
toy a `counts` hook: `evens`, the cells holding an even digit, and `weighted`,
the sum of (i + 1) times cell i; `count_clash` also names a count `c0`, a
variable's name. A marked clue's cell is shaded. The toy has no `link` hook
unless `mint_fails` is set, when it has one that always raises, standing in
for a mint that fails.
"""

import json
import random
import time

from ortools.sat.python import cp_model

MARKED_TINT = (120, 200, 255)


def add_market_split(m, rows=6, picks=50):
    """0/1 picks that must hit half of every row's total: hard for CP-SAT."""
    rng = random.Random(0)
    chosen = [m.NewBoolVar(f"split{j}") for j in range(picks)]
    for _ in range(rows):
        weights = [rng.randrange(100) for _ in chosen]
        m.Add(
            sum(w * x for w, x in zip(weights, chosen, strict=True))
            == sum(weights) // 2
        )


class ToyRow:
    def __init__(self, board):
        self.width = board["width"]
        self.clues = [tuple(clue) for clue in board["clues"]]
        self.size = (1, self.width)
        self._hold_after = board.get("hold_after_builds")
        self._builds = 0
        self._hard_without = tuple(board.get("hard_without", ()))
        if board.get("mint_fails"):
            self.link = self.failing_link
        if board.get("counts"):
            self.counts = self.toy_counts
        self._clash = board.get("count_clash", False)

    def build(self, clues):
        self._builds += 1
        if self._hold_after is not None and self._builds > self._hold_after:
            time.sleep(60)
        m = cp_model.CpModel()
        cells = {
            f"c{i}": m.NewIntVar(1, self.width, f"c{i}") for i in range(self.width)
        }
        m.AddAllDifferent(cells.values())
        for i, digit in clues:
            m.Add(cells[f"c{i}"] == digit)
        if self._hard_without and self._hard_without not in clues:
            add_market_split(m)
        return m, cells

    def cell_of(self, name):
        return 0, int(name.removeprefix("c"))

    def draw(self, canvas, solution, marked=()):
        for k in marked:
            canvas.shade_cell(0, self.clues[k][0], MARKED_TINT)
        canvas.box_lines(1, self.width)
        if solution is not None:
            for i in range(self.width):
                canvas.digit(0, i, solution[f"c{i}"])

    def toy_counts(self, model, variables):
        odd = []
        for i in range(self.width):
            parity = model.NewIntVar(0, 1, f"parity{i}")
            model.AddModuloEquality(parity, variables[f"c{i}"], 2)
            odd.append(parity)
        counts = {
            "evens": self.width - sum(odd),
            "weighted": sum((i + 1) * variables[f"c{i}"] for i in range(self.width)),
        }
        if self._clash:
            counts["c0"] = counts["evens"]
        return counts

    def failing_link(self, solution):
        raise OSError("mint refused: the toy's injected failure")


def load(board_path):
    return ToyRow(json.loads(board_path.read_text()))
