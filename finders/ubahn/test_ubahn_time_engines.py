"""The three-engine timing script (#786), black-box on a 4x4 board.

`run` must account for every seed exactly once under the 4x4 answers of the
decision log (§ Hybrid: the 4x4 answers), and `report` must put each solve in
the right column. No time is asserted: where a time column is read, the
seconds are written by hand in the test, so the number is arithmetic on a
tally. One worker; a few seconds in all.

    uv run pytest finders/ubahn/test_ubahn_time_engines.py
"""

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECORD = HERE.parent.parent / "docs/research/2026-10-11-u-bahn-hybrid-engine-timing"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import hybrid
import time_engines
from hybrid_engines import ENGINES


def circled(*names):
    return hybrid.Conditions(4, 4, frozenset(map(hybrid.parse_cell, names)))


def raises(fn, error):
    try:
        fn()
    except error:
        return True
    return False


class Broken:
    @staticmethod
    def grid(conditions, rng, *, time_limit):
        return hybrid.Sampled("found", frozenset())


Solve, Ran = time_engines.Solve, time_engines.Ran


def ran_of(engine, case, rows, *, call="grid", asked=None, capped=False):
    solves = tuple(Solve(engine, case, seed, *row) for seed, row in enumerate(rows))
    return Ran(engine, case, call, asked or len(solves), 60.0, solves, capped)


HEAD = (
    "| Case | Engine | Seeds | Found | Proven impossible | Timed out "
    "| Solves timed | Median ms | Mean ms | 90th ms | Max ms "
    "| Cuts | Conflicts |"
)


def cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = time_engines.main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


def solve_lines(path):
    return sum('"solve"' in line for line in path.read_text().splitlines())


def progress_file(path, *lines):
    path.write_text("".join(json.dumps(line) + "\n" for line in lines))
    return str(path)


def asked(engine, count, case="8x8"):
    return {
        "asked": {
            "engine": engine,
            "case": case,
            "call": "grid",
            "asked": count,
            "timeout": 60.0,
        }
    }


def solved(engine, seed, status, seconds, case="8x8"):
    return {
        "solve": {
            "engine": engine,
            "case": case,
            "seed": seed,
            "status": status,
            "seconds": seconds,
        }
    }


