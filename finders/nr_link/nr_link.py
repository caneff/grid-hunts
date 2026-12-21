"""Read a drawn Numbered Rooms board from a SudokuMaker link.

`board_from_document(doc)` turns a decoded SudokuMaker document into the board
JSON `docs/research/2026-11-04-numbered-rooms-pro-battenburg/nr_check.py` reads
(`marks`, `pink`, `green`, `digits`, `pencils`, `outside`, `corners`);
`read_board(source)` first reads the document from a link, a short link or a
file holding one (`sudoku_kit.link_codec.read_puzzle`).

The layout is the 11x11 board of the Numbered Rooms links: the 9x9 inside, the
outside clues in the ring around it. Everything the link holds is placed or
refused with a `ValueError` naming it, never dropped.

What a SudokuMaker document carries per cell (read from the app's bundle,
v2026.11.08, and a decoded link):
  - `value` (and `given`): a digit, drawn or given;
  - `candidates`: the centre pencil marks, a bitmask with bit d for digit d;
  - `cornerPencilMarks`: the corner marks, the same bitmask;
  - `colors`: a bitmask of palette indices. The document holds the INDEX, not
    the colour: index i is the user's i-th "marking color", a per-user app
    setting that is not in the link. Cell colours are therefore carried, but
    which index is pink and which is green is an assumption: the app's default
    palette has pink at index 1 and green at index 5.

The Battenburg marks are the "▚" text symbols of a type-2002 constraint, one at
the corner of the four cells it marks (`x = column + 2, y = row + 2` for the
mark `r<row+1>c<column+1>`, counting the ring as the first row and column).
"""

from sudoku_kit.link_codec import read_puzzle

SIDE = 11
INNER = 9
MARK_TEXT = "▚"
# The app's default `markColors`: index 1 is #ec6688 (pink), index 5 is #7dcb88 (green).
DEFAULT_PINK = 1
DEFAULT_GREEN = 5
# Constraint types that change nothing a board holds: standard sudoku, the
# regions map, cosmetic lines.
PLAIN_TYPES = {0, 1, 2000}
CUSTOM_TYPE = 1000
SYMBOLS_TYPE = 2002
# The three custom constraints of the Numbered Rooms links, by definition name.
RULE_NAMES = {"Custom Numbered Rooms", "Frame Rows and Columns", "Frame Corners"}
CELL_KEYS = {"value", "given", "candidates", "cornerPencilMarks", "colors"}
FRAME_CORNERS = {0, SIDE - 1, SIDE * (SIDE - 1), SIDE * SIDE - 1}


def _digits_of(mask):
    return [d for d in range(1, 10) if mask >> d & 1]


def _check_constraints(constraints):
    rooms = False
    for constraint in constraints:
        kind = constraint.get("type")
        if kind in PLAIN_TYPES or kind == SYMBOLS_TYPE:
            continue
        if kind == CUSTOM_TYPE:
            name = (constraint.get("definition") or {}).get("name")
            if name in RULE_NAMES:
                rooms = rooms or name == "Custom Numbered Rooms"
                continue
            raise ValueError(
                f"constraint type 1000 {name!r} is not a Numbered Rooms rule"
            )
        raise ValueError(
            f"constraint type {kind!r} {constraint.get('name')!r} is not read"
        )
    if not rooms:
        raise ValueError("the link holds no Numbered Rooms rule")


def _marks(constraints):
    found = set()
    for constraint in constraints:
        if constraint.get("type") != SYMBOLS_TYPE:
            continue
        params = constraint.get("params") or []
        for point in constraint.get("symbols") or []:
            x, y = point[0], point[1]
            index = point[2] if len(point) > 2 else 0
            style = params[index] if 0 <= index < len(params) else {}
            if style.get("type") != "text" or style.get("text") != MARK_TEXT:
                raise ValueError(
                    f"cosmetic symbol {style!r} at ({x}, {y}) is not a {MARK_TEXT} mark"
                )
            row, col = y - 2, x - 2
            if not (
                isinstance(x, int)
                and isinstance(y, int)
                and 0 <= row < INNER - 1
                and 0 <= col < INNER - 1
            ):
                raise ValueError(
                    f"{MARK_TEXT} mark at ({x}, {y}) is not on a corner inside the 9x9"
                )
            found.add((row, col))
    return sorted(found)


