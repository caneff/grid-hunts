"""The U-Bahn model against an exhaustive enumeration, on a 4x4 board with
exactly 2 crosses in r2 (#773).

A cross cannot sit on the border, so the two crosses are r2c2 and r2c3: their
7 edges are on and the other 17 are free, 131,072 edge assignments. `brute`
lists every one and keeps those `network.py`'s solver-free rule check passes;
the CP-SAT model
must return the same networks under both connectivity encodings, and the
finder's uniqueness verdict must match the count of networks that share a
full set of outside numbers.

A second space, 3x4 with no blank in r2, covers what the first cannot: a
condition on blank cells, and edge sets with no dead end that are not
connected.

The hybrid's answers (#782) are pinned at the end: the valid hybrid grids of
the whole 4x4 board with no condition, and the class of seven circle
conditions. They are what each engine must match; `test_ubahn_hybrid_model.py`
holds the CP-SAT engine to them (#783). After them, the answers under
Battenberg markings (#21), which the PySAT engines must match.

A slow test, outside the gate: `just test-slow` runs it (its `slow`
mark). Its time on one core is in
`docs/research/2026-10-22-ubahn-suite-times.md`.

    uv run pytest finders/ubahn/test_ubahn_brute.py
"""

import contextlib
import io
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import brute
import hybrid
import model
import network
from cli_checks import run_cli
from ortools.sat.python import cp_model

ROWS = COLS = 4
TIME_LIMIT = 10.0

# Battenberg markings (spec #20, #21): each marked window is a checkerboard
# window, and with the negative constraint no other window is one. The table
# of the decision log, § Hybrid: Battenberg markings, the 4x4 answers.
ONE_GRID = ("c1:turn", "c2:turn", "r3c1", "r1:turn", "r2:turn", "r1c3")


