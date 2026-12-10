"""The hybrid rules read straight off a network, with no solver (#782):
U-Bahn with Choco-Banana laid over the grid cells and the number cells.

The board is the grid plus strips of number cells above it and to its left,
one strip per kind. A cell is `(r, c)`: a grid cell has both at 0 or more, as
in `network.py`; `(r, -k)` is row r's number cell in strip k and `(-k, c)` is
column c's, strip 1 the innermost. From the inside out the strips count turn,
straight, branch, cross, the reverse of `STRIP_ORDER`, so strip k counts
`STRIP_KIND[k - 1]`; the blank strip is the optional fifth. The corner where both are
negative holds the icon cells and the area off the board, and no cell of it
is on the board.

Rules as Chris ruled them: spec #781.
"""

import re
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import network

# What a grid cell of each kind is worth. A number cell is worth its outside
# number.
KIND_VALUE = {
    network.BLANK: 0,
    network.TURN: 1,
    network.STRAIGHT: 2,
    network.BRANCH: 3,
    network.CROSS: 4,
}


# The strip-kind order of the link and the fixture: the kinds outermost
# strip first (Chris's ruling, #774). The one statement of it: everything
# that maps a strip to a kind reads it, through `STRIP_KIND`.
STRIP_ORDER = (network.CROSS, network.BRANCH, network.STRAIGHT, network.TURN)
# The kind each strip counts, strip 1 (innermost) first; the blank strip is
# the optional fifth.
STRIP_KIND = (*reversed(STRIP_ORDER), network.BLANK)

# The cross icon's four flags are [right, down, left, up] (docs/research/2026-10-10-u-bahn-penpa-link.md § 1.5).
# Per kind, the icon beside a row of outside numbers and beside a column of
# them. The turn's icon sits in the one cell the innermost row and column
# share, and reaches left and up, toward both strips (#208).
ICONS = {
    "cross": ([1, 1, 1, 1], [1, 1, 1, 1]),
    "branch": ([1, 1, 1, 0], [1, 1, 0, 1]),
    "straight": ([1, 0, 1, 0], [0, 1, 0, 1]),
    "turn": ([0, 0, 1, 1], [0, 0, 1, 1]),
}
BLANK_ICON = "□"  # a number's text: a blank cell has no arm to draw


def strips(blank_strip=False):
    """How many strips of number cells each side has."""
    return 5 if blank_strip else 4


class Conditions(NamedTuple):
    """What a hybrid grid is asked to meet: the board, the circled cells,
    the kind-count condition (a `network.Exactly`, or None), whether the
    blank strip is on, the fewest banana regions it may have (0 asks for
    none), how many valid circles on number cells it holds at least (#794),
    the windows that carry a Battenberg marking, each by its top-left cell,
    and whether the negative constraint is on: no checkerboard window but
    the marked ones (spec #20)."""

    rows: int
    cols: int
    circles: frozenset = frozenset()
    exactly: network.Exactly | None = None
    blank_strip: bool = False
    min_bananas: int = 0
    number_circles: int = 0
    battenberg: frozenset = frozenset()
    battenberg_only: bool = False

    def asked(self):
        """The fields asked for, in field order: each condition set away
        from its default, the board's size aside. An engine takes these
        conditions when each is in its `TAKES`."""
        return tuple(
            field
            for field, default in self._field_defaults.items()
            if getattr(self, field) != default
        )

    def not_taken(self, takes):
        """The fields asked for (`asked`) that are not in `takes`, an
        engine's `TAKES`: the one test of whether an engine takes these
        conditions."""
        return [field for field in self.asked() if field not in takes]

    def asking(self, number_circles=None, battenberg=None, battenberg_only=None):
        """These conditions with the number of circles on number cells, the
        marked windows (any iterable of them) or the negative constraint
        changed, whichever is given and nothing else: the one place a search
        derives the conditions of its next step."""
        changes = {}
        if number_circles is not None:
            changes["number_circles"] = number_circles
        if battenberg is not None:
            changes["battenberg"] = frozenset(battenberg)
        if battenberg_only is not None:
            changes["battenberg_only"] = battenberg_only
        return self._replace(**changes)


class Sampled(NamedTuple):
    """An engine's grid for a seed: `status` is "found" with the network, or
    "infeasible" (no grid meets the conditions) or "timeout" with None."""

    status: str
    network: frozenset | None


