"""The solver-free rule reader: an isofill grid and its greatest lines, read
straight off a solution, sharing no code with `model.py`.

Isofill (Marty Sears' *Homogeneous*): an n x n grid of the digits 0..n-1 is
n regions of n orthogonally connected cells, one digit per region, every
digit used; so each digit's cells are one connected island of n cells.

Greatest line (Dorlir, a.k.a. Prof.Dori): on each line exactly one cell is
greater than the sum of any other two cells on that line. Digits are never
negative, so that cell is the line's largest, strictly larger than every
other, and above the sum of the two largest others.
"""

from board import cell_name, connected


def greatest(grid, line):
    """The line's greatest cell in `grid`, or None when no cell is greater
    than the sum of any two others."""
    values = sorted(((grid[r][c], (r, c)) for r, c in line), reverse=True)
    top, cell = values[0]
    if top > values[1][0] + values[2][0]:
        return cell
    return None


def violations(grid, lines):
    """Each rule `grid` breaks, as a sentence; empty when it keeps them all."""
    n = len(grid)
    broken = []
    if any(len(row) != n for row in grid):
        return [f"the grid is not {n}x{n}"]
    islands = {}
    for r in range(n):
        for c in range(n):
            islands.setdefault(grid[r][c], []).append((r, c))
    for d in range(n):
        cells = islands.pop(d, [])
        if len(cells) != n:
            broken.append(f"digit {d} has {len(cells)} cells, not {n}")
        elif not connected(cells):
            broken.append(f"digit {d}'s cells are not one connected region")
    broken.extend(f"{d} is not a digit 0..{n - 1}" for d in sorted(islands))
    for k, line in enumerate(lines):
        if greatest(grid, line) is None:
            broken.append(
                f"line {k + 1} ({cell_name(line[0])}...) has no greatest cell"
            )
    return broken
