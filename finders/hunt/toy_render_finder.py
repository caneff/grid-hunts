"""Toy finder with `render`, for the `hunt render DIR` test (#490, #119).

Same rule as toy_finder.py, plus a `render` that draws the shading.
toy_finder.py stays render-less so a test can check that `render DIR` refuses it.

    uv run finders/hunt/toy_render_finder.py --out DIR --seeds START:END
    uv run finders/hunt/toy_render_finder.py render DIR
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from driver import run
from render import GridCanvas
from toy_finder import SIDE, ToyFinder


class ToyRenderFinder(ToyFinder):
    def render(self, candidate):
        if os.environ.get("TOY_RENDER_FAIL"):
            raise RuntimeError("simulated transient render failure")
        canvas = GridCanvas(SIDE, SIDE, cell=20, margin=4)
        for i, cell in enumerate(candidate):
            if cell:
                canvas.shade_cell(i // SIDE, i % SIDE, (0, 0, 0))
        canvas.box_lines(box_rows=SIDE, box_cols=SIDE)
        return canvas.image


if __name__ == "__main__":
    sys.exit(run(ToyRenderFinder(), sys.argv[1:]))
