"""`SatIsofill` counts every 4x4 isofill grid, 2,808, the count the distance
encoding and the CP-SAT flow model gave, with no lazy cut fired: the cuts
alone would also reach 2,808, so zero cuts shows the propagator refused
every disconnected region. Each grid passes `rules.py`, which shares no code
with the solver."""

import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from rules import violations
from sat_model import SatIsofill


def main():
    board = SatIsofill(4)
    deadline = time.monotonic() + 120
    grids = 0
    while True:
        grid = board.solve(deadline)
        assert grid is not None, "out of time"
        if grid is False:
            break
        assert not violations([list(r) for r in grid], []), grid
        grids += 1
        board.forbid(grid)
    assert grids == 2808, grids
    assert board.cuts == 0, board.cuts
    print(f"ok: {grids} grids, complete, no lazy cut")


if __name__ == "__main__":
    main()