def test_the_engine_timing_tool():
    OPEN = time_engines.Case("4x4", "grid", hybrid.Conditions(4, 4))
    NO_GRID = time_engines.Case("4x4 r1c1", "grid", circled("r1c1"))

    ONE_GRID = time_engines.Case("4x4 one", "classify", circled("c1:turn", "r2c4"))
    CLASSIFIED = {
        "infeasible": time_engines.Case("4x4 none", "classify", circled("r1c1")),
        "unique": ONE_GRID,
        "not_unique": time_engines.Case("4x4 four", "classify", circled("r2c2")),
    }

    for engine in ENGINES:
        ran = time_engines.run(engine, OPEN, range(3), timeout=60.0)
        assert [s.seed for s in ran.solves] == [0, 1, 2], (
            f"{engine}: one solve per seed, in order"
        )
        assert [s.status for s in ran.solves] == ["found"] * 3, (
            f"{engine}: every seed of the open 4x4 finds a grid"
        )
        assert (ran.engine, ran.case, ran.call, ran.asked, ran.timeout) == (
            engine,
            "4x4",
            "grid",
            3,
            60.0,
        ) and not ran.capped, (
            f"{engine}: a run names its engine, case, call, seeds asked and limit"
        )
        assert all(
            (s.cuts is not None) == engine.startswith("pysat") and s.conflicts is None
            for s in ran.solves
        ), f"{engine}: cuts are counted on the PySAT engine only, conflicts on none"
        ran = time_engines.run(engine, NO_GRID, range(2), timeout=60.0)
        assert [s.status for s in ran.solves] == ["infeasible"] * 2, (
            f"{engine}: r1c1 circled is proven to have no grid, each seed"
        )
        for word, case in CLASSIFIED.items():
            ran = time_engines.run(engine, case, range(2), timeout=60.0)
            assert [s.status for s in ran.solves] == [word] * 2, (
                f"{engine}: classify says {word}, each repeat"
            )

        ran = time_engines.run(engine, OPEN, range(5), timeout=0.0, cap_after=5)
        assert [s.status for s in ran.solves] == ["timeout"] * 5, (
            f"{engine}: a solve the limit stopped is a timeout"
        )
        assert not ran.capped, f"{engine}: five timeouts of five asked is not a cap"
        ran = time_engines.run(engine, OPEN, range(5), timeout=0.0, cap_after=2)
        assert (
            [s.seed for s in ran.solves] == [0, 1] and ran.capped and ran.asked == 5
        ), f"{engine}: the case stops when its first 2 seeds all time out"

    # The cap reads the first seeds only: a timeout after a found grid stops
    # nothing.
    first = time_engines.run("pysat-lazy", OPEN, range(1), timeout=60.0)
    progress = []
    ran = time_engines.run(
        "pysat-lazy",
        OPEN,
        range(4),
        timeout=0.0,
        cap_after=2,
        done=first.solves,
        progress=progress.append,
    )
    assert ran.solves[0] == first.solves[0] and [s.seed for s in progress] == [
        1,
        2,
        3,
    ], "a seed already solved is kept and not solved again"
    assert [s.status for s in ran.solves] == ["found"] + [
        "timeout"
    ] * 3 and not ran.capped, "timeouts after a found first seed are no cap"
    ran = time_engines.run(
        "pysat-lazy", OPEN, range(1, 4), timeout=60.0, cap_after=2, done=ran.solves[1:3]
    )
    assert [s.seed for s in ran.solves] == [1, 2] and ran.capped, (
        "a rerun over two recorded timeouts is capped with no new solve"
    )

    real = ENGINES["pysat-lazy"]

    try:
        ENGINES["pysat-lazy"] = Broken
        assert raises(
            lambda: time_engines.run("pysat-lazy", OPEN, range(1), timeout=60.0),
            RuntimeError,
        ), "a found grid the rule reader refuses stops the run"
    finally:
        ENGINES["pysat-lazy"] = real
    TALLY = [
        ran_of(
            "cpsat",
            "8x8",
            [("found", 0.125), ("found", 0.25), ("found", 0.5), ("timeout", 60.0)],
        ),
        ran_of(
            "pysat-lazy",
            "8x8",
            [("found", 0.0625, cuts, 0) for cuts in (1, 2, 3, 4)],
        ),
        ran_of(
            "pysat-propagator",
            "8x8",
            [("found", 0.0625, 1, 7), ("found", 0.0625, 1, 9)],
        ),
        ran_of("cpsat", "10x10", [("found", 0.5)] * 2),
        ran_of("pysat-lazy", "10x10", [("found", 0.25, 0, 0)] * 2),
        ran_of("pysat-propagator", "10x10", [("found", 0.3125, 0, 0)] * 2),
        ran_of("cpsat", "none", [("infeasible", 0.5)] * 3, call="classify"),
        ran_of(
            "pysat-lazy",
            "none",
            [("timeout", 60.0, 0, 0)] * 20,
            call="classify",
            asked=100,
            capped=True,
        ),
        ran_of(
            "pysat-propagator",
            "none",
            [("infeasible", 0.25, 0, 3)] * 2,
            call="classify",
            asked=100,
        ),
        ran_of("cpsat", "one", [("unique", 0.5)] * 2, call="classify"),
    ]
    text = time_engines.report(TALLY)
    assert HEAD in text, "report has the table's columns"
    for name, row in {
        "a timed-out solve is its own column, labelled capped, and left out of "
        "the time columns": "| 8x8 | cpsat | 4 | 3 | 0 | 1 (capped) "
        "| 3 | 250.0 | 291.7 | 500.0 | 500.0 | - | - |",
        "the lazy engine's cuts, added up over its timed solves": "| 8x8 | pysat-lazy | 4 | 4 | 0 | 0 "
        "| 4 | 62.5 | 62.5 | 62.5 | 62.5 | 10 | 0 |",
        "the propagator engine's conflicts": "| 8x8 | pysat-propagator | 2 | 2 | 0 "
        "| 0 | 2 | 62.5 | 62.5 | 62.5 | 62.5 | 2 | 16 |",
        "a proof of no grid is its own column": "| none | cpsat | 3 | 0 | 3 | 0 "
        "| 3 | 500.0 | 500.0 | 500.0 | 500.0 | - | - |",
        "a case the cap rule stopped says so, with no time": "| none | pysat-lazy "
        "| 20 of 100 (capped: first 20 seeds all timed out) | 0 | 0 | 20 (capped) "
        "| 0 | - | - | - | - | - | - |",
        "a case cut short says incomplete": "| none | pysat-propagator "
        "| 2 of 100 (incomplete) | 0 | 2 | 0 "
        "| 2 | 250.0 | 250.0 | 250.0 | 250.0 | 0 | 6 |",
        "a classify that found a grid keeps its word": "| one | cpsat | 2 "
        "| 2 (unique) | 0 | 0 | 2 | 500.0 | 500.0 | 500.0 | 500.0 | - | - |",
    }.items():
        assert row in text, f"report: {name}"
    assert (
        text.index("| 8x8 | cpsat")
        < text.index("| 8x8 | pysat-lazy")
        < text.index("| 10x10 | cpsat")
        < text.index("| none | cpsat")
    ), "report rows keep the order the runs came in"

    for name, row in {
        "250 over 62.5 is 4 times, capped by the CP-SAT timeout": "| 8x8 "
        "| pysat-lazy | 250.0 | 62.5 | 4.00 (capped) |",
        "500 over 250 is 2 times": "| 10x10 | pysat-lazy | 500.0 | 250.0 | 2.00 |",
        "500 over 312.5 is 1.6 times": "| 10x10 | pysat-propagator | 500.0 "
        "| 312.5 | 1.60 |",
        "an engine with no timed solve has no ratio": "| none | pysat-lazy "
        "| 500.0 | - | unknown (capped) |",
    }.items():
        assert row in text, f"bar: {name}"
    assert (
        "- `pysat-lazy` is at least 2 times faster than `cpsat` at 8x8 and "
        "10x10: yes (capped)" in text
    ), "bar: exactly 2 times at 10x10 and 4 at 8x8 meets it, capped"
    assert (
        "- `pysat-propagator` is at least 2 times faster than `cpsat` at 8x8 "
        "and 10x10: no" in text
    ), "bar: 1.6 times at 10x10 does not meet it"
    without = time_engines.report([r for r in TALLY if r.case != "10x10"])
    assert (
        "- `pysat-lazy` is at least 2 times faster than `cpsat` at 8x8 and "
        "10x10: unknown" in without
    ), "bar: with no 10x10 run the reading is unknown, never yes"
    assert "disagree" not in text, "report names no disagreement when the engines agree"
    split = time_engines.report(
        [
            ran_of("cpsat", "7x7", [("infeasible", 0.5)]),
            ran_of(
                "pysat-lazy", "7x7", [("found", 0.5, 0, 0), ("timeout", 60.0, 0, 0)]
            ),
        ]
    )
    assert "**The engines disagree on 7x7**" in split, (
        "report says so when one engine finds a grid another proves away"
    )
    agree = time_engines.report(
        [
            ran_of("cpsat", "7x7", [("infeasible", 0.5)]),
            ran_of("pysat-lazy", "7x7", [("timeout", 60.0, 0, 0)]),
        ]
    )
    assert "disagree" not in agree, "a timeout disagrees with nothing"

    # Chris's cases (spec #781): no condition at four sizes, and the example's
    # four circles at 7x7 for a grid and for classify.
    EXAMPLE = frozenset(
        map(hybrid.parse_cell, ("r6:straight", "r6:turn", "r7:straight", "r7:turn"))
    )
    assert list(time_engines.CASES.values()) == [
        time_engines.Case("6x6", "grid", hybrid.Conditions(6, 6)),
        time_engines.Case("7x7", "grid", hybrid.Conditions(7, 7)),
        time_engines.Case("8x8", "grid", hybrid.Conditions(8, 8)),
        time_engines.Case("10x10", "grid", hybrid.Conditions(10, 10)),
        time_engines.Case(
            "7x7 example, grid", "grid", hybrid.Conditions(7, 7, EXAMPLE)
        ),
        time_engines.Case(
            "7x7 example, classify", "classify", hybrid.Conditions(7, 7, EXAMPLE)
        ),
    ], "the cases are the spec's six"
    assert (time_engines.CAP_AFTER, time_engines.BAR, time_engines.BAR_CASES) == (
        20,
        2,
        ("8x8", "10x10"),
    ), "the cap is 20 seeds and the bar 2 times at 8x8 and 10x10"

    with tempfile.TemporaryDirectory() as tmp:
        lazy, clingo = Path(tmp) / "lazy.jsonl", Path(tmp) / "clingo.jsonl"
        run_lazy = ("run", "--engine", "pysat-lazy", "--progress", str(lazy))
        code, _, _ = cli(*run_lazy, "--case", "6x6", "--seeds", "0:2")
        assert code == 0 and solve_lines(lazy) == 2, (
            "run: two seeds of 6x6 exit 0, a line per solve"
        )
        code, text, _ = cli("report", str(lazy))
        assert code == 0 and "| 6x6 | pysat-lazy | 2 | 2 | 0 | 0 | 2 |" in text, (
            "report: reads the progress file"
        )
        code, _, _ = cli(*run_lazy, "--case", "6x6", "--seeds", "0:3")
        assert solve_lines(lazy) == 3, "run again: only the new seed is solved"
        _, text, _ = cli("report", str(lazy))
        assert (
            "| 6x6 | pysat-lazy | 3 | 3 | 0 | 0 | 3 |" in text
            and text.count("| 6x6 |") == 1
        ), "report: the rerun is one row of three seeds"
        code, _, _ = cli(*run_lazy, "--case", "6x6", "--seeds", "0:3", "--timeout", "5")
        assert code == 2 and solve_lines(lazy) == 3, (
            "run: a file that holds the case at another limit is refused"
        )

        run_clingo = ("run", "--engine", "clingo", "--progress", str(clingo))
        capped = (*run_clingo, "--case", "8x8", "--seeds", "0:25", "--timeout", "0")
        code, _, _ = cli(*capped)
        assert code == 0 and solve_lines(clingo) == 20, (
            "run: a capped case exits 0 after 20 solves"
        )
        cli(*capped)
        assert solve_lines(clingo) == 20, "run again: a capped case solves nothing more"
        _, text, _ = cli("report", str(lazy), str(clingo))
        assert (
            "| 6x6 | pysat-lazy | 3 |" in text
            and "| 8x8 | clingo | 20 of 25 (capped: first 20 seeds all timed out) "
            "| 0 | 0 | 20 (capped) | 0 |"
            in text
        ), "report: two files are one table, the capped case labelled"

        died = Path(tmp) / "died.jsonl"
        real = ENGINES["pysat-lazy"]

        class Dies(type(real)):
            def grid_listing(self, conditions, rng, *, time_limit):
                if conditions.rows == 7:
                    raise KeyboardInterrupt
                return super().grid_listing(conditions, rng, time_limit=time_limit)

        try:
            ENGINES["pysat-lazy"] = Dies()
            with contextlib.suppress(KeyboardInterrupt):
                cli(
                    "run",
                    "--engine",
                    "pysat-lazy",
                    "--progress",
                    str(died),
                    "--case",
                    "6x6",
                    "--case",
                    "7x7",
                    "--case",
                    "8x8",
                    "--seeds",
                    "0:2",
                )
        finally:
            ENGINES["pysat-lazy"] = real
        _, text, _ = cli("report", str(died))
        assert (
            "| 6x6 | pysat-lazy | 2 | 2 |" in text
            and "| 7x7 | pysat-lazy | 0 of 2 (incomplete) | 0 | 0 | 0 | 0 |" in text
            and "| 8x8 | pysat-lazy | 0 of 2 (incomplete) |" in text
        ), "report: a killed run's cases are incomplete, the reached one kept"

        for bad, named in (
            (("--case", "6x6", "--seeds", "5:5"), "--seeds"),
            (("--case", "6x6", "--seeds", "x:3"), "--seeds"),
            (("--case", "9x9"), "9x9"),
        ):
            code, _, err = cli(*run_lazy, *bad)
            assert code == 2 and named in err, (
                f"run: {' '.join(bad)} is refused, exit 2, naming {named!r}"
            )
        for retired in ("cpsat", "pysat-propagator"):
            code, _, err = cli("run", "--engine", retired, "--progress", str(lazy))
            assert code == 2 and "pysat-lazy" in err and "clingo" in err, (
                f"run: the retired {retired} is refused, exit 2, naming the two left"
            )
        code, text, _ = cli("report", *map(str, sorted(RECORD.glob("*.jsonl"))))
        assert (
            code == 0
            and "| 8x8 | cpsat |" in text
            and "| 8x8 | pysat-propagator |" in text
        ), "report: the 2026-10-11 records of the retired engines still read"
        code, _, err = cli("run", "--engine", "no-such-engine", "--progress", str(lazy))
        assert code == 2 and "no-such-engine" in err, (
            "run: an unknown engine is refused, exit 2, naming it"
        )
        assert solve_lines(lazy) == 3, "the refusals solved nothing"

    with tempfile.TemporaryDirectory() as tmp:
        base = [asked("cpsat", 4, case) for case in ("8x8", "10x10")] + [
            solved("cpsat", seed, "found", 1.0, case)
            for case in ("8x8", "10x10")
            for seed in range(4)
        ]
        twice = []
        for case in ("8x8", "10x10"):
            twice += [
                asked("pysat-lazy", 2, case),
                solved("pysat-lazy", 0, "found", 0.1, case),
                solved("pysat-lazy", 1, "found", 0.1, case),
                asked("pysat-lazy", 2, case),
                solved("pysat-lazy", 2, "timeout", 60.0, case),
                solved("pysat-lazy", 3, "timeout", 60.0, case),
            ]
        _, text, _ = cli(
            "report",
            progress_file(Path(tmp) / "cpsat.jsonl", *base),
            progress_file(Path(tmp) / "lazy.jsonl", *twice),
        )
        assert "| 8x8 | pysat-lazy | 4 | 2 | 0 | 2 (capped) | 2 |" in text, (
            "report: a second run over other seeds counts every seed on file "
            "(4 seeds, 2 found, 2 timed out)"
        )
        assert (
            "| 8x8 | pysat-lazy | 1000.0 | 100.0 | 10.00 (capped) |" in text
            and "- `pysat-lazy` is at least 2 times faster than `cpsat` at 8x8 and "
            "10x10: yes (capped)"
            in text
        ), "report: its timeouts label the ratio and the verdict capped"

        shrunk = progress_file(
            Path(tmp) / "shrunk.jsonl",
            asked("cpsat", 25),
            *(solved("cpsat", seed, "timeout", 60.0) for seed in range(20)),
            {"capped": {"engine": "cpsat", "case": "8x8"}},
            asked("cpsat", 20),
        )
        _, text, _ = cli("report", shrunk)
        assert (
            "| 8x8 | cpsat | 20 | 0 | 0 | 20 (capped) |" in text
            and "20 of 20" not in text
        ), (
            "report: a cap does not outlive a run that asks for no more seeds "
            "than were solved"
        )

        odd = progress_file(
            Path(tmp) / "odd.jsonl",
            asked("cpsat", 1),
            {"stopped": {"engine": "cpsat", "case": "8x8"}},
        )
        code, text, _ = cli("report", odd)
        assert code == 2 and "| 8x8 |" not in text, (
            "report: a line of an unknown kind is refused, never read as a cap"
        )

    # `--against` reads the bar against another engine (#223).
    against = time_engines.report(TALLY, "pysat-lazy")
    for name, row in {
        "the header names the engine read against": "| Case | Engine "
        "| `pysat-lazy` median ms | Engine median ms "
        "| Times faster than `pysat-lazy` |",
        "62.5 over 250 is a quarter": "| 8x8 | cpsat | 62.5 | 250.0 | 0.25 (capped) |",
        "250 over 312.5 is 0.8": "| 10x10 | pysat-propagator | 250.0 | 312.5 | 0.80 |",
        "the verdict names it": "- `cpsat` is at least 2 times faster than "
        "`pysat-lazy` at 8x8 and 10x10: no (capped)",
    }.items():
        assert row in against, f"against pysat-lazy: {name}"
    assert (
        "| 8x8 | pysat-lazy | 62.5 |" not in against
        and "- `pysat-lazy` is at least" not in against
    ), "against pysat-lazy: it has no row or verdict of its own"

    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for engine, seconds in (("clingo", 0.25), ("pysat-lazy", 0.5)):
            ran = time_engines.run(engine, OPEN, range(2), timeout=60.0)
            lines = [
                {
                    "asked": {
                        "engine": engine,
                        "case": ran.case,
                        "call": ran.call,
                        "asked": ran.asked,
                        "timeout": ran.timeout,
                    }
                },
                *({"solve": s._replace(seconds=seconds)._asdict()} for s in ran.solves),
            ]
            path = Path(tmp) / f"{engine}.jsonl"
            path.write_text("".join(json.dumps(line) + "\n" for line in lines))
            paths.append(str(path))
        code, text, _ = cli("report", "--against", "pysat-lazy", *paths)
        assert code == 0 and "| 4x4 | clingo | 500.0 | 250.0 | 2.00 |" in text, (
            "report --against: 500 over 250 on the 4x4 reads 2 times"
        )
        code, text, _ = cli("report", *paths)
        assert code == 0 and "| Times faster than `pysat-lazy` |" in text, (
            "report: without --against the bar is read against the first base "
            "engine the files hold, here pysat-lazy"
        )
        code, text, _ = cli("report", str(RECORD / "pysat-propagator.jsonl"))
        assert code == 2, (
            "report: files holding no base engine and no --against are refused"
        )
        record_files = [*map(str, sorted(RECORD.glob("*.jsonl")))]
        code, text, _ = cli("report", *record_files)
        assert code == 0 and "| Times faster than `cpsat` |" in text, (
            "report: the 2026-10-11 records are read against cpsat"
        )
        for retired in ("cpsat", "pysat-propagator"):
            code, text, _ = cli("report", "--against", retired, *record_files)
            assert code == 0 and f"`{retired}` median ms" in text, (
                f"report --against: the retired {retired} is read from the records"
            )
        code, _, err = cli("report", "--against", "no-such-engine", *paths)
        assert code == 2 and "no-such-engine" in err, (
            "report --against: an unknown engine is refused, exit 2, naming it"
        )
