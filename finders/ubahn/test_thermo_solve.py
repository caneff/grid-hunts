"""`thermo_solve._read`, the board reader of the slow-thermometer solver."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# isort: split
import thermo_solve

# An 8x8 board in Penpa+'s cell indices, as the bridge sends it: 2 margin cells
# each side, then four strips, so the first grid cell is at (6, 6) on a
# 16-wide table.
NX0, G = 16, 6
SKIPPED = "a thermometer on grid cells was skipped"


def board(thermo):
    return {"nx": 12, "ny": 12, "nx0": NX0, "thermo": thermo}


def number_cell(line_at, strip):
    """The number cell of row `line_at` on strip `strip` (3 is the innermost)."""
    return (2 + strip) + (G + line_at) * NX0


def test_a_thermometer_reaching_a_grid_cell_is_skipped_with_a_warning():
    bulb, tip = number_cell(0, 3), number_cell(1, 3)
    on_grid = G + G * NX0
    *_, about = thermo_solve._read(board([[bulb, tip], [bulb, on_grid]]))
    assert about["thermos"] == 1
    assert about["warnings"].count(SKIPPED) == 1
    *_, about = thermo_solve._read(board([[bulb, tip]]))
    assert about["thermos"] == 1
    assert SKIPPED not in about["warnings"]