class Classified(NamedTuple):
    """An engine's classification of a set of conditions, in the uniqueness
    check's words: "infeasible" for no grid, "unique" for exactly one,
    "not_unique" for more, "timeout" when the time limit was reached.
    `network` is the first grid found, or None when there is none."""

    status: str
    network: frozenset | None


def number_cells(rows, cols, blank_strip=False):
    """{number cell: (the kind it counts, the grid cells it counts over)},
    every row's then every column's, strip by strip."""
    lines = {}
    for k in range(1, strips(blank_strip) + 1):
        for r in range(rows):
            lines[r, -k] = (STRIP_KIND[k - 1], [(r, c) for c in range(cols)])
        for c in range(cols):
            lines[-k, c] = (STRIP_KIND[k - 1], [(r, c) for r in range(rows)])
    return lines


def values(net, rows, cols, blank_strip=False):
    """{cell: its value} for every cell of the board: the grid cells, then
    each row's and each column's number cells. Only for a network with no
    dead end."""
    kinds = network.kind_grid(net, rows, cols)
    row_numbers, col_numbers = network.outside_numbers(net, rows, cols)
    depth = strips(blank_strip)
    board = {
        (r, c): KIND_VALUE[kinds[r * cols + c]]
        for r in range(rows)
        for c in range(cols)
    }
    for k in range(1, depth + 1):
        board.update({(r, -k): row_numbers[r][STRIP_KIND[k - 1]] for r in range(rows)})
        board.update({(-k, c): col_numbers[c][STRIP_KIND[k - 1]] for c in range(cols)})
    return board


def cell_name(cell):
    """A cell as the reasons name it: `r2c3` for a grid cell, `r2:turn` for
    row 2's turn number cell, `c3:cross` for column 3's cross number cell."""
    r, c = cell
    if r < 0:
        return f"c{c + 1}:{network.KIND_NAMES[STRIP_KIND[-r - 1]]}"
    if c < 0:
        return f"r{r + 1}:{network.KIND_NAMES[STRIP_KIND[-c - 1]]}"
    return f"r{r + 1}c{c + 1}"


def parse_cell(text):
    """The cell `cell_name` writes as `text`. Raises ValueError, naming what
    is wrong."""
    match = re.fullmatch(r"r([1-9][0-9]*)c([1-9][0-9]*)", text)
    if match:
        return int(match[1]) - 1, int(match[2]) - 1
    match = re.fullmatch(r"([rc])([1-9][0-9]*):([a-z]+)", text)
    if not match:
        raise ValueError(f"a cell is rKcK, rK:KIND or cK:KIND, got {text!r}")
    axis, number, name = match.groups()
    if name not in network.KIND_NAMES:
        raise ValueError(
            f"no kind named {name!r}: a number cell counts "
            f"{', '.join(network.KIND_NAMES)}"
        )
    strip = -STRIP_KIND.index(network.KIND_NAMES.index(name)) - 1
    return (int(number) - 1, strip) if axis == "r" else (strip, int(number) - 1)


def regions(board):
    """The board's regions, each a frozenset of cells: the orthogonally
    connected sets of cells whose values share a parity. A cell that is not
    on the board (an icon cell, the area off it) joins nothing, so it is a
    wall. In reading order of each region's first cell."""
    found = []
    seen = set()
    for start in sorted(board):
        if start in seen:
            continue
        parity = board[start] % 2
        region = set()
        stack = [start]
        while stack:
            cell = stack.pop()
            if cell in region or cell not in board or board[cell] % 2 != parity:
                continue
            region.add(cell)
            stack += neighbours(cell)
        seen |= region
        found.append(frozenset(region))
    return found


def bananas(board):
    """The board's banana regions: its regions of odd values, in `regions`'
    order."""
    return [region for region in regions(board) if board[min(region)] % 2]


def valid_circles(board):
    """The cells a circle could sit on, sorted: every cell, grid cell or
    number cell, whose value is the number of cells of its region."""
    return sorted(
        cell
        for region in regions(board)
        for cell in region
        if board[cell] == len(region)
    )


def number_cell_circles(board):
    """The number cells among `valid_circles`: a grid cell that is a valid
    circle is not one of them."""
    return [cell for cell in valid_circles(board) if min(cell) < 0]


