"""The hybrid finder's CLI (#783), black-box: hunts, `verify` and `classify`.

A fresh 4x4 hunt with no condition, then with circles and the kind-count
condition: every example must be one of the brute force's valid hybrid grids
for those conditions, and no two examples the same grid under the symmetry
those conditions leave. Then `verify DIR` over hand-written records, each a
grid `test_ubahn_hybrid.py` works out by hand; the `classify` command against
the decision log's table, § Hybrid; and the flags the finder refuses. Every
run that solves names `--engine pysat-lazy` but the last, which leaves the flag
out and reads the default engine off the records; the refused runs stop
before any engine is asked. One worker.

A slow test, outside the gate: `just test-slow` runs it (its `slow`
mark). Its time on one core is in
`docs/research/2026-10-22-ubahn-suite-times.md`.

    uv run pytest finders/ubahn/test_ubahn_hybrid_hunt.py
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import brute
import hybrid
import hybrid_engines
import network
from cli_checks import read_jsonl, run_cli
from dedupe import canonical_key
from verified_io import read_verified

FINDER = HERE / "hybrid_finder.py"
BOARD = ["--rows", "4", "--cols", "4", "--timeout", "10", "--engine", "pysat-lazy"]


def finder_for(circles=(), exactly=None, blank_strip=False, rows=4, cols=4):
    return hybrid_engines.HybridFinder(
        hybrid.Conditions(
            rows,
            cols,
            frozenset(map(hybrid.parse_cell, circles)),
            network.Exactly.parse(exactly) if exactly else None,
            blank_strip,
        )
    )


def record(net, rows=4, cols=4, **fields):
    """The record the finder writes for `net` under no condition, then
    `fields` laid over it: how a damaged or unmet record is made."""
    finder = finder_for(
        rows=rows, cols=cols, blank_strip=fields.get("blank_strip", False)
    )
    return {**finder.record(hybrid_engines.Candidate(finder.conditions, net)), **fields}


def network_of(rec):
    return finder_for().candidate_from_record(rec).network


def transposed(net):
    return frozenset(hybrid_engines.mirror(edge) for edge in net)


def mirrored(net, cols=4):
    return frozenset(
        tuple(sorted(((r, cols - 1 - c), (r2, cols - 1 - c2))))
        for (r, c), (r2, c2) in net
    )


def kinds(net, rows=4, cols=4):
    return network.kind_grid(net, rows, cols)


def canonical_of(net, finder):
    """The dedupe key a hunt files `net` under."""
    return canonical_key(
        finder.key(hybrid_engines.Candidate(finder.conditions, net)), finder.symmetry
    )


def meeting(names, exactly=None):
    circles = [hybrid.parse_cell(name) for name in names]
    return {
        net
        for net in brute.hybrid_grids(4, 4)
        if not hybrid.why_not_hybrid(
            net, hybrid.Conditions(4, 4, circles=frozenset(circles))
        )
        and (exactly is None or network.Exactly.parse(exactly).holds(net, 4, 4))
    }


def hunt(d, name, *flags, seeds="0:40"):
    out = Path(d) / name
    r = run_cli(
        FINDER, *BOARD, *flags, "--out", str(out), f"--seeds={seeds}", "--workers", "1"
    )
    assert r.returncode == 0, f"{name}: the hunt exits 0 (stderr: {r.stderr[-500:]})"
    return (
        read_jsonl(out / "examples.jsonl"),
        json.loads((out / "summary.json").read_text()),
        read_jsonl(out / "progress.jsonl"),
        json.loads((out / "run.json").read_text()).get("config"),
    )


def accounted(name, summary, seeds=40):
    assert (
        summary.get("seeds_done") == seeds
        and summary["examples"] + summary["duplicates"] + summary["empty"] == seeds
        and summary["rejected"] == 0
    ), f"{name}: every seed is accounted for, none rejected by verify"


pytestmark = pytest.mark.slow


def test_4x4_the_transpose_of_every_valid_grid_is_a_valid_grid():
    grids = brute.hybrid_grids(4, 4)
    # The board has number cells above and on the left only, so its one symmetry
    # is the reflection in the main diagonal, which swaps the two sides. A
    # left-right mirror image moves the grid away from its row numbers: of the
    # 18 grids, every transpose is a grid and some mirror images are not.
    assert all(transposed(net) in grids for net in grids), (
        "4x4: the transpose of every valid grid is a valid grid"
    )
    assert any(mirrored(net) not in grids for net in grids), (
        "4x4: the mirror image of some valid grid is not one"
    )

    # Two valid 6x6 grids with the same kind in every cell: the branches at r4c4
    # and r5c4 face different ways. A repeat is the same network, so they are
    # two grids to the hunt, and each is one with its own transpose.
    PAIR = [
        network.from_drawing(rows)
        for rows in (
            ["┌┬┬┬┬┐", "├┤├┘├┘", "├┤├┐├┐", "├┴┴┴┴┤", "├──┬┬┤", "└──┴┴┘"],
            ["┌┬┬┬┬┐", "├┤├┘├┘", "├┤├┐├┐", "├┴┴┤├┤", "├──┤├┤", "└──┴┴┘"],
        )
    ]
    finder = hybrid_engines.HybridFinder(hybrid.Conditions(6, 6))
    pair = [hybrid_engines.Candidate(finder.conditions, net) for net in PAIR]
    assert (
        PAIR[0] != PAIR[1]
        and kinds(PAIR[0], 6, 6) == kinds(PAIR[1], 6, 6)
        and all(finder.verify(candidate).ok for candidate in pair)
    ), "6x6: two valid grids share every cell's kind"

    def canonical(candidate):
        return canonical_key(finder.key(candidate), finder.symmetry)

    assert canonical(pair[0]) != canonical(pair[1]) and all(
        canonical(candidate)
        == canonical(
            hybrid_engines.Candidate(finder.conditions, transposed(candidate.network))
        )
        for candidate in pair
    ), "6x6: the hunt keeps them apart, and folds each onto its transpose"

    with tempfile.TemporaryDirectory() as d:
        examples, summary, _, config = hunt(d, "no condition")
        nets = [network_of(ex) for ex in examples]
        assert len(nets) >= 5, f"no condition: the hunt wrote examples ({len(nets)})"
        assert all(net in grids for net in nets), (
            "no condition: every example is a brute-force hybrid grid"
        )
        assert all(
            tuple(ex["__dedupe_key__"])
            == canonical_of(net, finder_for())
            == canonical_of(transposed(net), finder_for())
            for ex, net in zip(examples, nets, strict=True)
        ), (
            "no condition: a dedupe key is the one the finder files the network under, "
            "the same for its transpose"
        )
        assert all(transposed(a) != b for a in nets for b in nets if a != b), (
            "no condition: no example is the transpose of another"
        )
        assert summary.get("duplicates", 0) > 0, (
            f"no condition: the hunt met and dropped repeats ({summary.get('duplicates')})"
        )
        accounted("no condition", summary)
        assert all(
            (ex["rows"], ex["cols"], ex["circles"], ex["exactly"]) == (4, 4, [], None)
            and ex["blank_strip"] is False
            and ex["engine"] == "pysat-lazy"
            and ex["drawing"] == hybrid.drawing(net, 4, 4)
            for ex, net in zip(examples, nets, strict=True)
        ), (
            "no condition: a record carries its conditions, its engine and the "
            "board's drawing"
        )
        assert (
            (config["rows"], config["cols"], config["circles"], config["exactly"])
            == (4, 4, [], None)
            and config["blank_strip"] is False
            and config["engine"] == "pysat-lazy"
            and config["timeout"] == 10.0
        ), (
            "no condition: run.json records the board, the conditions, the engine "
            "and the timeout"
        )

        examples, summary, _, _ = hunt(d, "r2c2", "--circles", "r2c2")
        nets = [network_of(ex) for ex in examples]
        want = meeting(["r2c2"])
        assert nets and all(net in want for net in nets), (
            f"r2c2 circled: every example is one of the brute force's {len(want)} "
            f"({len(nets)} examples)"
        )
        assert all(transposed(a) != b for a in nets for b in nets if a != b) and {
            canonical_of(net, finder_for(["r2c2"])) for net in want
        } == {tuple(ex["__dedupe_key__"]) for ex in examples}, (
            "r2c2 circled: no example is the transpose of another, and all of "
            "the grids are reached up to it"
        )
        assert all(
            ex["circles"] == ["r2c2"]
            and ex["drawing"] == hybrid.drawing(net, 4, 4, [(1, 1)])
            for ex, net in zip(examples, nets, strict=True)
        ), "r2c2 circled: the record draws the circle"
        accounted("r2c2 circled", summary)

        examples, summary, _, _ = hunt(d, "r2c4", "--circles", "r2c4")
        nets = [network_of(ex) for ex in examples]
        want = meeting(["r2c4"])
        assert len(nets) == len(want) and set(nets) == want, (
            f"r2c4 circled: every one of the brute force's {len(want)} grids is an "
            f"example, each once ({len(nets)} examples)"
        )
        assert all(
            tuple(ex["__dedupe_key__"])
            == canonical_of(net, finder_for(["r2c4"]))
            != canonical_of(transposed(net), finder_for(["r2c4"]))
            for ex, net in zip(examples, nets, strict=True)
        ), "r2c4 circled: a dedupe key is the network as it stands"
        accounted("r2c4 circled", summary)

        # A kind-count condition names a row or a column, which the transpose
        # swaps: it leaves no symmetry either. No cross sits on the border, so
        # `0:cross:r1` keeps every grid while still naming a row the transpose moves.
        examples, summary, _, _ = hunt(d, "no cross in r1", "--exactly", "0:cross:r1")
        nets = [network_of(ex) for ex in examples]
        assert nets and all(
            tuple(ex["__dedupe_key__"])
            == canonical_of(net, finder_for(exactly="0:cross:r1"))
            for ex, net in zip(examples, nets, strict=True)
        ), "no cross in r1: a dedupe key is the network as it stands"
        assert any(transposed(a) == b for a in nets for b in nets if a != b), (
            f"no cross in r1: a grid and its transpose are two examples ({len(nets)})"
        )
        accounted("no cross in r1", summary)

        examples, summary, _, _ = hunt(
            d, "two crosses", "--circles", "c1:turn c4:turn", "--exactly", "2:cross:r2"
        )
        nets = [network_of(ex) for ex in examples]
        want = meeting(["c1:turn", "c4:turn"], "2:cross:r2")
        assert len(want) == 2 and len(nets) == 2 and set(nets) == want, (
            f"2 crosses in r2, c1:turn and c4:turn circled: every one of the brute "
            f"force's {len(want)} grids is an example, each once ({len(nets)})"
        )
        assert all(
            ex["circles"] == ["c1:turn", "c4:turn"] and ex["exactly"] == "2:cross:r2"
            for ex in examples
        ), "2 crosses in r2 with circles: the record carries both conditions"
        accounted("2 crosses in r2 with circles", summary)

        examples, summary, _, _ = hunt(d, "blank strip", "--blank-strip")
        nets = [network_of(ex) for ex in examples]
        with_blank = brute.hybrid_grids(4, 4, blank_strip=True)
        assert nets and all(net in with_blank for net in nets), (
            f"blank strip on: every example is a grid of the five-strip board "
            f"({len(nets)} examples)"
        )
        assert all(
            ex["blank_strip"] is True
            and ex["drawing"] == hybrid.drawing(net, 4, 4, blank_strip=True)
            for ex, net in zip(examples, nets, strict=True)
        ), "blank strip on: the record says so and draws the fifth strip"

        examples, summary, progress, _ = hunt(
            d, "no grid", "--circles", "r2c2 r2c4", seeds="0:3"
        )
        reasons = [
            e.get("empty_reason") for e in progress if e.get("outcome") == "empty"
        ]
        assert (
            not examples
            and len(reasons) == 3
            and all("infeasible" in reason for reason in reasons)
        ), (
            f"r2c2 and r2c4 circled: no example, three seeds empty as infeasible "
            f"({reasons})"
        )


def test_verify_exits_0_stderr():
    # The grids are the ones `test_ubahn_hybrid.py` works out by hand.
    FOUR_LOOPS = network.from_drawing(["┌┐┌┐", "└┼┼┘", "┌┼┼┐", "└┘└┘"])
    C_SHAPE = network.from_drawing(["┌┐┌┐", "└┼┤│", "┌┼┤│", "└┘└┘"])
    LOOP2 = network.from_drawing(["┌┐", "└┘"])
    U_SHAPE = network.from_drawing(["┌┐┌┐", "├┼┼┤", "└┴┴┘"])
    with tempfile.TemporaryDirectory() as d:
        # `verify` reads a hunt directory: a real one-seed hunt, copied per case,
        # its examples replaced by the hand-made records and its progress by one
        # example event for each.
        hunt(d, "base", seeds="0:1")
        base = Path(d) / "base"

        def hunt_dir_of(path, records):
            shutil.copytree(base, path)
            (path / "examples.jsonl").write_text(
                "".join(json.dumps(rec) + "\n" for rec in records)
            )
            (path / "progress.jsonl").write_text(
                "".join(
                    json.dumps(
                        {"event": "seed_done", "seed": seed, "outcome": "example"}
                    )
                    + "\n"
                    for seed in range(len(records))
                )
            )

        out = Path(d) / "cases"
        cases = [
            ("a valid grid", record(FOUR_LOOPS), True, ""),
            (
                "a valid grid with all four crosses circled",
                record(FOUR_LOOPS, circles=["r2c2", "r2c3", "r3c2", "r3c3"]),
                True,
                "",
            ),
            (
                "a valid grid filed under its own kind count",
                record(FOUR_LOOPS, circles=["r2c2"], exactly="2:cross:r2"),
                True,
                "",
            ),
            (
                "a banana that is a rectangle",
                record(LOOP2, 2, 2),
                False,
                "banana at r1c1 is a 2x2 rectangle",
            ),
            (
                "a chocolate that is no rectangle",
                record(U_SHAPE, 3, 4),
                False,
                "chocolate at c1:straight is not a rectangle",
            ),
            (
                "a circled cell whose value is not its region's size",
                record(FOUR_LOOPS, circles=["r2c2", "r1:turn"]),
                False,
                "circle at r1:turn: value 4, region of 16 cells",
            ),
            ("a grid valid with no blank strip", record(C_SHAPE), True, ""),
            (
                "the same grid with the blank strip on",
                record(C_SHAPE, blank_strip=True),
                False,
                "chocolate at r1:blank is not a rectangle",
            ),
            (
                "a valid grid filed under another kind count",
                record(FOUR_LOOPS, exactly="1:cross:r2"),
                False,
                "1:cross:r2",
            ),
            (
                "a valid grid filed under a row off its board",
                record(FOUR_LOOPS, exactly="0:cross:r9"),
                False,
                "r9",
            ),
            (
                "a circle off the board",
                record(FOUR_LOOPS, circles=["r9c1"]),
                False,
                "circle off the board",
            ),
            (
                "a network with a dead end",
                # the first east edge of the top row switched off
                record(
                    FOUR_LOOPS,
                    h=[
                        "0" + record(FOUR_LOOPS)["h"][0][1:],
                        *record(FOUR_LOOPS)["h"][1:],
                    ],
                ),
                False,
                "dead end",
            ),
        ]
        hunt_dir_of(out, [rec for _, rec, _, _ in cases])
        r = run_cli(FINDER, "verify", str(out))
        assert r.returncode == 0, f"verify exits 0 (stderr: {r.stderr[-500:]})"
        _, verdicts = read_verified(out / "verified.jsonl")
        for (name, _, want, reason), v in zip(cases, verdicts, strict=True):
            assert v["ok"] is want, f"verify: {name} -> {want}"
            if reason:
                assert reason in v.get("reason", ""), (
                    f"verify: {name} says why ({reason})"
                )

        for i, (name, damage, reason) in enumerate(
            (
                ("a circle that names no cell", {"circles": ["r2"]}, "rKcK"),
                ("an empty kind-count condition", {"exactly": ""}, "N:KIND:rK"),
                (
                    "an edge row that is not 0s and 1s",
                    {"h": ["x1x", *record(FOUR_LOOPS)["h"][1:]]},
                    "'x1x' of h",
                ),
            )
        ):
            bad = Path(d) / f"bad-{i}"
            hunt_dir_of(bad, [{**record(FOUR_LOOPS), **damage}])
            r = run_cli(FINDER, "verify", str(bad))
            assert (
                r.returncode == 2
                and reason in r.stderr
                and not (bad / "verified.jsonl").exists()
            ), f"verify refuses {name}, exit 2, naming {reason!r}"


def test_classify_stderr():
    # `classify`: the decision log's table, § Hybrid, word for word.
    for flags, word, said in (
        ([], "not_unique", "more than one grid"),
        (["--circles", "r2c2"], "not_unique", "more than one grid"),
        (["--circles", "c1:turn r2c4"], "unique", "exactly one grid"),
        (["--circles", "r1:turn r4c2"], "unique", "exactly one grid"),
        (["--circles", "r2c2 r2c4"], "infeasible", "no grid"),
        (["--circles", "c4:turn r4:turn"], "infeasible", "no grid"),
        (["--circles", "r1c1"], "infeasible", "no grid"),
        (["--exactly", "2:cross:r2"], "not_unique", "more than one grid"),
        (["--exactly", "2:cross:r2", "--circles", "r2c4"], "infeasible", "no grid"),
    ):
        label = " ".join(flags) or "no condition"
        r = run_cli(FINDER, "classify", *BOARD, *flags)
        first = r.stdout.splitlines()[:1]
        assert r.returncode == 0 and first == [f"{word}: {said}"], (
            f"classify {label}: {word}, {said} ({first}, stderr: {r.stderr[-300:]})"
        )
        for limit in ("0", "-1"):
            r = run_cli(FINDER,
                "classify", "--rows", "4", "--cols", "4", "--engine", "pysat-lazy",
                *flags, f"--timeout={limit}",
            )  # fmt: skip
            assert r.returncode == 0 and r.stdout.splitlines() == [
                "timeout: time limit reached"
            ], (
                f"classify {label} on pysat-lazy with a time limit of {limit}: timeout "
                f"({r.stdout.strip()!r}, stderr: {r.stderr[-200:]})"
            )


def test_classify_draws_the_one_grid_of_a_unique_condition():
    r = run_cli(FINDER, "classify", *BOARD, "--circles", "c1:turn r2c4")
    (only,) = meeting(["c1:turn", "r2c4"])
    assert r.stdout.splitlines()[1:] == hybrid.drawing(only, 4, 4, [(-1, 0), (1, 3)]), (
        "classify draws the one grid of a unique condition"
    )


def test_classify_takes_r1_blank_with_the_blank_strip_on():
    with tempfile.TemporaryDirectory() as d:
        board = ["--rows", "4", "--cols", "4"]
        for i, (flags, reason) in enumerate(
            (
                ([*board, "--circles", "r2"], "rKcK"),
                ([*board, "--circles", "r5c1"], "r5c1"),
                ([*board, "--circles", "c5:turn"], "c5:turn"),
                ([*board, "--circles", "r1:blank"], "r1:blank"),
                ([*board, "--exactly", "2:cross"], "N:KIND:rK"),
                ([*board, "--exactly", "2:cross:r5"], "r5"),
                ([*board, "--engine", "abacus"], "abacus"),
                (["--rows", "1", "--cols", "4"], "2x2"),
            )
        ):
            out = Path(d) / str(i)
            r = run_cli(
                FINDER, *flags, "--out", str(out), "--seeds=0:1", "--workers", "1"
            )
            assert r.returncode == 2 and reason in r.stderr and not out.exists(), (
                f"hunt {' '.join(flags)} is refused, exit 2, naming {reason!r}"
            )
            r = run_cli(FINDER, "classify", *flags)
            assert r.returncode == 2 and reason in r.stderr and not r.stdout, (
                f"classify {' '.join(flags)} is refused, exit 2, naming {reason!r}"
            )
        r = run_cli(FINDER,
            "classify", *board, "--engine", "pysat-lazy", "--blank-strip",
            "--circles", "r1:blank",
        )  # fmt: skip
        assert r.returncode == 0 and r.stdout.startswith("infeasible: no grid"), (
            f"classify takes r1:blank with the blank strip on ({r.stdout[:20]!r})"
        )


def test_help_exits_0_and_names_every_flag_and_subcommand():
    r = run_cli(FINDER, "--help")
    assert r.returncode == 0 and all(
        word in r.stdout
        for word in (
            "--circles",
            "--exactly",
            "--blank-strip",
            "--engine",
            "classify",
            "verify",
        )
    ), "--help exits 0 and names every flag and subcommand"


def test_no_engine_the_hunt_exits_0_stderr():
    # The default engine is clingo (Chris's ruling, 2026-12-10).
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "default engine"
        r = run_cli(FINDER,
            "--rows", "4", "--cols", "4", "--timeout", "10",
            "--out", str(out), "--seeds=0:3", "--workers", "1",
        )  # fmt: skip
        assert r.returncode == 0, (
            f"no --engine: the hunt exits 0 (stderr: {r.stderr[-300:]})"
        )
        assert (
            r.returncode == 0
            and json.loads((out / "run.json").read_text())["config"]["engine"]
            == "clingo"
        ), "no --engine: run.json says the hunt ran on clingo"
