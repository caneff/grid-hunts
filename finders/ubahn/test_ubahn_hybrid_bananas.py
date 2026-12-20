"""The condition "at least N banana regions" on the hybrid finder (#792).

A banana region is a region of odd values, over grid cells and number cells
together, as `hybrid.regions` finds them. The pinned 4x4 answers are the
decision log's, § Hybrid: at least N banana regions: of the 18 valid grids
16 have one banana region and 2 have two, so N = 2 leaves 2 grids, N = 3
none, and N = 2 with `r2c4` circled exactly one. The rule reader, the brute
force, each engine and the CLI must all say so. The condition is held to
the rule reader with a kind count on 5x5, listed in full, and with the
blank strip on 6x6, by seed.

One worker.

A slow test, outside the gate: `just test-slow` runs it. Its time on one core is in
`docs/research/2026-10-22-ubahn-suite-times.md`.

    uv run pytest finders/ubahn/test_ubahn_hybrid_bananas.py
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import json
import random

import brute
import hybrid
import hybrid_engines
import hybrid_sat
import network
import pytest
import time_bananas
from cli_checks import run_cli

pytestmark = pytest.mark.slow

FINDER = HERE / "hybrid_finder.py"
BOARD = ["--rows", "4", "--cols", "4", "--timeout", "20"]
TIME_LIMIT = 20.0
# The engines that take the condition.
BANANA_ENGINES = hybrid_engines.taking("min_bananas")
R2C4 = frozenset({(1, 3)})
WORDS = ("infeasible", "unique", "not_unique")

TWO_BANANAS = (
    ("┌─────┬──┐", "├──┬──┤  │", "└──┼──┤  │", "   └──┴──┘"),
    ("┌──┬──┐", "│  ├──┼──┐", "├──┴──┴──┤", "└────────┘"),
)
ONE_BANANA = ("┌──┬──┬──┐", "├──┼──┼──┤", "├──┼──┼──┤", "└──┴──┴──┘")


def drawn(net):
    return tuple(line[13:] for line in hybrid.drawing(net, 4, 4)[4:])


def by_drawing(picture):
    (net,) = [net for net in brute.hybrid_grids(4, 4) if drawn(net) == picture]
    return net


TWO = {by_drawing(picture) for picture in TWO_BANANAS}
ONE = by_drawing(ONE_BANANA)


def test_the_reader_counts_banana_regions():
    for net in TWO:
        assert hybrid.failures(net, hybrid.Conditions(4, 4, min_bananas=2)) == [], (
            "the reader passes a grid with two banana regions asked for two"
        )
        assert hybrid.failures(net, hybrid.Conditions(4, 4, min_bananas=3)) == [
            "2 banana regions, fewer than the 3 asked for"
        ], "the reader refuses it asked for three, by name"
    assert (
        hybrid.why_not_hybrid(ONE, hybrid.Conditions(4, 4, min_bananas=2))
        == "1 banana region, fewer than the 2 asked for"
    ), "the reader refuses a grid with one banana region asked for two"
    assert hybrid.failures(frozenset(), hybrid.Conditions(4, 4, min_bananas=2)) == [
        network.why_not_network(frozenset(), 4, 4)
    ], "a network that is none is refused on that alone"


def test_brute_counts_by_banana_minimum():
    for n, want in (
        (1, ("not_unique", 18)),
        (2, ("not_unique", 2)),
        (3, ("infeasible", 0)),
    ):
        assert brute.classify(4, 4, (), min_bananas=n) == want, (
            f"brute force, at least {n}: {want}"
        )
    assert (
        brute.classify(4, 4, [(1, 3)], min_bananas=2) == ("unique", 1)
        and brute.classify(4, 4, [(1, 3)])[1] > 1
    ), "brute force, at least 2 with r2c4 circled: one grid, where r2c4 alone has more"
    assert brute.classify(4, 4, (), blank_strip=True, min_bananas=2) == (
        "infeasible",
        0,
    ), "brute force, at least 2 with the blank strip: none"


def asked(side, n, circles=frozenset(), blank_strip=False, exactly=None):
    return hybrid.Conditions(side, side, circles, exactly, blank_strip, min_bananas=n)


@pytest.mark.parametrize("name", BANANA_ENGINES)
def test_each_engine_meets_the_banana_minimum(name):
    engine = hybrid_engines.ENGINES[name]

    def classify(conditions):
        return engine.classify(conditions, time_limit=TIME_LIMIT, workers=1)

    status, found = classify(asked(4, 2))
    assert status == "not_unique" and found in TWO, (
        f"{name}, 4x4, at least 2: not_unique, with one of the two grids"
    )
    assert classify(asked(4, 3)) == ("infeasible", None), (
        f"{name}, 4x4, at least 3: no grid, proven, not a timeout"
    )
    assert classify(asked(4, 2, blank_strip=True)) == ("infeasible", None), (
        f"{name}, 4x4, at least 2 with the blank strip: no grid, proven"
    )
    (only,) = [
        net
        for net in TWO
        if not hybrid.why_not_hybrid(
            net, hybrid.Conditions(4, 4, circles=frozenset(R2C4))
        )
    ]
    assert classify(asked(4, 2, R2C4)) == ("unique", only), (
        f"{name}, 4x4, at least 2 with r2c4 circled: the one grid"
    )
    grids = {
        engine.grid(asked(4, 2), random.Random(seed), time_limit=TIME_LIMIT)
        for seed in range(8)
    }
    assert {status for status, _ in grids} == {"found"} and {
        net for _, net in grids
    } <= TWO, f"{name}, 4x4, at least 2: every seed's grid is one of the two"
    assert engine.grid(asked(4, 3), random.Random(0), time_limit=TIME_LIMIT) == (
        "infeasible",
        None,
    ), f"{name}, 4x4, at least 3: a seed's answer is infeasible"


def larger_board(name, exactly, total):
    every = hybrid_sat.listing(
        hybrid.Conditions(5, 5, exactly=exactly),
        hybrid_sat.LAZY,
        cap=total + 1,
        time_limit=TIME_LIMIT,
    )
    count = {net: len(hybrid.bananas(hybrid.values(net, 5, 5))) for net in every.grids}
    most = max(count.values())
    assert len(count) == total and not every.timed_out and most >= 2, (
        f"5x5, {name}: {total} grids, some with two banana regions or more "
        f"(the most: {most})"
    )
    kept = {}
    for n in range(1, most + 2):
        want = kept[n] = {net for net in count if count[net] >= n}
        for connectivity in hybrid_engines.PYSAT_CONNECTIVITIES:
            got = hybrid_sat.listing(
                asked(5, n, exactly=exactly),
                connectivity,
                cap=len(want) + 1,
                time_limit=TIME_LIMIT,
            )
            assert (
                not got.timed_out
                and set(got.grids) == want
                and len(got.grids) == len(want)
            ), (
                f"{connectivity}, 5x5, {name}, at least {n}: the reader's "
                f"{len(want)} grids exactly, each once"
            )
        status, found = hybrid_engines.ENGINES["cpsat"].classify(
            asked(5, n, exactly=exactly), time_limit=TIME_LIMIT, workers=1
        )
        word = WORDS[min(len(want), 2)]
        assert status == word and (found in want or not want), (
            f"cpsat, 5x5, {name}, at least {n}: {word}"
        )
    return kept


@pytest.mark.parametrize("name", BANANA_ENGINES)
def test_blank_strip(name):
    """The condition with the blank strip, where a grid exists: no 5x5 grid
    has the strip, so 6x6, which is not listed in full. Each seed's grid is
    held to the rule reader on the board with the strip, and some seed's
    grid with no condition has fewer banana regions than are asked for
    here, so the condition is what gave these."""
    engine = hybrid_engines.ENGINES[name]
    plain = hybrid.Conditions(6, 6, blank_strip=True)
    fewer, passed = 0, 0
    for seed in range(4):
        _, net = engine.grid(plain, random.Random(seed), time_limit=TIME_LIMIT)
        fewer += len(hybrid.bananas(hybrid.values(net, 6, 6, True))) < 3
        status, net = engine.grid(
            asked(6, 3, blank_strip=True), random.Random(seed), time_limit=TIME_LIMIT
        )
        passed += status == "found" and not hybrid.failures(
            net, hybrid.Conditions(6, 6, blank_strip=True, min_bananas=3)
        )
    assert passed == 4 and fewer >= 1, (
        f"{name}, 6x6 with the blank strip, at least 3: the reader passes all "
        f"4 seeds' grids ({passed}); with no condition {fewer} of 4 had fewer"
    )


def hunt(d, name, *flags, seeds=6):
    out = Path(d) / name
    r = run_cli(
        FINDER,
        *BOARD,
        *flags,
        "--out",
        str(out),
        f"--seeds=0:{seeds}",
        "--workers",
        "1",
    )
    assert r.returncode == 0, f"{name}: the hunt exits 0 (stderr: {r.stderr[-500:]})"
    progress = (out / "progress.jsonl").read_text().splitlines()
    return (
        [
            json.loads(line)
            for line in (out / "examples.jsonl").read_text().splitlines()
        ],
        [
            e.get("empty_reason")
            for e in map(json.loads, progress)
            if e.get("outcome") == "empty"
        ],
        json.loads((out / "summary.json").read_text()),
        json.loads((out / "run.json").read_text()).get("config"),
    )


def test_verify_holds_the_banana_minimum():
    reader = hybrid_engines.HybridFinder(hybrid.Conditions(4, 4))
    for net in TWO:
        assert reader.verify(hybrid_engines.Candidate(asked(4, 2), net)).ok, (
            "verify passes a grid with two banana regions asked for two"
        )
    verdict = reader.verify(hybrid_engines.Candidate(asked(4, 2), ONE))
    assert (
        not verdict.ok
        and verdict.reason == "1 banana region, fewer than the 2 asked for"
    ), f"verify rejects a grid with one, naming the count ({verdict.reason!r})"
    record = reader.record(hybrid_engines.Candidate(asked(4, 2), ONE))
    assert record["min_bananas"] == 2, "the record carries the condition"
    assert (
        reader.candidate_from_record(record).conditions == asked(4, 2)
        and not reader.verify(reader.candidate_from_record(record)).ok
    ), "a record read back asks for what it was found under, so verify rejects it"
    for bad in (-3, True, None, "2", 2.0):
        try:
            reader.candidate_from_record({**record, "min_bananas": bad})
            said = "no refusal"
        except ValueError as e:
            said = str(e)
        assert said == f"min_bananas is {bad!r}: it is a whole number, 0 or more", (
            f"a record whose min_bananas is {bad!r} is refused, by name ({said})"
        )
    del record["min_bananas"]
    assert reader.candidate_from_record(record).conditions.min_bananas == 0, (
        "a record of a hunt from before the condition asks for none"
    )


@pytest.mark.parametrize("engine", BANANA_ENGINES)
def test_the_command_line_takes_min_bananas(engine, tmp_path):
    d = tmp_path
    flags = ("--engine", engine)
    examples, _, summary, config = hunt(
        d, f"{engine} two", *flags, "--min-bananas", "2"
    )
    reader = hybrid_engines.HybridFinder(hybrid.Conditions(4, 4))
    nets = {reader.candidate_from_record(ex).network for ex in examples}
    # The two grids are each other's image in the main diagonal, which the
    # hunt dedupes under, so they are one example.
    assert (
        len(examples) == 1
        and nets <= TWO
        and summary["duplicates"] == 5
        and summary["rejected"] == 0
    ), (
        f"{engine}, --min-bananas 2: one example, one of the two grids, the "
        f"other seeds its repeats, none rejected by verify ({len(nets)} found)"
    )
    assert config.get("min_bananas") == 2 and all(
        ex.get("min_bananas") == 2 for ex in examples
    ), f"{engine}, --min-bananas 2: run.json and every record carry it"
    examples, _, _, _ = hunt(
        d, f"{engine} two, r2c4", *flags, "--min-bananas", "2", "--circles", "r2c4"
    )
    assert (
        len(examples) == 1
        and reader.candidate_from_record(examples[0]).network in TWO
        and not hybrid.why_not_hybrid(
            reader.candidate_from_record(examples[0]).network,
            hybrid.Conditions(4, 4, circles=frozenset(R2C4)),
        )
    ), (
        f"{engine}, --min-bananas 2 with r2c4 circled: one example, a grid "
        "with two banana regions and r2c4 a valid circle"
    )
    examples, empty, _, _ = hunt(
        d, f"{engine} three", *flags, "--min-bananas", "3", seeds=2
    )
    assert not examples and empty == ["infeasible: no grid meets the conditions"] * 2, (
        f"{engine}, --min-bananas 3: every seed says no grid meets the conditions"
    )
    for more, want in (
        (("--min-bananas", "2", "--exactly", "2:cross:r2"), "infeasible: no grid"),
        (("--min-bananas", "2"), "not_unique: more than one grid"),
        (("--min-bananas", "3"), "infeasible: no grid"),
        (("--min-bananas", "2", "--circles", "r2c4"), "unique: exactly one grid"),
        (("--min-bananas", "2", "--blank-strip"), "infeasible: no grid"),
    ):
        r = run_cli(FINDER, *BOARD, *flags, *more, "classify")
        assert r.returncode == 0 and r.stdout.splitlines()[:1] == [want], (
            f"{engine}, classify {' '.join(more)}: {want}"
        )


def reason(stderr):
    """A refusal's last line from the flag's name on, less the program's
    name and argparse's "error:" in front of it."""
    line = stderr.strip().splitlines()[-1]
    return line[line.index("--min-bananas") :] if "--min-bananas" in line else line