def board_cells(rows, cols, blank_strip=False):
    """Every cell of the board, a set: its grid cells and its number cells."""
    return set(number_cells(rows, cols, blank_strip)) | {
        (r, c) for r in range(rows) for c in range(cols)
    }


def window_cells(window):
    """The four cells of the window named by its top-left cell, in reading
    order."""
    r, c = window
    return [(r, c), (r, c + 1), (r + 1, c), (r + 1, c + 1)]


def neighbours(cell):
    """The four cells that share an edge with `cell`, on the board or not:
    up, right, down, left."""
    r, c = cell
    return [(r - 1, c), (r, c + 1), (r + 1, c), (r, c - 1)]


def windows(board):
    """Every window of the board, sorted: each cell that has the three cells
    to its right, below it and below right on the board with it."""
    return sorted(
        cell for cell in board if all(held in board for held in window_cells(cell))
    )


def checkerboard_windows(board):
    """The board's checkerboard windows, sorted: each window whose diagonal
    cells share a parity of value and whose side-by-side pairs differ."""
    found = []
    for window in windows(board):
        a, b, c, d = (board[cell] % 2 for cell in window_cells(window))
        if a == d and b == c and a != b:
            found.append(window)
    return found


def off_board(window, board):
    return next((cell for cell in window_cells(window) if cell not in board), None)


def marking_off_board(window, board):
    """The reason a Battenberg marking's window is not wholly on the board,
    naming the cell that is off it, or None when all four cells are on it."""
    off = off_board(window, board)
    if off is None:
        return None
    return (
        f"Battenberg marking at {cell_name(window)}: {cell_name(off)} is off the board"
    )


def parse_windows(text, rows, cols, blank_strip=False):
    """The windows `text` names, each by its top-left cell, a frozenset.
    Raises ValueError on a name `parse_cell` refuses, and on a window that is
    not wholly on the board, naming the cell that is off it."""
    board = board_cells(rows, cols, blank_strip)
    found = set()
    for name in text.split():
        window = parse_cell(name)
        off = off_board(window, board)
        if off is not None:
            strip = "" if blank_strip else ", no blank strip"
            raise ValueError(
                f"window {name} is not wholly on the {rows}x{cols} board{strip}: "
                f"{cell_name(off)} is off it"
            )
        found.add(window)
    return frozenset(found)


def parse_circles(text, rows, cols, blank_strip=False):
    """The circled cells `text` names, a frozenset. Raises ValueError on a
    name `parse_cell` refuses, and on a cell that is not on the board, naming
    it (see `check_circles`)."""
    found = frozenset(parse_cell(name) for name in text.split())
    check_circles(found, rows, cols, blank_strip)
    return found


def check_circles(circles, rows, cols, blank_strip=False):
    """Raises ValueError naming the first of `circles` that is not on the
    board: the one refusal of an off-board circle, for every finder and
    brute."""
    board = board_cells(rows, cols, blank_strip)
    for cell in sorted(circles):
        if cell not in board:
            strip = "" if blank_strip else ", no blank strip"
            raise ValueError(
                f"circle {cell_name(cell)} is off the {rows}x{cols} board{strip}"
            )


def check_min_bananas(asked):
    """Raises ValueError unless `asked`, a `--min-bananas` value, is None or
    1 or more: the one refusal of it, for the hybrid finder and brute."""
    if asked is not None and asked < 1:
        raise ValueError(f"--min-bananas takes 1 or more, got {asked}")


def _box(region):
    top, left = (min(cell[i] for cell in region) for i in (0, 1))
    bottom, right = (max(cell[i] for cell in region) for i in (0, 1))
    return top, left, bottom - top + 1, right - left + 1


