"""The PySAT uniqueness check against the CP-SAT one and the brute force
(#776).

    uv run pytest finders/ubahn/test_ubahn_sat.py
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import brute
import model
import network
import sat_model
import time_sat

TIME_LIMIT = 10.0
entry = {
    "rows": 3,
    "cols": 3,
    "row_numbers": [[0, 0, 0, 2], [0, 0, 0, 2], [0, 0, 0, 0]],
    "col_numbers": [[0, 0, 0, 2], [0, 0, 0, 2], [0, 0, 0, 0]],
}
# A different count for each kind, so a swapped pair of kinds cannot pass.
kinds = {
    "rows": 1,
    "cols": 12,
    "row_numbers": [[1, 2, 3, 4]],
    "col_numbers": [[0, 0, 0, 0]] * 12,
}

all_blank = (((0, 0, 0, 0, 2),) * 2,) * 2
too_many = (((3, 0, 0, 0, 0), (0, 0, 0, 0, 2)), ((2, 0, 0, 0, 0), (1, 0, 0, 0, 1)))


def test_a_fixture_entry_reads_as_the_loop_s_own_outside_numbers():
    # The fixture writes a row or column as cross, branch, straight, turn and leaves the
    # blank count out. A 3x3 board whose top-left 2x2 block is a loop has blank
    # cells in every row and column, and `network.outside_numbers` counts them itself.
    loop = frozenset(network.all_edges(2, 2))
    assert time_sat.fixture_numbers(entry) == network.outside_numbers(loop, 3, 3), (
        "a fixture entry reads as the loop's own outside numbers, blanks included"
    )
    assert time_sat.fixture_numbers(kinds)[0] == (
        tuple(
            {
                network.CROSS: 1,
                network.BRANCH: 2,
                network.STRAIGHT: 3,
                network.TURN: 4,
            }.get(k, 2)
            for k in network.KINDS
        ),
    ), "cross, branch, straight, turn land on their own kinds"

    status, found, cuts = sat_model.uniqueness(
        2, 2, network.outside_numbers(loop, 2, 2), time_limit=10.0
    )
    assert (status, found, cuts) == ("unique", loop, 0), (
        f"2x2 loop: unique, the loop itself, no cut (got {status}, {cuts} cuts)"
    )

    # Two 2x2 loops on a 2x5 board, the middle column blank between them: the
    # numbers force every arm, so the only filling with no dead end is in two
    # parts. Nothing but the connectivity cut can refuse it.
    two_loops = frozenset(
        ((r, c), (r2, c2))
        for (r, c), (r2, c2) in network.all_edges(2, 5)
        if 2 not in (c, c2)
    )
    assert None not in network.kind_grid(two_loops, 2, 5) and network.why_not_network(
        two_loops, 2, 5
    ).startswith("not connected"), "two loops: no dead end, and not a network"
    status, found, cuts = sat_model.uniqueness(
        2, 5, network.outside_numbers(two_loops, 2, 5), time_limit=TIME_LIMIT
    )
    assert (status, found) == ("infeasible", None) and cuts > 0, (
        f"two loops: infeasible, by a cut (got {status}, {cuts} cuts)"
    )

    status, found, cuts = sat_model.uniqueness(
        2, 2, network.outside_numbers(loop, 2, 2), time_limit=0.0
    )
    assert (status, found) == ("timeout", None), f"no time: timeout (got {status})"

    # A time limit too short to finish is a timeout whatever the solver had found
    # by then, never "unique": the answer is read off the output, not the clock.
    status, found, cuts = sat_model.uniqueness(
        2, 2, network.outside_numbers(loop, 2, 2), time_limit=1e-9
    )
    assert status == "timeout", (
        f"a time limit of a nanosecond: timeout, never unique (got {status})"
    )
    for name, numbers in (
        ("every cell blank", all_blank),
        ("3 turns in a row of 2", too_many),
    ):
        status, found, _ = sat_model.uniqueness(2, 2, numbers, time_limit=TIME_LIMIT)
        reference, _ = model.uniqueness(
            2, 2, numbers, "flow", time_limit=TIME_LIMIT, workers=1
        )
        assert (status, found, reference) == ("infeasible", None, "infeasible"), (
            f"{name}: infeasible (got {status}; CP-SAT says {reference})"
        )

    assert sat_model.fillings(
        2, 2, network.outside_numbers(loop, 2, 2), cap=10
    ) == sat_model.Fillings(1, 0, False), (
        "fillings: the 2x2 loop is the one filling, in one part"
    )
    assert sat_model.fillings(
        2, 5, network.outside_numbers(two_loops, 2, 5), cap=10
    ) == sat_model.Fillings(0, 1, False), (
        "fillings: the two loops are the one filling, in two parts"
    )


def test_the_verdict_matches_the_brute_force_count_on_all_sets():
    space = brute.two_crosses_in_r2()
    wrong = []
    space_cuts = 0
    for numbers, count in space.by_numbers.items():
        status, found, cuts = sat_model.uniqueness(4, 4, numbers, time_limit=TIME_LIMIT)
        space_cuts += cuts
        if (
            status != ("unique" if count == 1 else "not_unique")
            or found not in space.valid
        ):
            wrong.append((numbers, count, status))
    assert not wrong, (
        f"the verdict matches the brute-force count on all {len(space.by_numbers)} "
        f"sets of outside numbers, each with a brute-force network, {space_cuts} "
        f"cuts in all (first mismatch: {wrong[:1]})"
    )
    shared = next(numbers for numbers, count in space.by_numbers.items() if count == 2)
    assert sat_model.fillings(4, 4, shared, cap=10) == sat_model.Fillings(
        2, 0, False
    ) and sat_model.fillings(4, 4, shared, cap=1) == sat_model.Fillings(1, 0, True), (
        "fillings: 2 networks share a set of numbers; a cap of 1 stops at 1 and says so"
    )


def test_the_cut_keeps_the_network_beside_a_two_part_filling():
    # Two 4x4 sets of numbers that a filling in two parts shares with a network,
    # so a cut has to fire and must not take the network with it. `fillings`
    # counts both sorts without any cut; CP-SAT gives the verdict.
    CUT_AND_NETWORK = (
        (
            "one network beside one filling in two parts",
            (
                ((2, 0, 0, 0, 2), (4, 0, 0, 0, 0), (2, 1, 0, 0, 1), (2, 1, 0, 0, 1)),
                ((2, 0, 0, 0, 2), (4, 0, 0, 0, 0), (2, 1, 0, 0, 1), (2, 1, 0, 0, 1)),
            ),
            sat_model.Fillings(1, 1, False),
            "unique",
        ),
        (
            "two networks beside two fillings in two parts",
            (
                ((2, 0, 0, 0, 2), (2, 2, 0, 0, 0), (2, 2, 0, 0, 0), (2, 0, 0, 0, 2)),
                ((2, 1, 0, 0, 1),) * 4,
            ),
            sat_model.Fillings(2, 2, False),
            "not_unique",
        ),
    )
    for name, numbers, expected, verdict in CUT_AND_NETWORK:
        counted = sat_model.fillings(4, 4, numbers, cap=10)
        reference, _ = model.uniqueness(
            4, 4, numbers, "flow", time_limit=TIME_LIMIT, workers=1
        )
        assert (counted, reference) == (expected, verdict), (
            f"{name}: counted so, and CP-SAT says {verdict}"
        )
        status, found, cuts = sat_model.uniqueness(4, 4, numbers, time_limit=TIME_LIMIT)
        assert (
            status == verdict
            and cuts > 0
            and found is not None
            and not network.why_not_network(found, 4, 4)
            and network.outside_numbers(found, 4, 4) == numbers
        ), f"{name}: {verdict}, with a cut and a network (got {status}, {cuts} cuts)"


def test_the_fixture_holds_15_puzzles():
    puzzles = time_sat.fixture_puzzles()
    assert len(puzzles) == 15, f"the fixture holds 15 puzzles (got {len(puzzles)})"
    for puzzle in puzzles:
        rows, cols = puzzle["rows"], puzzle["cols"]
        numbers = time_sat.fixture_numbers(puzzle)
        status, found, cuts = sat_model.uniqueness(
            rows, cols, numbers, time_limit=TIME_LIMIT
        )
        reference, _ = model.uniqueness(
            rows, cols, numbers, "flow", time_limit=TIME_LIMIT, workers=1
        )
        assert status == reference and status in ("unique", "not_unique"), (
            f"{puzzle['name']}: {status} as CP-SAT says ({reference}), {cuts} cuts"
        )
        assert (
            found is not None
            and not network.why_not_network(found, rows, cols)
            and network.outside_numbers(found, rows, cols) == numbers
        ), f"{puzzle['name']}: the network found is one, with the puzzle's numbers"
