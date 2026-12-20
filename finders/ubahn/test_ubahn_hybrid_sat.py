"""The hybrid's PySAT engines against the exhaustive 4x4 answers (#784,
#785).

`test_ubahn_brute.py` pins what the brute force finds on the whole 4x4 board:
18 valid hybrid grids, 8 with the blank strip, 8 with exactly 2 crosses in r2,
and the class of seven circle conditions. Each engine must list the same
grids and classify each condition the same way. The class words and counts
below are the decision log's table, § Hybrid, written out again; the grids
are the brute force's, judged by the solver-free rule reader. Listing the 18
is also where connectivity is seen at work: the lazy engine adds connectivity
cuts, and the propagator engine raises conflicts on partial assignments.

No 4x4 grid has a circle in an odd region, so the circle rule is then held to
the rule reader on larger boards: every 5x5 grid with each cell circled
alone, and grids the engine found at 7x7 and 10x10, where a number cell can
be circled in an odd region.

One CaDiCaL thread; about seventeen seconds.

    uv run pytest finders/ubahn/test_ubahn_hybrid_sat.py
"""

import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import brute
import hybrid
import hybrid_engines
import hybrid_sat
import network
from pysat.solvers import Cadical195

TIME_LIMIT = 10.0


def agrees(engine, name, conditions, want):
    """The engine lists the wanted grids exactly. It is asked for one more
    than that, so an engine that has lost a rule stops at its first extra
    grid."""
    got = hybrid_sat.listing(
        conditions, engine, cap=len(want) + 1, time_limit=TIME_LIMIT
    )
    grids = set(got.grids)
    assert not got.timed_out and grids == want and len(got.grids) == len(want), (
        f"{engine}, {name}: the brute-force grids exactly, {len(want)} of them, "
        f"each once ({len(grids - want)} or more extra, {len(want - grids)} missing)"
    )
    return got


def agrees_with_reader(engine, name, side, count):
    got = hybrid_sat.listing(
        hybrid.Conditions(side, side), engine, cap=count + 1, time_limit=TIME_LIMIT
    )
    refused = [
        g for g in got.grids if hybrid.why_not_hybrid(g, hybrid.Conditions(side, side))
    ]
    assert (
        not got.timed_out
        and len(set(got.grids)) == len(got.grids) == count
        and not refused
    ), (
        f"{engine}, {name}: {count} grids, each once, all passed by the rule "
        f"reader ({len(got.grids)} listed, {len(refused)} refused)"
    )
    return got.grids


def cells(*names):
    return frozenset(hybrid.parse_cell(name) for name in names)


def takes(conditions, net):
    clauses, edge, _ = hybrid_sat.rules(conditions)
    with Cadical195(bootstrap_with=clauses) as solver:
        return solver.solve(
            assumptions=[var if e in net else -var for e, var in edge.items()]
        )


# The 7x7 and 10x10 grids hold what smaller boards do not: a number cell
# circled in an odd region (c1:branch in one of 3 cells, r8:straight in one of 5).
BRANCH_OF_3 = [
    "┌┬┬┬─┐ ",
    "├┘├┼┐├┐",
    "├─┼┴┘││",
    "│┌┴┬┐└┤",
    "├┼┬┤└┐│",
    "└┴┤├┬┤│",
    "  └┘└┴┘",
]
STRAIGHT_OF_5 = [
    "┌┬┬┬─┐┌┐┌┐",
    "├┼┼┤┌┤│└┘│",
    "│├┴┴┤├┼┬┬┤",
    "│├─┐│└┼┤││",
    "│└─┴┴─┴┼┴┘",
    "├┐┌┐┌─┬┼┬┐",
    "├┼┴┼┼┐└┴┴┘",
    "│└┐││└┬──┐",
    "├┐└┤├┐│┌┐│",
    "└┴─┘└┴┘└┴┘",
]
# r6c4 is a cross, worth 4, at one end of an even region of 5 cells in a row
# or column: the 4 cells nearest it are all the cells within 3 steps, so only
# a count that looks one step further tells this region from one of 4.
CROSS_AT_AN_END = [
    "┌┐ ┌─┬┐",
    "├┴┐│┌┴┘",
    "├┐├┼┤  ",
    "└┘└┼┤┌┐",
    "┌─┐│└┼┤",
    "│┌┴┼┐├┘",
    "└┴─┴┴┘ ",
]