def failures(net, asked):
    """Every reason these edges are not a hybrid grid meeting `asked`, a
    `Conditions`, [] when they are one. A set of edges that is no U-Bahn
    network fails on that alone; a network then answers for each region and
    each circle: an even region is a rectangle, an odd region is not, and a
    circled cell's value is its region's size. Then a grid with fewer than
    `min_bananas` banana regions fails on their number, and so does one with
    fewer than `number_circles` valid circles on number cells. Then each
    Battenberg marking, a window of `battenberg`, answers by its window: it is
    wholly on the board and a checkerboard window. With `battenberg_only`, the
    negative constraint, every checkerboard window that has no marking is a
    reason too. Last, the `exactly` condition, if any, is on the board and
    holds."""
    rows, cols, blank_strip = asked.rows, asked.cols, asked.blank_strip
    circles, exactly, battenberg = asked.circles, asked.exactly, asked.battenberg
    broken = network.why_not_network(net, rows, cols)
    if broken:
        return [broken]
    board = values(net, rows, cols, blank_strip)
    found = regions(board)
    reasons = []
    for region in found:
        name = cell_name(min(region))
        top, left, height, width = _box(region)
        full = len(region) == height * width
        if board[min(region)] % 2:
            if full:
                reasons.append(f"banana at {name} is a {height}x{width} rectangle")
        elif top < 0 and left < 0:
            # The box reaches from one side's number cells to the other's, so
            # it holds the corner, where no cell is on the board.
            reasons.append(f"chocolate at {name} would need an icon cell")
        elif not full:
            reasons.append(
                f"chocolate at {name} is not a rectangle: "
                f"{len(region)} cells in a {height}x{width} box"
            )
    size = {cell: len(region) for region in found for cell in region}
    for cell in sorted(circles):
        if cell not in board:
            reasons.append(f"circle off the board: {cell}")
        elif board[cell] != size[cell]:
            reasons.append(
                f"circle at {cell_name(cell)}: value {board[cell]}, "
                f"region of {size[cell]} cells"
            )
    count = len(bananas(board))
    if count < asked.min_bananas:
        reasons.append(
            f"{count} banana region{'' if count == 1 else 's'}, "
            f"fewer than the {asked.min_bananas} asked for"
        )
    held = len(number_cell_circles(board))
    if held < asked.number_circles:
        reasons.append(
            f"{held} valid circles on number cells, fewer than {asked.number_circles}"
        )
    checkerboards = checkerboard_windows(board)
    for window in sorted(battenberg):
        off = marking_off_board(window, board)
        if off is not None:
            reasons.append(off)
        elif window not in checkerboards:
            reasons.append(
                f"Battenberg marking at {cell_name(window)}: not a checkerboard window"
            )
    if asked.battenberg_only:
        reasons += [
            f"checkerboard window at {cell_name(window)} has no Battenberg marking"
            for window in checkerboards
            if window not in battenberg
        ]
    if exactly:
        reasons += filter(None, [exactly.why_not(net, rows, cols)])
    return reasons


def why_not_hybrid(net, asked):
    """Why these edges are not a hybrid grid meeting `asked`, a `Conditions`,
    or "" when they are one: the first of `failures`."""
    return next(iter(failures(net, asked)), "")


def icon_arms(cell):
    """The (north, east, south, west) arms of the piece the icon cell at
    `cell` shows, or None when it is no icon cell: the head of a strip, in
    the strip's last row or column before the grid. The blank strip's icon
    has no arm."""
    r, c = cell
    if -1 not in (r, c) or max(r, c) >= 0:
        return None
    name = network.KIND_NAMES[STRIP_KIND[-min(r, c) - 1]]
    if name == "blank":
        return (0, 0, 0, 0)
    right, down, left, up = ICONS[name][0 if c == -1 else 1]
    return (up, right, down, left)


def _icon(cell):
    cell_arms = icon_arms(cell)
    if cell_arms is None:
        return ""
    return network.DRAWN[cell_arms] if any(cell_arms) else BLANK_ICON


def drawing(net, rows, cols, circles=(), blank_strip=False):
    """The board as one string per board row: a number cell as its value, a
    grid cell as its kind, an icon cell as the kind its strip counts, and a
    circled cell in brackets. Only for a network with no dead end."""
    board = values(net, rows, cols, blank_strip)
    depth = strips(blank_strip)
    width = max(len(str(v)) for v in board.values())
    circled = set(circles)

    def drawn(cell):
        left, right = "()" if cell in circled else "  "
        if min(cell) < 0:
            text = str(board[cell]) if cell in board else _icon(cell)
            return f"{left}{text:^{width}}{right}"
        _, east, _, west = cell_arms = network.arms(net, cell)
        if cell not in circled:
            left, right = " ─"[west], " ─"[east]
        piece = network.DRAWN[cell_arms]
        return f"{left}{piece:{' ─'[west]}>{width}}{right}"

    return [
        "".join(drawn((r, c)) for c in range(-depth, cols)).rstrip()
        for r in range(-depth, rows)
    ]
