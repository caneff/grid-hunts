"""An empty U-Bahn board as a Penpa+ edit link, to draw slow thermometers on
(2026-12-16): `finders/ubahn/penpa.py`'s layout with no number shown and no
blank strip, opening in the question layer with the thermometer tool.

    uv run blank_board.py [ROWS COLS] > board-link.txt
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "finders" / "ubahn"))
# isort: split
import penpa

TITLE = "U-Bahn: slow thermometers"
RULES = (
    "Draw a totally connected loop network through the centers of some "
    "cells, which may branch or turn, but may not have any dead ends."
    "\n"
    "A number outside the grid says how many cells of the kind beside it "
    "(from the outside in: cross, branch, straight, turn) the row or column holds."
    "\n"
    "Along a thermometer the numbers never decrease from the bulb."
)


def link(rows, cols):
    text = penpa.payload(
        rows, cols, frozenset(), hybrid=penpa.Hybrid(frozenset(), frozenset())
    )
    lines = text.split("\n")
    header = lines[0].split(",")
    header[15] = "Title: " + penpa._escape(TITLE)
    header[18] = penpa._escape(RULES)
    lines[0] = ",".join(header)
    mode = json.loads(lines[11])
    mode["qa"] = "pu_q"
    mode["pu_q"]["edit_mode"] = "special"
    lines[11] = penpa._json(mode)
    packed = penpa.deflate_base64(penpa.abbreviate("\n".join(lines)))
    return f"{penpa.PAGE}#m=edit&p={packed}"


if __name__ == "__main__":
    rows, cols = (int(v) for v in sys.argv[1:3]) if len(sys.argv) > 2 else (6, 6)
    print(link(rows, cols))