# A field outside `TAKES` is refused by name, never built without (a new
# hybrid condition goes on clingo only, Chris, 2026-12-10). Every field of
# today is taken, so one is taken away for the check.
taken = hybrid_sat.TAKES
hybrid_sat.TAKES = taken - {"min_bananas"}


def test_4x4_no_condition_the_brute_force_counts_18():
    TWO_CROSSES = network.Exactly.parse("2:cross:r2")

    grids = brute.hybrid_grids(4, 4)
    with_blank = brute.hybrid_grids(4, 4, blank_strip=True)
    two_crosses = {g for g in grids if TWO_CROSSES.holds(g, 4, 4)}
    assert len(grids) == 18, "4x4, no condition: the brute force counts 18"
    assert len(with_blank) == 8, "4x4 with the blank strip: the brute force counts 8"
    assert len(two_crosses) == 8, "4x4 with exactly 2 crosses in r2: it counts 8"

    for engine in hybrid_engines.PYSAT_CONNECTIVITIES:
        listed = agrees(engine, "4x4, no condition", hybrid.Conditions(4, 4), grids)
        if engine == hybrid_sat.LAZY:
            lazy_cuts = listed.cuts
            assert listed.cuts > 0 and listed.conflicts == 0, (
                f"{engine}, 4x4, no condition: connectivity cuts were added "
                f"({listed.cuts}), and no conflict on a partial assignment"
            )
        if engine == hybrid_sat.PROPAGATOR:
            assert listed.conflicts > 0 and listed.cuts < lazy_cuts, (
                f"{engine}, 4x4, no condition: conflicts were raised on partial "
                f"assignments ({listed.conflicts}), and fewer cuts added than the "
                f"lazy engine's {lazy_cuts} ({listed.cuts})"
            )
        agrees(
            engine,
            "4x4 with the blank strip",
            hybrid.Conditions(4, 4, blank_strip=True),
            with_blank,
        )

        # The pinned circle conditions (decision log, § Hybrid): the engine's
        # grids are the brute force's, and its classification is the table's word.
        for names, _word, count in (
            ((), "not_unique", 18),
            (("r2c2",), "not_unique", 4),
            (("c1:turn", "r2c4"), "unique", 1),
            (("r1:turn", "r4c2"), "unique", 1),
            (("r2c2", "r2c4"), "infeasible", 0),
            (("c4:turn", "r4:turn"), "infeasible", 0),
            (("r1c1",), "infeasible", 0),
        ):
            label = f"4x4 circles {' '.join(names) or 'none'}"
            conditions = hybrid.Conditions(4, 4, cells(*names))
            want = {
                g
                for g in grids
                if not hybrid.why_not_hybrid(
                    g, hybrid.Conditions(4, 4, circles=frozenset(cells(*names)))
                )
            }
            assert len(want) == count, f"{label}: the brute force counts {count}"
            agrees(engine, label, conditions, want)
            classify = hybrid_sat.Engine(engine).classify
            got = classify(conditions, time_limit=TIME_LIMIT, workers=1)
            assert got.network in want if want else got.network is None, (
                f"{engine}, {label}: the classification's grid is one of them, or "
                f"None for none"
            )
            for limit in (0, -1):
                late = classify(conditions, time_limit=limit, workers=1)
                assert late == hybrid.Classified("timeout", None), (
                    f"{engine}, {label}: a time limit of {limit} reads timeout "
                    f"(got {late.status})"
                )

        agrees(
            engine,
            "4x4 with exactly 2 crosses in r2",
            hybrid.Conditions(4, 4, exactly=TWO_CROSSES),
            two_crosses,
        )
        for names, count in (
            (("r4c2",), 4),
            (("r2c4",), 0),
            (("c1:turn", "c4:turn"), 2),
        ):
            label = f"4x4 with exactly 2 crosses in r2, circles {' '.join(names)}"
            want = {
                g
                for g in two_crosses
                if not hybrid.why_not_hybrid(
                    g, hybrid.Conditions(4, 4, circles=frozenset(cells(*names)))
                )
            }
            assert len(want) == count, f"{label}: the brute force counts {count}"
            agrees(
                engine, label, hybrid.Conditions(4, 4, cells(*names), TWO_CROSSES), want
            )
        # Conditions that "at least" would answer differently.
        for text, count in (("0:cross:r2", 5), ("1:cross:r2", 5), ("2:turn:r1", 11)):
            exactly = network.Exactly.parse(text)
            want = {g for g in grids if exactly.holds(g, 4, 4)}
            assert len(want) == count, (
                f"4x4 with {text}: the brute force counts {count}"
            )
            agrees(
                engine,
                f"4x4 with {text}",
                hybrid.Conditions(4, 4, exactly=exactly),
                want,
            )
        agrees(
            engine,
            "4x4 with exactly 5 turns in r1",
            hybrid.Conditions(4, 4, exactly=network.Exactly.parse("5:turn:r1")),
            set(),
        )

        try:
            hybrid_sat.listing(
                hybrid.Conditions(4, 4, frozenset({(-1, -1)})),
                engine,
                cap=1,
                time_limit=TIME_LIMIT,
            )
            raise AssertionError(f"{engine}: a circle on an icon cell is refused")
        except ValueError as e:
            assert "off the board" in str(e), (
                f"{engine}: a circle on an icon cell is refused"
            )

        grid = hybrid_sat.Engine(engine).grid
        conditions = hybrid.Conditions(4, 4, cells("r2c2"))
        want = {
            g
            for g in grids
            if not hybrid.why_not_hybrid(
                g, hybrid.Conditions(4, 4, circles=frozenset(cells("r2c2")))
            )
        }
        sampled = [
            grid(conditions, random.Random(seed), time_limit=TIME_LIMIT)
            for seed in range(12)
        ]
        assert all(s.status == "found" and s.network in want for s in sampled), (
            f"{engine}, a grid for a seed: found, and one of the brute-force grids"
        )
        assert (
            grid(conditions, random.Random(3), time_limit=TIME_LIMIT) == sampled[3]
        ), f"{engine}, a grid for a seed: the same grid when the seed runs again"
        assert len({s.network for s in sampled}) > 1, (
            f"{engine}, a grid for a seed: the seeds reach more than one grid "
            f"({len({s.network for s in sampled})})"
        )
        assert grid(
            hybrid.Conditions(4, 4, cells("r1c1")), random.Random(0), time_limit=10
        ) == hybrid.Sampled("infeasible", None), (
            f"{engine}, a grid for a seed: conditions with no grid read infeasible"
        )
        for limit in (0, -1):
            assert grid(
                conditions, random.Random(0), time_limit=limit
            ) == hybrid.Sampled("timeout", None), (
                f"{engine}, a grid for a seed: a time limit of {limit} reads timeout"
            )


