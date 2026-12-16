"""An empty U-Bahn board as a Penpa+ solve link (2026-12-16):
`finders/ubahn/penpa.py`'s layout with no number shown, no blank strip, solid
grid lines and no answer check. Penpa+ reads this payload layout only as a
solve link: under `m=edit` it drops every cell, icon and divider. So
`mint_edit_link.mjs` opens it and has Penpa+ write the edit link.

    uv run blank_board.py [ROWS COLS] | node mint_edit_link.mjs > board-link.txt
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
    plain_grid = penpa._MODE["grid"]
    lines[2] = f'{penpa._json(plain_grid)}~"line"~["1",3]'
    lines[7] = penpa._json(dict.fromkeys(penpa.CHECK_FLAGS, False))
    mode = json.loads(lines[11])
    mode["grid"] = plain_grid
    lines[11] = penpa._json(mode)
    packed = penpa.deflate_base64(penpa.abbreviate("\n".join(lines)))
    return f"{penpa.PAGE}#m=solve&p={packed}"


if __name__ == "__main__":
    rows, cols = (int(v) for v in sys.argv[1:3]) if len(sys.argv) > 2 else (6, 6)
    print(link(rows, cols))
