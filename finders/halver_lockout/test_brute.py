"""The backtracking check and the CP-SAT rule check agree on status and on
solution sets, up to a limit, and the backtracking check's C search gives the
Python search's solutions in the same order (#59): on every 4x4 board (2x2 boxes) with one
lockout line of 3 or 4 cells, and on the hand-built 9x9 fixtures, one
infeasible, one unique and one not unique. A search past its deadline raises
`OutOfTime` and returns no count.

On 4x4 the largest gap between two values is 4 - 0.5 = 3.5, so a gap of 4
leaves every lockout line there with no solution, and both checks say so.
The 4x4 comparison runs at a gap of 2, SudokuMaker's own gap for four digits
(half the digit count, rounded down), so its bodies have values to take.

The 9x9 fixtures are test cases, not hits. The unique one is 23 lines from
#54's run of the target-grid loop, which left one solution, plus 30
three-cell lines its answer keeps, which make the backtracking check exhaust
it in about a second (the 23 lines alone take the C search about 200 s, in
`test_unique_23.py`). That run did not apply the drawing rules: 4 of the 23
lines cross an earlier line diagonally, and the 30 were never checked
against them either. The infeasible one is the
unique one plus r5c5 | r5c6 | r5c7, which its answer breaks, and the not
unique one is the loop's first 3 lines. The four-diamond board has no
solution and no fixture line beyond its six; the 23-line board alone, the
unique fixture's first 23 lines, is in `test_unique_23.py`, which is slow.

    uv run pytest finders/halver_lockout/test_brute.py
"""

import functools
import sys
import time
from pathlib import Path

from ortools.sat.python import cp_model

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import brute
import halver_brute
import halver_brute_c
import rules
from halver_query import uniqueness
from rules import Line

LIMIT = 2000


class _Collect(cp_model.CpSolverSolutionCallback):
    def __init__(self, board, limit):
        super().__init__()
        self.board, self.limit, self.found = board, limit, set()

    def on_solution_callback(self):
        n = self.board.n
        digits = tuple(
            tuple(self.Value(self.board.x[r, c]) for c in range(n)) for r in range(n)
        )
        halvers = frozenset(c for c, h in self.board.h.items() if self.Value(h))
        self.found.add(rules.Solution(digits, halvers))
        if len(self.found) >= self.limit:
            self.StopSearch()


def cpsat_solutions(lines, n, box, gap, limit):
    """Up to `limit` solutions of the CP-SAT model, as a set."""
    board = rules.RuleModel(lines, n=n, box=box, gap=gap)
    solver = cp_model.CpSolver()
    solver.parameters.enumerate_all_solutions = True
    solver.parameters.num_workers = 1
    solver.parameters.max_time_in_seconds = 60
    collect = _Collect(board, limit)
    status = solver.Solve(board.model, collect)
    assert status in (cp_model.OPTIMAL, cp_model.FEASIBLE, cp_model.INFEASIBLE), (
        solver.StatusName(status)
    )
    return collect.found


def brute_solutions(lines, n, box, gap, limit):
    """The C search's solutions, as a set, once the Python search has given
    the same list: the same solutions in the same order."""
    found = brute.solutions(lines, n, box, limit=limit, gap=gap)
    python = brute.solutions(
        lines, n, box, limit=limit, gap=gap, search=halver_brute.solutions
    )
    assert found == python, (lines, len(found), len(python))
    assert len(found) == len(set(found)), "the search found a solution twice"
    return {rules.Solution(digits, halvers) for digits, halvers in found}


def status(count):
    return {0: "infeasible", 1: "unique"}.get(count, "not_unique")


def agree(lines, n, box, gap, limit=LIMIT):
    """Both checks give the same solution set, or both reach `limit`; every
    solution keeps every line, read in plain Python. Returns the status."""
    model = cpsat_solutions(lines, n, box, gap, limit)
    search = brute_solutions(lines, n, box, gap, limit)
    if len(model) < limit or len(search) < limit:
        assert model == search, (lines, len(model), len(search))
    for solution in model | search:
        assert all(rules.line_holds(solution, ln, gap=gap) for ln in lines), lines
    return status(len(model))


# Every 4x4 lockout line of 3 or 4 king-step cells, one per path and its
# reverse.
cells = [(r, c) for r in range(4) for c in range(4)]


def extend(path):
    r, c = path[-1]
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            step = (r + dr, c + dc)
            if step != (r, c) and step in cells and step not in path:
                yield [*path, step]


# The C search loads through the shared loader (#144): with no gcc on PATH, a library
# that has to be built raises the loader's named error, not a raw FileNotFoundError.
import os
import tempfile