def test_5x5_bent_three_the_rule_reader_passes_it_with_r1c2():

    # A circle in an odd region, which no 4x4 grid has. On this 5x5 grid, r1c2 is
    # a branch in a bent region of three.
    BENT_THREE = network.from_drawing(["┌┬─┬┐", "├┼┬┤│", "│├┘├┤", "├┴┬┼┘", "└─┴┘ "])
    assert (
        hybrid.failures(
            BENT_THREE, hybrid.Conditions(5, 5, circles=frozenset(cells("r1c2")))
        )
        == []
    ), "5x5 bent three: the rule reader passes it with r1c2 circled"
    for engine in hybrid_engines.PYSAT_CONNECTIVITIES:
        # Every 5x5 grid, which no brute force reaches: the rule reader must pass
        # each one, and the count is the CP-SAT engine's own (decision log,
        # § Hybrid: the CP-SAT finder).
        every = set(agrees_with_reader(engine, "5x5, no condition", 5, 31))
        # A circle only ever rules a grid out, so the rule reader's filter of the
        # 31 is the answer; the propagator engine runs the same clauses, so r1c2
        # and every fifth cell are enough there.
        board = sorted(hybrid.values(BENT_THREE, 5, 5))
        kept = {
            cell: {
                g
                for g in every
                if not hybrid.why_not_hybrid(
                    g, hybrid.Conditions(5, 5, circles=frozenset([cell]))
                )
            }
            for cell in (board if engine == hybrid_sat.LAZY else [(0, 1), *board[::5]])
        }
        assert kept[0, 1] == {BENT_THREE}, (
            "5x5: r1c2 circled keeps the bent three alone"
        )
        wrong = [
            hybrid.cell_name(cell)
            for cell, want in kept.items()
            if set(
                hybrid_sat.listing(
                    hybrid.Conditions(5, 5, frozenset({cell})),
                    engine,
                    cap=len(want) + 1,
                    time_limit=TIME_LIMIT,
                ).grids
            )
            != want
        ]
        assert not wrong, (
            f"{engine}, 5x5: each of {len(kept)} cells circled alone keeps the "
            f"grids the rule reader keeps (wrong: {wrong})"
        )


