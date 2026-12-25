"""Checks for the isofill finder's parts no other suite reaches: the trade
cuts and the endings of the joint search, the question driver's drawing, the
domain map's timeout, the lazy cuts and the line-end reader."""

import json
import sys
import tempfile
from pathlib import Path

import pytest
from ortools.sat.python import cp_model

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))

# isort: split
import query_finder
from board import cell_name, ends
from domains import cell_domains
from joint import Outcome, search, trades
from render import GridCanvas
from rules import violations
from sat_model import SatIsofill

# A valid 4x4 isofill grid: five two-cell trades keep it valid.
GRID = ((0, 0, 0, 1), (2, 2, 0, 1), (2, 3, 3, 1), (2, 3, 3, 1))
# Greatest in column 2 is the 3: it holds on GRID, and cuts three of the trades.
LINE = ((0, 1), (1, 1), (2, 1))


def swaps(grid, lines):
    """Every grid one swap of two differing cells away that passes the rules:
    the oracle `trades` is held to, with no neighbour test."""
    n = len(grid)
    cells = [(r, c) for r in range(n) for c in range(n)]
    found = set()
    for i, p in enumerate(cells):
        for q in cells[i + 1 :]:
            if grid[p[0]][p[1]] != grid[q[0]][q[1]]:
                g = [list(row) for row in grid]
                g[p[0]][p[1]], g[q[0]][q[1]] = g[q[0]][q[1]], g[p[0]][p[1]]
                if not violations(g, lines):
                    found.add(tuple(map(tuple, g)))
    return found


@pytest.mark.parametrize("lines", [[], [LINE]], ids=["no lines", "one line"])
def test_trades_lists_each_valid_swap_once(lines):
    listed = trades(GRID, lines)
    assert len(listed) == len(set(listed))
    assert set(listed) == swaps(GRID, lines)
    assert len(listed) == (5 if not lines else 3)


class StubJoint:
    """The surface `search` reads, answering from lists."""

    n, pool, clauses, forced = 4, [LINE], 0, None

    def __init__(self, pairs, seconds=()):
        self.pairs, self.answers, self.added = list(pairs), list(seconds), []

    def draw_pair(self, deadline):
        return self.pairs.pop(0)

    def seconds(self, target, chosen, deadline, batch):
        return self.answers.pop(0)

    def add(self, grid):
        self.added.append(grid)


def run_search(joint, **kwargs):
    log = []
    outcome = search(
        joint,
        [],
        rounds=kwargs.pop("rounds", 1),
        time_limit=1,
        log=log.append,
        **kwargs,
    )
    return outcome, log


def test_a_draw_with_no_pair_ends_none_and_a_timed_out_draw_ends_timeout():
    assert run_search(StubJoint([False]))[0] == Outcome("none", 1)
    assert run_search(StubJoint([None]))[0] == Outcome("timeout", 1, what="the draw")


def test_a_timed_out_check_ends_timeout_naming_the_check():
    joint = StubJoint([(GRID, [0])], [None])
    outcome, _ = run_search(joint)
    assert outcome == Outcome("timeout", 1, drawn=1, what="the check")


def test_spent_rounds_end_rounds_after_logging_each_with_its_second_grids():
    other = next(iter(swaps(GRID, [])))
    joint = StubJoint([(GRID, [0])] * 2, [[other], [other]])
    outcome, log = run_search(joint, rounds=2)
    assert outcome == Outcome("rounds", 2)
    assert [(r["round"], r["seconds"], r["diffs"]) for r in log] == [
        (1, 1, [2]),
        (2, 1, [2]),
    ]
    assert joint.added == [other, other]


def test_trade_cuts_add_every_trade_and_skip_the_check_while_one_is_live():
    # A check is never asked for: `seconds` would pop from an empty list.
    joint = StubJoint([(GRID, [0])])
    outcome, log = run_search(joint, trade_cuts=True)
    assert outcome == Outcome("rounds", 1)
    assert set(joint.added) == swaps(GRID, [])
    (record,) = log
    assert (record["trades"], record["trades_live"]) == (5, 3)


# ---- the question driver's drawing ----


class Recording(GridCanvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.calls = []

    def shade_cell(self, r, c, color):
        self.calls.append(("shade", (r, c), color))
        super().shade_cell(r, c, color)

    def path(self, cells, color, width):
        self.calls.append(("path", tuple(cells), color))
        super().path(cells, color, width)

    def digit(self, r, c, text, *args, **kwargs):
        self.calls.append(("digit", (r, c), text))
        super().digit(r, c, text, *args, **kwargs)


def test_the_query_finder_builds_a_board_and_draws_its_lines_and_digits():
    with tempfile.TemporaryDirectory() as d:
        board = Path(d) / "board.json"
        board.write_text(json.dumps({"size": 4, "lines": [["r1c1", "r1c2", "r1c3"]]}))
        finder = query_finder.load(board)
    model, variables = finder.build(finder.clues)
    solver = cp_model.CpSolver()
    assert solver.Solve(model) in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    assert sorted(variables) == sorted(
        cell_name((r, c)) for r in range(4) for c in range(4)
    )
    solution = {cell_name((r, c)): GRID[r][c] for r in range(4) for c in range(4)}

    def drawn(**kwargs):
        canvas = Recording(4, 4)
        finder.draw(canvas, **kwargs)
        return canvas.calls

    calls = drawn(solution=solution, marked={0})
    assert [c for c in calls if c[0] == "path"] == [
        ("path", ((0, 0), (0, 1)), query_finder.DROP_COLOR),
        ("path", ((0, 1), (0, 2)), query_finder.DROP_COLOR),
    ]
    shades = {c[1]: c[2] for c in calls if c[0] == "shade"}
    assert shades == {
        (r, c): query_finder.TINTS[GRID[r][c]] for r in range(4) for c in range(4)
    }
    digits = {c[1]: c[2] for c in calls if c[0] == "digit"}
    assert digits == {(r, c): GRID[r][c] for r in range(4) for c in range(4)}
    bare = drawn(solution=None)
    assert {c[0] for c in bare} == {"path"}
    assert {c[2] for c in bare} == {query_finder.LINE_COLOR}


# ---- the domain map ----


def test_a_domain_query_that_times_out_keeps_the_digit_and_lists_the_pair():
    n = 3
    possible, unknown = cell_domains(n, [], time_limit=0)
    assert all(digits == set(range(n)) for digits in possible.values())
    assert len(unknown) == n**3


# ---- the lazy cuts ----


def test_a_split_region_gives_one_cut_per_piece_and_a_whole_one_none():
    split = [[0, 1, 1, 0], [2, 1, 1, 0], [2, 2, 3, 3], [2, 3, 3, 3]]
    model = SatIsofill(4)
    x = model.x
    cuts = {frozenset(cut) for cut in model._cut_clauses(split)}
    assert cuts == {
        frozenset([-x[(0, 0), 0], x[(1, 0), 0], x[(0, 1), 0]]),
        frozenset(
            [-x[(0, 3), 0], -x[(1, 3), 0], x[(0, 2), 0], x[(1, 2), 0], x[(2, 3), 0]]
        ),
    }
    assert model._cut_clauses([list(row) for row in GRID]) == []


# ---- line ends ----


def test_a_cell_off_the_previous_one_joins_the_earlier_cell_it_touches():
    tee = ((0, 0), (0, 1), (0, 2), (1, 1))
    assert ends(tee) == {(0, 0), (0, 2), (1, 1)}
    assert ends(((0, 0), (1, 1), (2, 2))) == set()