def test_agree():

    paths, every = [[cell] for cell in cells], set()
    for size in (2, 3, 4):
        paths = [longer for path in paths for longer in extend(path)]
        if size > 2:
            every |= {min(tuple(p), tuple(reversed(p))) for p in paths}
    assert len(every) == 204 + 882, len(every)

    statuses = {}
    for path in sorted(every):
        line = Line(path[0], tuple(path[1:-1]), path[-1])
        got = agree([line], 4, (2, 2), gap=2)
        statuses[got] = statuses.get(got, 0) + 1
    assert set(statuses) == {"infeasible", "not_unique"}, statuses

    # At the 9x9 gap of 4, a 4x4 line has no solution from either check.
    for path in sorted(every)[:20]:
        line = Line(path[0], tuple(path[1:-1]), path[-1])
        assert agree([line], 4, (2, 2), gap=4) == "infeasible", line


def test_the_9x9_fixtures_each_status_with_the_same_solutions():

    # The 9x9 fixtures: each status, with the same solutions from both checks.
    for name, expected in [
        ("infeasible", "infeasible"),
        ("unique", "unique"),
        ("not_unique", "not_unique"),
        ("four_diamonds", "infeasible"),
    ]:
        lines = rules.load_lines(HERE / "fixtures" / f"{name}.json")
        assert agree(lines, 9, (3, 3), gap=rules.GAP, limit=50) == expected, name


def test_the_unique_fixture_s_one_answer_is_the_cp_sat_check_s():

    # The unique fixture's one answer is the CP-SAT check's.
    unique = rules.load_lines(HERE / "fixtures" / "unique.json")
    answer = uniqueness(rules.RuleModel(unique), time_limit=60)
    assert answer.status == "unique", answer.status
    assert brute_solutions(unique, 9, (3, 3), rules.GAP, 2) == {answer.first}

    # Four diamonds joined pairwise by six lines have no solution: four values
    # each at least 4 from the others span 12, and values run 0.5 to 9. The
    # search says so within a minute (#59).
    four = rules.load_lines(HERE / "fixtures" / "four_diamonds.json")
    assert uniqueness(rules.RuleModel(four), time_limit=60).status == "infeasible"
    found = brute.solutions(four, 9, (3, 3), limit=2, deadline=time.monotonic() + 60)
    assert found == [], found

    # A deadline already past stops the search before its first node: no count,
    # never a short one read as a count.
    try:
        brute.solutions(unique, 9, (3, 3), limit=2, deadline=time.monotonic() - 1)
    except brute.OutOfTime:
        pass
    else:
        raise AssertionError("a search past its deadline returned a count")

    # A deadline that passes mid-search stops it too: the 23-line board takes
    # minutes, so a tenth of a second is never enough.
    board_23 = rules.load_lines(HERE / "fixtures" / "unique_23.json")
    try:
        brute.solutions(board_23, 9, (3, 3), limit=2, deadline=time.monotonic() + 0.1)
    except brute.OutOfTime:
        pass
    else:
        raise AssertionError("a search past its deadline returned a count")

    # A search that ends after its deadline, between two of the C search's clock
    # reads, returns no count either: the clock read after the call says the
    # deadline has passed.
    start = time.monotonic()
    reads = iter([start, start + 10])
    try:
        brute.solutions(
            four,
            9,
            (3, 3),
            limit=2,
            deadline=start + 5,
            search=functools.partial(
                halver_brute_c.solutions, clock=lambda: next(reads, start + 10)
            ),
        )
    except brute.OutOfTime:
        pass
    else:
        raise AssertionError("a search that ended past its deadline returned a count")


def test_the_c_search_s_arrays_hold_a_9x9_board_and_256_lines():

    # The C search's arrays hold a 9x9 board and 256 lines: anything larger is
    # refused before the C code is called.
    for n, count in [(10, 1), (9, 257)]:
        try:
            brute.solutions([Line((0, 0), ((0, 1),), (0, 2))] * count, n, (3, 3), 2)
        except ValueError as error:
            assert "the C search takes up to 9x9 and 256 lines" in str(error), error
        else:
            raise AssertionError(
                f"a {n}x{n} board with {count} lines reached the C search"
            )


def test_load():

    with tempfile.TemporaryDirectory() as tmp:
        saved_so, saved_path = halver_brute_c.SO, os.environ["PATH"]
        halver_brute_c.SO = Path(tmp) / "target" / "halver_brute.so"
        os.environ["PATH"] = tmp
        try:
            halver_brute_c._load()
        except halver_brute_c.c_library.CBuildError as error:
            assert "no gcc on PATH" in str(error), error
        else:
            raise AssertionError("halver_brute_c built a library with no gcc on PATH")
        finally:
            halver_brute_c.SO, os.environ["PATH"] = saved_so, saved_path
