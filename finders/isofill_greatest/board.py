"""The board file of an isofill board with greatest lines, and cell names.

    {"size": 10, "lines": [["r3c1", "r4c1", "r4c2"], ...]}

`size` is the side n of an n x n board holding the digits 0..n-1, so n
regions of n cells. Each line is its cells, named `rRcC` from r1c1. A line
is a set of cells: the greatest-line rule reads which cells are on it and
nothing else, so a branch drawn off a line (a T) is just more cells of that
line. A line has at least three cells, all different, on the board and
orthogonally connected. Two lines may share a cell only when it is an end of
both (Chris, 2026-11-28: new lines may share an end with another line).

A line's ends come from its drawn order: each cell joins the cell before it
when they touch, and otherwise the earlier cell it touches (a branch, as a T
is drawn); an end is a cell joined to one other.
"""

import json
import re

CELL = re.compile(r"r(\d+)c(\d+)")


def parse_cell(name):
    """`r3c1` as (2, 0). A ValueError names a name that is not `rRcC`."""
    match = CELL.fullmatch(name)
    if not match:
        raise ValueError(f"{name!r} is not a cell name like r3c1")
    return int(match[1]) - 1, int(match[2]) - 1


def cell_name(cell):
    return f"r{cell[0] + 1}c{cell[1] + 1}"


def neighbours(cell):
    """The four cells orthogonally next to `cell`, on the board or not."""
    r, c = cell
    return (r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)


def walk(start, cells):
    """The cells of `cells` reached from `start`, breadth first, so each
    touches an earlier one."""
    order, seen = [start], {start}
    for cell in order:
        for q in neighbours(cell):
            if q in cells and q not in seen:
                seen.add(q)
                order.append(q)
    return tuple(order)


def connected(cells):
    cells = set(cells)
    return len(walk(next(iter(cells)), cells)) == len(cells)


def _adjacent(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1


def ends(line):
    """The cells of `line` joined to only one other, read from drawn order
    (module docstring)."""
    degree = dict.fromkeys(line, 0)
    for k in range(1, len(line)):
        cell = line[k]
        if _adjacent(cell, line[k - 1]):
            prev = line[k - 1]
        else:
            prev = next((q for q in line[:k] if _adjacent(cell, q)), None)
            if prev is None:
                continue
        degree[cell] += 1
        degree[prev] += 1
    return {c for c, d in degree.items() if d == 1}


def drawn(line):
    """`line` in an order `ends` reads right. The pool holds its orthogonally
    connected lines as sorted cell sets; they come back from an end, each
    cell touching an earlier one. A path with diagonal steps is not
    orthogonally connected and is in drawn order already."""
    if not connected(line):
        return tuple(line)
    cells = set(line)
    leaves = [c for c in sorted(cells) if sum(q in cells for q in neighbours(c)) == 1]
    return walk(leaves[0] if leaves else min(cells), cells)


def check_sharing(lines):
    """Refuse two lines sharing a cell that is not an end of both. A path
    with diagonal steps ends at its first and last cell."""
    line_ends = [
        ends(line) if connected(line) else {line[0], line[-1]} for line in lines
    ]
    used = {}
    for k, line in enumerate(lines):
        for cell in line:
            other = used.setdefault(cell, k)
            if other != k and not (cell in line_ends[k] and cell in line_ends[other]):
                raise ValueError(
                    f"line {k + 1} ({cell_name(line[0])}...): {cell_name(cell)} is on"
                    f" line {other + 1} too, and not as an end of both"
                )


def check_lines(n, lines):
    """Refuse a line set that breaks the board file's rules (the module
    docstring), naming the line and what is wrong."""
    for k, line in enumerate(lines):
        label = f"line {k + 1} ({cell_name(line[0])}...)" if line else f"line {k + 1}"
        if len(line) < 3:
            raise ValueError(f"{label} has {len(line)} cells; a line needs 3")
        if len(set(line)) != len(line):
            raise ValueError(f"{label} names a cell twice")
        for cell in line:
            if not all(0 <= v < n for v in cell):
                raise ValueError(f"{label}: {cell_name(cell)} is off the {n}x{n}")
        if not connected(line):
            raise ValueError(f"{label} is not orthogonally connected")
    check_sharing(lines)


def read_board(path):
    """`(n, lines)` from the board file at `path`, each line a tuple of
    (row, column) cells. A ValueError says what is wrong."""
    doc = json.loads(path.read_text())
    n = doc["size"]
    if not isinstance(n, int) or not 2 <= n <= 10:
        raise ValueError(f"size {n!r}: a board is 2x2 to 10x10 (digits 0..n-1)")
    lines = [tuple(parse_cell(name) for name in line) for line in doc["lines"]]
    check_lines(n, lines)
    return n, lines


def board_doc(n, lines):
    return {"size": n, "lines": [[cell_name(c) for c in line] for line in lines]}
