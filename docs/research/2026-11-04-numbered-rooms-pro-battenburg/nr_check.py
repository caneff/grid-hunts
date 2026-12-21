"""SCRATCH: check one of Chris's boards under his standing ruling.

No negative rule unless "negative" is passed. Holds every mark, colour, digit and pencil mark. Reads a JSON file:
{"marks": ["r2c1", ...], "pink": [...], "green": [...], "digits": {"r1c1": 9},
 "pencils": {"r2c1": "2367"}, "outside": {"T7": 5},
 "corners": [{"digit": 9, "cells": ["r4c1", "r7c1"]}]}, a corner set meaning the digit is in
 one of those cells. Or reads a SudokuMaker link (full or short, or a file holding
 one) in place of the JSON file: `finders/nr_link` builds the same board from it,
 prints that board, and refuses what it cannot place. Prints feasibility, a minimal
conflict if it fails, otherwise each cell's target status and digits, and a count of
grids to CAP. Every grid is re-read by the reader. One worker; a timeout raises.

Usage: nr_check.py BOARD_JSON_OR_LINK [negative] [pink=N] [green=N]
(N: the link's colour palette index read as pink or green, default 1 and 5; a link
holds palette indices, not colours.)
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "finders" / "nr_link"))
from nr import (
    CLUES,
    WINDOWS,
    build,
    clue_name,
    is_sudoku,
    marks,
    outside,
    show,
    targets,
)
from nr_link import DEFAULT_GREEN, DEFAULT_PINK, read_board
from sudoku_kit.cpsat import SOLVED, UNKNOWN, solver

CAP = 200


def cell(name):
    return int(name[1]) - 1, int(name[3]) - 1


def nm(k):
    if isinstance(k[0], tuple):
        return "/".join(nm(c) for c in k)
    return f"r{k[0] + 1}c{k[1] + 1}"


class Board:
    def __init__(self, data, negative=False):
        self.negative = negative
        self.marks = frozenset(cell(n) for n in data.get("marks", []))
        self.ring = {
            (k[0], int(k[1:]) - 1): v for k, v in data.get("outside", {}).items()
        }
        self.items = (
            [("c", cell(n), 1) for n in data.get("pink", [])]
            + [("c", cell(n), 0) for n in data.get("green", [])]
            + [("d", cell(n), v) for n, v in data.get("digits", {}).items()]
            + [
                ("o", cell(n), tuple(int(d) for d in v))
                for n, v in data.get("pencils", {}).items()
            ]
            + [
                ("g", tuple(cell(n) for n in g["cells"]), g["digit"])
                for g in data.get("corners", [])
            ]
        )

    def model(self, items):
        m, x, b, t = build(self.marks if self.negative else None, self.ring)
        for r, c in self.marks:
            a, f, d, e = t[r, c], t[r, c + 1], t[r + 1, c], t[r + 1, c + 1]
            m.Add(a == e)
            m.Add(f == d)
            m.Add(a + f == 1)
        for kind, k, v in items:
            if kind == "c":
                m.Add(t[k] == v)
            elif kind == "d":
                m.Add(x[k] == v)
            elif kind == "g":
                m.AddBoolOr([b[r, c, v] for r, c in k])
            else:
                m.AddBoolOr([b[k[0], k[1], d] for d in v])
        return m, x, b, t

    def solve(self, items, extra=None):
        m, x, b, t = self.model(items)
        if extra:
            extra(m, x, b, t)
        s = solver(120.0)
        status = s.Solve(m)
        if status == UNKNOWN:
            raise TimeoutError("no verdict")
        if status not in SOLVED:
            return None
        grid = [[s.Value(x[r, c]) for c in range(9)] for r in range(9)]
        self.reread(grid, items)
        return grid

    def reread(self, grid, items):
        assert is_sudoku(grid) and (
            marks(grid) == self.marks if self.negative else self.marks <= marks(grid)
        )
        hit = targets(grid)
        ring = outside(grid)
        assert all(ring[k] == v for k, v in self.ring.items())
        for kind, k, v in items:
            if kind == "c":
                assert (k in hit) == bool(v)
            elif kind == "d":
                assert grid[k[0]][k[1]] == v
            elif kind == "g":
                assert any(grid[r][c] == v for r, c in k)
            else:
                assert grid[k[0]][k[1]] in v


def bad_marks(board, items):
    """Marks alone fail: the smallest clashing set, then each single removal or addition."""
    all_marks = board.marks
    if board.negative:
        drop = []
        for k in sorted(all_marks):
            board.marks = all_marks - {k}
            if board.solve([]):
                drop.append((nm(k), bool(board.solve(items))))
        add = []
        for k in WINDOWS:
            if k not in all_marks:
                board.marks = all_marks | {k}
                if board.solve([]):
                    add.append((nm(k), bool(board.solve(items))))
        print(
            "(mark, also with everything drawn) feasible after removing:",
            drop,
            flush=True,
        )
        print(
            "(mark, also with everything drawn) feasible after adding:", add, flush=True
        )
        return
    core = set(all_marks)
    for k in sorted(all_marks):
        board.marks = frozenset(core - {k})
        if not board.solve([]):
            core.discard(k)
    print("minimal clashing marks:", [nm(k) for k in sorted(core)], flush=True)
    for k in sorted(core):
        board.marks = all_marks - {k}
        alone = bool(board.solve([]))
        drawn = bool(alone and board.solve(items))
        print(
            f"  remove {nm(k)}: marks {alone}, with everything drawn {drawn}",
            flush=True,
        )
        if alone and not drawn:
            rest = list(items)
            for item in items:
                trial = [i for i in rest if i != item]
                if not board.solve(trial):
                    rest = trial
            print(
                "    conflict:", [(kind, nm(c), v) for kind, c, v in rest], flush=True
            )


def load(source, flags):
    """The board data of a JSON file, or of a SudokuMaker link (printed, as read)."""
    try:
        # A link is longer than a file name may be: before Python 3.14 asking
        # about one raises instead of answering "no file".
        text = Path(source).read_text() if Path(source).is_file() else ""
    except OSError:
        text = ""
    if text.lstrip().startswith("{"):
        return json.loads(text)
    index = {}
    for key, default in (("pink", DEFAULT_PINK), ("green", DEFAULT_GREEN)):
        given = next((f[len(key) + 1 :] for f in flags if f.startswith(key + "=")), "")
        if given and not given.isdigit():
            raise ValueError(f"{key}= wants a palette index, not {given!r}")
        index[key] = int(given or default)
    data = read_board(source, index["pink"], index["green"])
    print("board read from the link:", json.dumps(data), flush=True)
    if data.get("pink") or data.get("green"):
        print(
            f"colours: a link holds palette indices; index {index['pink']} read as"
            f" pink, {index['green']} as green",
            flush=True,
        )
    return data


def main(path, *flags):
    data = load(path, flags)
    board = Board(data, "negative" in flags)
    items = board.items
    alone = bool(board.solve([]))
    print("marks alone feasible:", alone, flush=True)
    if not alone:
        bad_marks(board, items)
        return
    grid = board.solve(items)
    print("as drawn feasible:", bool(grid), flush=True)
    if not grid:
        core = list(items)
        for item in items:
            rest = [i for i in core if i != item]
            if not board.solve(rest):
                core = rest
        print("minimal conflict:", [(kind, nm(k), v) for kind, k, v in core])
        return
    print(show(grid), flush=True)
    found = [grid]
    while len(found) < CAP:

        def block(m, x, b, t):
            for g in found:
                m.AddBoolOr(
                    [b[r, c, g[r][c]].Not() for r in range(9) for c in range(9)]
                )

        g = board.solve(items, block)
        if not g:
            break
        found.append(g)
    print("grids", len(found), "(capped)" if len(found) == CAP else "", flush=True)
    pool = list(found)

    def seen(test, extra):
        """True if a known grid passes test, otherwise ask the solver and keep its grid."""
        if any(test(g) for g in pool):
            return True
        g = board.solve(items, extra)
        if g:
            pool.append(g)
        return bool(g)

    print("status: X target, . not, ? open")
    for r in range(9):
        row = ""
        for c in range(9):
            yes = seen(
                lambda g, k=(r, c): k in targets(g),
                lambda m, x, b, t, r=r, c=c: m.Add(t[r, c] == 1),
            )
            no = seen(
                lambda g, k=(r, c): k not in targets(g),
                lambda m, x, b, t, r=r, c=c: m.Add(t[r, c] == 0),
            )
            row += "X" if yes and not no else "." if no and not yes else "?"
        print(row, flush=True)
    print("digits with 4 or fewer options")
    options = {}
    for r in range(9):
        row = []
        for c in range(9):
            allowed = [
                d
                for d in range(1, 10)
                if seen(
                    lambda g, r=r, c=c, d=d: g[r][c] == d,
                    lambda m, x, b, t, r=r, c=c, d=d: m.Add(x[r, c] == d),
                )
            ]
            options[nm((r, c))] = allowed
            row.append("".join(map(str, allowed)) if len(allowed) <= 4 else ".")
        print(f"r{r + 1}", " ".join(f"{v:>5}" for v in row), flush=True)
    out = next((f[5:] for f in flags if f.startswith("json=")), None)
    if out:
        status = {
            nm((r, c)): [
                any((r, c) in targets(g) for g in pool),
                any((r, c) not in targets(g) for g in pool),
            ]
            for r in range(9)
            for c in range(9)
        }
        for r in range(9):
            for c in range(9):
                name = nm((r, c))
                for i, v in enumerate((1, 0)):
                    if not status[name][i]:
                        status[name][i] = bool(
                            board.solve(
                                items,
                                lambda m, x, b, t, r=r, c=c, v=v: m.Add(t[r, c] == v),
                            )
                        )
        ring = {}
        for clue in CLUES:
            name = clue_name(clue)
            given = data.get("outside", {}).get(name)
            allowed = []
            for d in range(1, 10) if given is None else (given,):
                if any(outside(g)[clue] == d for g in pool):
                    allowed.append(d)
                    continue
                trial = Board(
                    {**data, "outside": {**data.get("outside", {}), name: d}},
                    board.negative,
                )
                g = trial.solve(trial.items)
                if g:
                    pool.append(g)
                    allowed.append(d)
            ring[name] = allowed
        Path(out).write_text(
            json.dumps({"options": options, "status": status, "outside": ring})
        )
        print("wrote", out, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