def test_x_the_rule_reader_passes_the_grid():
    refused, wrongly_taken, odd_regions = [], [], {}
    for drawn in (BRANCH_OF_3, STRAIGHT_OF_5, CROSS_AT_AN_END):
        side, found = len(drawn), network.from_drawing(drawn)
        assert hybrid.failures(found, hybrid.Conditions(side, side)) == [], (
            f"{side}x{side} {drawn[0]}: the rule reader passes the grid"
        )
        board = hybrid.values(found, side, side)
        size = {
            cell: len(region) for region in hybrid.regions(board) for cell in region
        }
        can = {cell for cell in board if board[cell] == size[cell]}
        odd_regions.update(
            {hybrid.cell_name(cell): board[cell] for cell in can if board[cell] % 2}
        )
        refused += [
            (drawn[0], sorted(circles))
            for circles in [can, *({cell} for cell in can)]
            if not takes(hybrid.Conditions(side, side, frozenset(circles)), found)
        ]
        wrongly_taken += [
            (drawn[0], cell)
            for cell in sorted(set(board) - can)[::7]
            if takes(hybrid.Conditions(side, side, frozenset({cell})), found)
        ]
    assert odd_regions == {
        "c1:branch": 3,
        "r1:branch": 3,
        "r2:branch": 3,
        "r8:straight": 5,
    }, (
        f"7x7 and 10x10: number cells can be circled in odd regions of 3 and of 5 "
        f"({odd_regions})"
    )
    assert not refused, (
        f"7x7 and 10x10: the rules take every circle the rule reader does "
        f"(refused: {refused})"
    )
    assert not wrongly_taken, (
        f"7x7 and 10x10: the rules refuse a circle the rule reader refuses "
        f"(taken: {wrongly_taken})"
    )


def test_7x7_a_cross_at_an_end_of_5_even_cells_the_rule_reader():
    found = network.from_drawing(CROSS_AT_AN_END)
    assert hybrid.failures(
        found, hybrid.Conditions(7, 7, circles=frozenset(cells("r6c4")))
    ) == ["circle at r6c4: value 4, region of 5 cells"], (
        "7x7, a cross at an end of 5 even cells: the rule reader refuses its circle"
    )
    assert not takes(hybrid.Conditions(7, 7, cells("r6c4")), found), (
        "7x7, a cross at an end of 5 even cells: the rules refuse its circle"
    )


def test_a_field_the_pysat_engines_do_not_take_is_refused_by():
    try:
        hybrid_sat.rules(hybrid.Conditions(4, 4, min_bananas=1))
        refused = ""
    except ValueError as e:
        refused = str(e)
    finally:
        hybrid_sat.TAKES = taken
    assert "do not take min_bananas" in refused, (
        f"a field the PySAT engines do not take is refused by name ({refused!r})"
    )