def printed(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        brute.main(list(argv))
    return out.getvalue().splitlines()


def refusal(script, *argv):
    """(exit code, stderr's last line, minus the program's name) of a run."""
    r = run_cli(HERE / script, *argv)
    lines = r.stderr.strip().splitlines()
    return r.returncode, lines[-1].split(": ", 1)[-1] if lines else "(no stderr)"


pytestmark = pytest.mark.slow


def test_two_crosses_in_r2_leave_17_free_edges():
    EXACTLY = network.Exactly(2, network.CROSS, "r", 1)

    space = brute.two_crosses_in_r2()
    assert space.free_edges == 17, "two crosses in r2 leave 17 free edges"
    assert space.assignments == 131072, "the space is 131,072 edge assignments"
    valid, by_numbers, unique = space.valid, space.by_numbers, space.unique
    # The counts a separate throwaway script gave for this space (#773).
    assert len(valid) == 557, f"557 valid networks (got {len(valid)})"
    assert len(by_numbers) == 554, (
        f"554 distinct full sets of outside numbers (got {len(by_numbers)})"
    )
    assert len(unique) == 551, (
        f"551 networks unique under their full set (got {len(unique)})"
    )

    def model_networks(connectivity, rows=ROWS, cols=COLS, exactly=EXACTLY):
        built = model.build(rows, cols, connectivity, exactly=exactly)
        solver = cp_model.CpSolver()
        solver.parameters.num_workers = 1
        found = set()
        while True:
            status = solver.Solve(built.m)
            if status == cp_model.INFEASIBLE:
                return found
            if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                raise RuntimeError(solver.StatusName(status))
            net = frozenset(e for e, var in built.edge.items() if solver.Value(var))
            if net in found:
                raise RuntimeError("the model returned a forbidden network again")
            found.add(net)
            built.m.add_bool_or(
                [var.Not() if e in net else var for e, var in built.edge.items()]
            )

    for connectivity in ("flow", "tree"):
        got = model_networks(connectivity)
        assert got == valid, (
            f"{connectivity} model: the brute-force networks exactly "
            f"({len(got - valid)} extra, {len(valid - got)} missing)"
        )

    for connectivity in ("flow", "tree"):
        wrong = []
        for numbers, count in by_numbers.items():
            status, _ = model.uniqueness(
                ROWS, COLS, numbers, connectivity, time_limit=TIME_LIMIT, workers=1
            )
            if status != ("unique" if count == 1 else "not_unique"):
                wrong.append((numbers, count, status))
        assert not wrong, (
            f"{connectivity} model: the uniqueness verdict matches the brute-force "
            f"count on all {len(by_numbers)} sets of outside numbers "
            f"(first mismatch: {wrong[:1]})"
        )

    # The 4x4 space above cannot hold two separate loops: the crosses' own cells
    # leave no free 2x2 block. A 3x4 board can, and "no blank in r2" keeps them:
    # every edge assignment of the board, 131,072 again, with no edge forced.
    NO_BLANK_R2 = network.Exactly(0, network.BLANK, "r", 1)
    every_3x4 = brute.assignments(3, 4, set())
    filled = [
        net
        for net in every_3x4
        if net
        and None not in network.kind_grid(net, 3, 4)
        and network.outside_numbers(net, 3, 4)[0][1][network.BLANK] == 0
    ]
    connected = {net for net in filled if not network.why_not_network(net, 3, 4)}
    assert 0 < len(connected) < len(filled), (
        f"3x4 with no blank in r2: {len(filled)} edge sets have no dead end, "
        f"{len(filled) - len(connected)} of them not connected"
    )
    for connectivity in ("flow", "tree"):
        got = model_networks(connectivity, 3, 4, NO_BLANK_R2)
        assert got == connected, (
            f"{connectivity} model, 3x4 with no blank in r2: the brute-force "
            f"networks exactly ({len(got - connected)} extra, "
            f"{len(connected - got)} missing)"
        )

    # The hybrid's enumeration (#782) never lists an edge set with a dead end: it
    # decides each cell's last two edges together and drops a cell left with one
    # arm. Against the full 3x4 list it must lose nothing else.
    assert set(brute.no_dead_end(3, 4)) == {
        net for net in every_3x4 if None not in network.kind_grid(net, 3, 4)
    }, "3x4: the dead-end pruning keeps exactly the edge sets with no dead end"

    loop = frozenset(network.all_edges(2, 2))
    small = {
        net
        for net in brute.assignments(2, 2, set())
        if not network.why_not_network(net, 2, 2)
    }
    assert small == {loop}, "2x2: the brute force finds the one loop and nothing else"
    for connectivity in ("flow", "tree"):
        got = model_networks(connectivity, 2, 2, None)
        assert got == {loop}, (
            f"{connectivity} model, 2x2: the one loop and nothing else (got {len(got)})"
        )

    # The hybrid's answers on the whole 4x4 board (#782): all 2^24 = 16,777,216
    # edge sets, no condition. The enumeration drops dead ends as it goes and the
    # solver-free rule reader judges every edge set left. The counts are the ones
    # a separate throwaway script gave (numpy over all 2^24 edge sets, its own
    # rule code): decision log, § Hybrid.
    assert sum(1 for _ in brute.no_dead_end(4, 4)) == 16372, (
        "4x4: 16,372 edge sets have no dead end"
    )
    grids = brute.hybrid_grids(4, 4)
    assert len(grids) == 18, f"4x4: 18 valid hybrid grids (got {len(grids)})"
    in_space = grids & valid
    assert len(in_space) == 8 and in_space == {
        net for net in grids if EXACTLY.holds(net, ROWS, COLS)
    }, f"4x4 with exactly 2 crosses in r2: 8 valid hybrid grids (got {len(in_space)})"
    with_blank = brute.hybrid_grids(4, 4, blank_strip=True)
    assert len(with_blank) == 8 and with_blank < grids, (
        f"4x4 with the blank strip: 8 valid hybrid grids (got {len(with_blank)})"
    )


def test_4x4_circles_got():
    for names, want in (
        ((), ("not_unique", 18)),
        (("r2c2",), ("not_unique", 4)),
        (("c1:turn", "r2c4"), ("unique", 1)),
        (("r1:turn", "r4c2"), ("unique", 1)),
        (("r2c2", "r2c4"), ("infeasible", 0)),
        (("c4:turn", "r4:turn"), ("infeasible", 0)),
        (("r1c1",), ("infeasible", 0)),
    ):
        circles = frozenset(hybrid.parse_cell(name) for name in names)
        got = brute.classify(4, 4, circles)
        assert got == want, (
            f"4x4 circles {' '.join(names) or 'none'}: {want} (got {got})"
        )


def test_4x4_battenberg_markings_got():
    for names, only, want in (
        ((), False, ("not_unique", 18)),
        ((), True, ("not_unique", 16)),
        *(((name,), False, ("unique", 1)) for name in ONE_GRID),
        (("c1:turn", "c2:turn", "r3c1"), True, ("unique", 1)),
        (("r1:turn", "r2:turn", "r1c3"), True, ("unique", 1)),
        (("c1:turn",), True, ("infeasible", 0)),
        (("c1:turn", "r1:turn"), False, ("infeasible", 0)),
        (("r1c1",), False, ("infeasible", 0)),
    ):
        marked = hybrid.parse_windows(" ".join(names), 4, 4)
        got = brute.classify(4, 4, (), battenberg=marked, battenberg_only=only)
        assert got == want, (
            f"4x4 Battenberg markings {' '.join(names) or 'none'}"
            f"{', negative constraint' if only else ''}: {want} (got {got})"
        )


def test_4x4_16_grids_have_no_checkerboard_window_and_2_have_3():
    with_windows = [
        hybrid.checkerboard_windows(hybrid.values(net, 4, 4))
        for net in brute.hybrid_grids(4, 4)
    ]
    assert sorted(map(len, with_windows)) == [0] * 16 + [3, 3], (
        "4x4: 16 grids have no checkerboard window and 2 have 3 each"
    )


def test_the_command_prints_a_count_and_class_for_each():

    assert printed(
        "4", "4", "--battenberg", "c1:turn", "--battenberg", "c1:turn r1:turn"
    )[-2:] == [
        "Battenberg markings c1:turn: unique (1)",
        "Battenberg markings c1:turn r1:turn: infeasible (0)",
    ], "the command prints a count and class for each --battenberg"


def test_with_battenberg_only_it_prints_the_negative_constraint():
    assert (printed(
            "4", "4", "--battenberg-only", "--battenberg", "c1:turn",
            "--battenberg", "c1:turn c2:turn r3c1",
        )[-3:]
        == [
            "no other checkerboard window: not_unique (16)",
            "Battenberg markings c1:turn, no other checkerboard window: infeasible (0)",
            "Battenberg markings c1:turn c2:turn r3c1, no other checkerboard window: "
            "unique (1)",
        ]), ("with --battenberg-only it prints the negative constraint alone, then "
        "each --battenberg under it")  # fmt: skip


def test_a_window_off_the_board_is_refused_exit_2_naming_r4c5():
    r = run_cli(HERE / "brute.py", "4", "4", "--battenberg", "r4c4")
    assert (
        r.returncode == 2
        and "--battenberg: window r4c4 is not wholly on the 4x4 board" in r.stderr
        and "r4c5 is off it" in r.stderr
    ), f"a window off the board is refused, exit 2, naming r4c5 ({r.stderr[-200:]!r})"


def test_brute_and_the_finder_refuse_an_off_board_circle_alike():

    # An off-board circle is refused in the same words, exit 2, by brute and by the
    # finder (#136).
    brute_said = refusal("brute.py", "4", "4", "--circles", "r9c9")
    finder_said = refusal(
        "hybrid_finder.py",
        "classify",
        "--rows",
        "4",
        "--cols",
        "4",
        "--circles",
        "r9c9",
    )
    assert (
        brute_said[0] == finder_said[0] == 2
        and "circle r9c9 is off the 4x4 board" in brute_said[1]
        and brute_said[1].split("--circles", 1)[1]
        == finder_said[1].split("--circles", 1)[1]
    ), (
        f"brute and the finder refuse an off-board circle alike ({brute_said}, "
        f"{finder_said})"
    )


def test_both_finders_refuse_an_off_board_exactly_alike():
    # `--exactly` off the board reads alike in both finders.
    plain = refusal(
        "ubahn_finder.py", "--rows", "4", "--cols", "4", "--exactly", "2:cross:r5"
    )
    hybrid_said = refusal(
        "hybrid_finder.py", "classify", "--rows", "4", "--cols", "4",
        "--exactly", "2:cross:r5",
    )  # fmt: skip
    assert (
        plain[0] == hybrid_said[0] == 2
        and "condition 2:cross:r5 is off the 4x4 board" in plain[1]
        and plain[1].split("--exactly", 1)[1] == hybrid_said[1].split("--exactly", 1)[1]
    ), f"both finders refuse an off-board --exactly alike ({plain}, {hybrid_said})"
