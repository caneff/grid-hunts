"""The isofill + greatest-line finder's entry for board questions:
`finders/query/query.py isofill_greatest BOARD QUESTION... --out DIR`.

BOARD is a board file as `board.py` reads it. The clues are its greatest
lines; variables are the digits, named by cell (`r1c1`). `draw` puts each
line through its cells' centres in red, a marked line (`drop-one`) in a
second colour, and the solution's digits with each region tinted.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from board import cell_name, parse_cell, read_board
from model import IsofillModel

LINE_COLOR = (235, 90, 90)
DROP_COLOR = (60, 120, 220)
TINTS = [
    (255, 255, 255),
    (230, 230, 230),
    (255, 236, 200),
    (255, 250, 190),
    (215, 240, 210),
    (205, 230, 250),
    (225, 215, 245),
    (250, 215, 230),
    (210, 245, 240),
    (240, 225, 205),
]


class IsofillQuery:
    def __init__(self, n, lines):
        self.n = n
        self.size = (n, n)
        self.clues = list(lines)

    def build(self, clues):
        board = IsofillModel(self.n, clues)
        return board.model, board.variables()

    def cell_of(self, name):
        return parse_cell(name)

    def draw(self, canvas, solution, marked=()):
        n = self.n
        if solution is not None:
            for r in range(n):
                for c in range(n):
                    canvas.shade_cell(r, c, TINTS[solution[cell_name((r, c))] % 10])
        width = max(2, canvas.cell // 8)
        for k, line in enumerate(self.clues):
            color = DROP_COLOR if k in marked else LINE_COLOR
            for a in line:
                for b in line:
                    if a < b and abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1:
                        canvas.path([a, b], color, width)
        canvas.box_lines(1, 1)
        if solution is not None:
            for r in range(n):
                for c in range(n):
                    canvas.digit(r, c, solution[cell_name((r, c))])


def load(board_path):
    return IsofillQuery(*read_board(Path(board_path)))