def test_min_bananas_below_one_is_refused():
    for bad in ("0", "-1"):
        r = run_cli(FINDER, *BOARD, "--min-bananas", bad, "classify")
        assert (
            r.returncode == 2
            and r.stderr.strip()
            == f"hybrid_finder: --min-bananas takes 1 or more, got {bad}"
        ), f"--min-bananas {bad} is refused, by name"
    for bad in ("0", "-1"):
        r = run_cli(HERE / "brute.py", "4", "4", "--min-bananas", bad)
        hybrid_r = run_cli(FINDER, *BOARD, "--min-bananas", bad, "classify")
        assert (
            r.returncode == 2
            and reason(r.stderr) == reason(hybrid_r.stderr)
            and "--min-bananas" in reason(r.stderr)
        ), f"brute.py --min-bananas {bad} is refused the same way"
    assert "--min-bananas" in run_cli(FINDER, "--help").stdout, (
        "the usage text names the flag"
    )


def test_time_bananas_measures_one_row():
    row = time_bananas.measure(4, 2, 0, "pysat-lazy", TIME_LIMIT)
    assert (row["status"], row["bananas"], row["reader_ok"]) == (
        "found",
        2,
        True,
    ) and row["seconds"] >= 0, (
        "a timing row for 4x4, at least 2: found, two banana regions, passed "
        "by the reader"
    )
    row = time_bananas.measure(4, 3, 0, "pysat-lazy", TIME_LIMIT)
    assert (row["status"], row["bananas"], row["reader_ok"]) == (
        "infeasible",
        None,
        False,
    ), "a timing row for 4x4, at least 3: infeasible, no grid for the reader"
    rows = [
        {"min_bananas": 0, "status": "found", "seconds": 1.0, "reader_ok": True},
        {"min_bananas": 5, "status": "found", "seconds": 2.0, "reader_ok": True},
        {"min_bananas": 5, "status": "found", "seconds": 4.0, "reader_ok": True},
        {"min_bananas": 5, "status": "timeout", "seconds": 60.0, "reader_ok": False},
        {"min_bananas": 9, "status": "timeout", "seconds": 60.0, "reader_ok": False},
    ]
    assert time_bananas.report(rows)[2:] == [
        "| none | 1 | 1 | 0 | 1 | 1.000 | 1.000 | 1.000 |",
        "| 5 | 3 | 2 | 1 | 2 | 3.000 | 3.000 | 4.000 |",
        "| 9 | 1 | 0 | 1 | 0 | - | - | - |",
    ], "the timing table: a timeout is in its own column and out of the times"


def test_larger_board_with_no_kind_count():
    larger_board("no kind count", None, 31)


def test_larger_board_with_two_branches_in_r1():
    two_branches = network.Exactly.parse("2:branch:r1")
    kept = larger_board("2 branches in r1", two_branches, 8)
    assert [len(kept[n]) for n in sorted(kept)] == [8, 8, 1, 1, 1, 1, 0], (
        "5x5, 2 branches in r1: 7 grids have two banana regions and one has "
        "six, so at least 3 leaves exactly one"
    )
    for name in BANANA_ENGINES:
        engine = hybrid_engines.ENGINES[name]
        (only,) = kept[3]
        assert engine.classify(
            asked(5, 3, exactly=two_branches), time_limit=TIME_LIMIT, workers=1
        ) == ("unique", only), (
            f"{name}, 5x5, 2 branches in r1 with at least 3: the one grid"
        )