def board_from_document(doc, pink=DEFAULT_PINK, green=DEFAULT_GREEN):
    """The board JSON (a dict) a decoded SudokuMaker document draws.

    Raises ValueError naming anything it cannot place. Keys with nothing to
    hold are left out, as a hand-written board leaves them out.
    """
    if pink == green:
        raise ValueError(f"pink and green are both palette index {pink}")
    puzzle = doc.get("puzzle")
    if not isinstance(puzzle, dict):
        raise ValueError("the document holds no puzzle")
    width, height = puzzle.get("width", 9), puzzle.get("height", 9)
    if (width, height) != (SIDE, SIDE):
        raise ValueError(
            f"the board is {width}x{height}, not the {SIDE}x{SIDE} Numbered Rooms layout"
        )
    cells = puzzle.get("cells") or []
    if len(cells) != SIDE * SIDE:
        raise ValueError(f"the board holds {len(cells)} cells, not {SIDE * SIDE}")
    constraints = puzzle.get("constraints") or []
    _check_constraints(constraints)

    board = {
        "marks": [f"r{r + 1}c{c + 1}" for r, c in _marks(constraints)],
        "pink": [],
        "green": [],
        "digits": {},
        "pencils": {},
        "outside": {},
    }
    for index, cell in enumerate(cells):
        row, col = divmod(index, SIDE)
        if not cell:
            continue
        unknown = set(cell) - CELL_KEYS
        if unknown:
            raise ValueError(f"cell {row},{col} holds unread {sorted(unknown)}")
        ring = row in (0, SIDE - 1) or col in (0, SIDE - 1)
        value = cell.get("value")
        if ring:
            _place_ring(board, index, row, col, cell, value)
        else:
            _place_inner(board, row, col, cell, value, pink, green)
    return {k: v for k, v in board.items() if v}


def _place_ring(board, index, row, col, cell, value):
    where = f"outside cell at ring row {row}, column {col}"
    if index in FRAME_CORNERS:
        raise ValueError(f"the frame corner at row {row}, column {col} holds {cell}")
    extra = {k for k in ("candidates", "cornerPencilMarks", "colors") if cell.get(k)}
    if extra:
        raise ValueError(f"the {where} holds {sorted(extra)}")
    if value is None:
        return
    if row == 0:
        side, i = "T", col
    elif row == SIDE - 1:
        side, i = "B", col
    elif col == 0:
        side, i = "L", row
    else:
        side, i = "R", row
    if not isinstance(value, int) or not 1 <= value <= 9:
        raise ValueError(f"the {where} holds {value!r}, not a digit")
    board["outside"][f"{side}{i}"] = value


def _place_inner(board, row, col, cell, value, pink, green):
    name = f"r{row}c{col}"
    if cell.get("cornerPencilMarks"):
        raise ValueError(
            f"{name} holds corner pencil marks {_digits_of(cell['cornerPencilMarks'])}, "
            "which are not read"
        )
    # Bit 0 is no colour: the app clears a cell whose colours are just bit 0
    # (`removeColor`) and exports `colors & 65534`.
    colors = cell.get("colors", 0) & ~1
    if colors:
        if colors & (colors - 1):
            raise ValueError(f"{name} holds more than one colour (indices {colors:b})")
        index = colors.bit_length() - 1
        if index == pink:
            board["pink"].append(name)
        elif index == green:
            board["green"].append(name)
        else:
            raise ValueError(
                f"{name} holds colour palette index {index}, "
                f"which is neither pink ({pink}) nor green ({green})"
            )
    candidates = cell.get("candidates", 0)
    if candidates & ~0b1111111110:
        raise ValueError(f"{name} holds centre pencil marks outside 1-9 ({candidates})")
    if value is not None:
        if not isinstance(value, int) or not 1 <= value <= 9:
            raise ValueError(f"{name} holds {value!r}, not a digit")
        if candidates:
            raise ValueError(
                f"{name} holds the digit {value} and centre pencil marks "
                f"{_digits_of(candidates)}"
            )
        board["digits"][name] = value
    elif candidates:
        board["pencils"][name] = "".join(map(str, _digits_of(candidates)))


def read_board(source, pink=DEFAULT_PINK, green=DEFAULT_GREEN):
    """The board JSON drawn by `source`: a link, a short link, or a file holding one."""
    return board_from_document(read_puzzle(source), pink, green)
