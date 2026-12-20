"""The hybrid finder's `fewest-markings` (spec #29, #30), black-box on the
4x4 board, on each engine that takes markings.

`fewest-markings` classifies every set of Battenberg markings of one size
under the negative constraint before any set of the next size, and stops at
the first size with a set that leaves exactly one grid. Under the negative
constraint a grid meets a set of markings exactly when the set is its
checkerboard windows, so the brute force's 18 grids give every answer here
with no solver: the minimum, the unique sets of that size and each size's
counts. Then the examples it writes, a rerun of a stopped run, a time limit
reached, the size cap, mirror sets, the workers and the refusals.

One CaDiCaL thread a process, two processes in the two-worker run, which
is the only witness `--workers` has.

A slow test, outside the gate: `just test-slow` runs it (its `slow`
mark). Its time on one core is in
`docs/research/2026-10-22-ubahn-suite-times.md`.

    uv run pytest finders/ubahn/test_ubahn_fewest_markings.py
"""

import json
import math
import sys
import tempfile
from collections import Counter
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import brute
import hunt_files
import hybrid
import hybrid_engines
import network
from cli_checks import read_jsonl, run_cli
from verified_io import read_verified

FINDER = HERE / "hybrid_finder.py"
BOARD = ["--rows", "4", "--cols", "4", "--timeout", "20"]
# A 4x4 board's windows (decision log, § Hybrid: Battenberg markings, the 4x4
# answers).
WINDOWS = 33
WORDS = ("unique", "not_unique", "infeasible", "timeout")


def sets_tried(out):
    return read_jsonl(out / "sets.jsonl")[1:]


def mirror(windows):
    return frozenset(
        hybrid.cell_name((c, r)) for r, c in map(hybrid.parse_cell, windows)
    )


def by_brute(keep=lambda board: True, blank_strip=False):
    held = {}
    for net in brute.hybrid_grids(4, 4, blank_strip):
        board = hybrid.values(net, 4, 4, blank_strip)
        if keep(board):
            windows = hybrid.checkerboard_windows(board)
            held.setdefault(frozenset(map(hybrid.cell_name, windows)), []).append(net)
    return held


def counts(held, size, windows=WINDOWS):
    grids = [len(nets) for marked, nets in held.items() if len(marked) == size]
    unique = sum(1 for n in grids if n == 1)
    return {
        "unique": unique,
        "not_unique": len(grids) - unique,
        "infeasible": math.comb(windows, size) - len(grids),
        "timeout": 0,
    }


def size_line(size, said):
    return f"size {size}: " + ", ".join(f"{said[word]} {word}" for word in WORDS)


def report(result, out):
    return result.stdout.replace(str(out), "DIR")


def directory(windows):
    return "+".join(name.replace(":", "-") for name in windows)


def subdirectories(out):
    return sorted(p.name for p in out.iterdir() if p.is_dir())


pytestmark = pytest.mark.slow


def test_the_brute_force_has_an_answer_to_test_against_a_minimum():
    READER = hybrid_engines.HybridFinder(hybrid.Conditions(4, 4))

    HELD = by_brute()
    MINIMUM = min(len(windows) for windows, nets in HELD.items() if len(nets) == 1)
    SMALLEST = {
        windows: nets[0]
        for windows, nets in HELD.items()
        if len(windows) == MINIMUM and len(nets) == 1
    }
    assert MINIMUM > 1 and SMALLEST, (
        f"the brute force has an answer to test against: a minimum of {MINIMUM} "
        f"with {len(SMALLEST)} unique sets, above size 1"
    )

    finished = {}
    with tempfile.TemporaryDirectory() as d:
        for engine in hybrid_engines.MARKING_ENGINES:
            out = Path(d) / engine
            r = run_cli(
                FINDER, "fewest-markings", *BOARD, "--engine", engine, "--out", out
            )
            finished[engine] = r
            lines = r.stdout.splitlines()
            assert r.returncode == 0, (
                f"{engine}: fewest-markings exits 0 (stderr: {r.stderr[-500:]})"
            )
            want = [size_line(k, counts(HELD, k)) for k in range(MINIMUM + 1)]
            assert lines[: MINIMUM + 1] == want and not any(
                line.startswith("size ") for line in lines[MINIMUM + 1 :]
            ), (
                f"{engine}: each size's counts are the brute force's, and no size "
                f"past the minimum is tried ({lines[: MINIMUM + 2]})"
            )
            assert lines[MINIMUM + 1 : MINIMUM + 2] == [
                f"minimum {MINIMUM}: proven on {engine}, {len(SMALLEST)} unique "
                f"sets of {MINIMUM} markings"
            ], (
                f"{engine}: the minimum is the brute force's {MINIMUM}, called "
                f"proven, the engine named ({lines[MINIMUM + 1 : MINIMUM + 2]})"
            )
            tried = sets_tried(out)
            found = {
                frozenset(line["windows"]): line
                for line in tried
                if line["status"] == "unique"
            }
            assert set(found) == set(SMALLEST), (
                f"{engine}: the unique sets are exactly the brute force's "
                f"({sorted(map(sorted, found))})"
            )
            assert Counter(line["size"] for line in tried) == {
                k: math.comb(WINDOWS, k) for k in range(MINIMUM + 1)
            } and len({frozenset(line["windows"]) for line in tried}) == len(tried), (
                f"{engine}: every set of every size up to the minimum has one line"
            )

            line_of = {frozenset(line["windows"]): line for line in tried}
            pairs = [
                (line, line_of[mirror(line["windows"])])
                for line in tried
                if mirror(line["windows"]) != frozenset(line["windows"])
            ]
            assert len(pairs) > 2000 and all(
                {a["how"], b["how"]} == {"solved", "mirror"}
                and a["status"] == b["status"]
                and frozenset(a["mirror"]) == frozenset(b["windows"])
                for a, b in pairs
            ), (
                f"{engine}: of each mirror pair one set was solved and the other "
                f"copied, with the same answer, each naming the other "
                f"({len(pairs) // 2} pairs)"
            )
            own = [
                line
                for line in tried
                if mirror(line["windows"]) == frozenset(line["windows"])
            ]
            assert len(own) > 1 and all(
                line["how"] == "solved" and line["mirror"] is None for line in own
            ), (
                f"{engine}: a set that is its own mirror is solved and names no "
                f"mirror ({len(own)} sets)"
            )

            listed = [line for line in lines if line.startswith("unique: ")]
            want = {
                f"unique: {' '.join(line['windows'])}, mirror "
                f"{' '.join(line['mirror'])}: {out / directory(line['windows'])} (seed 0)"
                for line in found.values()
            }
            assert (
                len(listed) == len(SMALLEST)
                and set(listed) == want
                and subdirectories(out)
                == sorted(directory(line["windows"]) for line in found.values())
            ), (
                f"{engine}: the report lists each unique set with its mirror and "
                f"its hunt directory, and nothing else is in DIR ({listed})"
            )
            for name in subdirectories(out):
                example = out / name
                (record,) = read_jsonl(example / "examples.jsonl")
                marked = frozenset(record["battenberg"])
                r = run_cli(FINDER, "verify", example)
                verdicts = read_verified(example / "verified.jsonl")[1]
                assert r.returncode == 0 and [v["ok"] for v in verdicts] == [True], (
                    f"{engine}, {name}: the example passes `verify` "
                    f"(stderr: {r.stderr[-300:]})"
                )
                assert (
                    marked in SMALLEST
                    and frozenset(record["checkerboard_windows"]) == marked
                    and len(record["checkerboard_windows"]) == len(marked)
                    and record["battenberg_only"] is True
                ), (
                    f"{engine}, {name}: its record's checkerboard windows are "
                    f"exactly its markings, a unique set, under the negative "
                    f"constraint ({sorted(marked)})"
                )
                assert READER.candidate_from_record(record).network == SMALLEST.get(
                    marked
                ) and (found[marked]["record"]["h"], found[marked]["record"]["v"]) == (
                    record["h"],
                    record["v"],
                ), (
                    f"{engine}, {name}: its grid is the brute force's one grid for "
                    f"that set, and the grid its set's line holds, mirror or solved"
                )
                r = run_cli(FINDER, "render", example)
                r2 = run_cli(FINDER,
                    "links", example, "--battenberg", " ".join(sorted(marked)),
                    "--battenberg-only",
                )  # fmt: skip
                assert (
                    r.returncode == 0
                    and r2.returncode == 0
                    and (example / "renders" / "0.png").is_file()
                    and (example / "links" / "0.txt").is_file()
                ), (
                    f"{engine}, {name}: `render` and `links` read the directory "
                    f"({r.stderr[-200:]}{r2.stderr[-200:]})"
                )

        engine = hybrid_engines.MARKING_ENGINES[0]
        done = Path(d) / engine
        whole = (done / "sets.jsonl").read_text().splitlines(keepends=True)
        # A set and its mirror are one write, so the cut falls before a solved set.
        cut = next(
            i
            for i in range(len(whole) - 800, len(whole))
            if json.loads(whole[i])["how"] == "solved"
        )
        paired = next(
            i for i in range(cut, len(whole)) if json.loads(whole[i])["how"] == "mirror"
        )
        for label, text, kept in (
            ("inside the last size", "".join(whole[:cut]), cut),
            ("inside a line", "".join(whole[:cut]) + whole[cut][:25], cut),
            ("before a mirror's line", "".join(whole[:paired]), paired),
        ):
            again = Path(d) / f"again {label}"
            again.mkdir()
            (again / "sets.jsonl").write_text(text)
            r = run_cli(
                FINDER, "fewest-markings", *BOARD, "--engine", engine, "--out", again
            )
            after = (again / "sets.jsonl").read_text().splitlines(keepends=True)
            assert r.returncode == 0 and report(r, again) == report(
                finished[engine], done
            ), (
                f"a run stopped {label} and started again exits 0 and ends with "
                f"the same report (stderr: {r.stderr[-300:]})"
            )
            tried = [json.loads(line) for line in after[1:]]
            assert (
                after[:kept] == whole[:kept]
                and len(after) == len(whole)
                and len({frozenset(line["windows"]) for line in tried}) == len(tried)
            ), (
                f"stopped {label}: the whole lines on file are kept as they were "
                f"and no set is solved twice ({len(after) - kept} lines added)"
            )
            if label == "before a mirror's line":
                # The lost mirror is an untried set: solved on its own, one solve.
                lost = json.loads(whole[paired])
                (again_line,) = [
                    line for line in tried if line["windows"] == lost["windows"]
                ]
                assert (
                    again_line["how"] == "solved"
                    and again_line["status"] == lost["status"]
                ), (
                    "stopped before a mirror's line: that set is solved again on "
                    "its own, its answer the one the copy gave"
                )

        unfinished = Path(d) / "unfinished"
        unfinished.mkdir()
        (unfinished / "sets.jsonl").write_text(whole[0])
        r = run_cli(FINDER,
            "fewest-markings", "--rows", 4, "--cols", 4, "--timeout", 5,
            "--out", unfinished,
        )  # fmt: skip
        assert (
            r.returncode == 2
            and "another config" in r.stderr
            and not r.stdout
            and (unfinished / "sets.jsonl").read_text() == whole[0]
        ), (
            f"a run into an unfinished directory another time limit wrote is "
            f"refused and adds no line ({r.stderr.strip()[:60]!r})"
        )

        broken = Path(d) / "broken"
        broken.mkdir()
        for label, lines, named in (
            (
                "a line whose answer is no answer word",
                [
                    *whole[:5],
                    json.dumps({**json.loads(whole[5]), "status": "unknown"}) + "\n",
                    *whole[6:],
                ],
                f"{broken / 'sets.jsonl'}: line 6 is no set's line",
            ),
            (
                "a line with no answer",
                [*whole[:5], json.dumps({"windows": []}) + "\n", *whole[6:]],
                f"{broken / 'sets.jsonl'}: line 6 is no set's line",
            ),
            (
                "a line that is no JSON, not the last",
                [*whole[:5], "{\n", *whole[6:]],
                f"{broken / 'sets.jsonl'} line 6 does not read",
            ),
            (
                "a heading that is a list",
                ["[]\n", *whole[1:]],
                f"{broken / 'sets.jsonl'} has no config line first",
            ),
            (
                "a heading that is no JSON",
                ["x\n", *whole[1:]],
                f"{broken / 'sets.jsonl'} line 1 does not read",
            ),
        ):
            (broken / "sets.jsonl").write_text("".join(lines))
            r = run_cli(
                FINDER, "fewest-markings", *BOARD, "--engine", engine, "--out", broken
            )
            assert (
                r.returncode == 2
                and named in r.stderr
                and "Traceback" not in r.stderr
                and not r.stdout
            ), (
                f"{label}: refused, exit 2, naming the file and the line "
                f"({r.stderr.strip()[-70:]!r})"
            )
        # A log from before the run log (#134) opens with {"config": ...}, not
        # {"run_config": ...}: refused for that cause, not as "not a run log".
        old_log = Path(d) / "pre-134"
        old_log.mkdir()
        old_head = json.dumps({"config": json.loads(whole[0])["run_config"]}) + "\n"
        (old_log / "sets.jsonl").write_text(old_head + "".join(whole[1:]))
        r = run_cli(
            FINDER, "fewest-markings", *BOARD, "--engine", engine, "--out", old_log
        )
        assert (
            r.returncode == 2
            and "predates the run log" in r.stderr
            and "new --out" in r.stderr
            and "not a run log" not in r.stderr
            and not r.stdout
            and (old_log / "sets.jsonl").read_text() == old_head + "".join(whole[1:])
        ), (
            f"a log from before the run log: refused, exit 2, naming the cause "
            f"and a new --out ({r.stderr.strip()[-90:]!r})"
        )
        r = run_cli(
            FINDER, "fewest-markings", *BOARD, "--engine", engine, "--out", done
        )
        assert (
            r.returncode == 0
            and r.stdout == finished[engine].stdout
            and (done / "sets.jsonl").read_text() == "".join(whole)
        ), "a rerun into a finished directory: the same report, no line added"
        respelt = done / ".." / done.name
        r = run_cli(
            FINDER, "fewest-markings", *BOARD, "--engine", engine, "--out", respelt
        )
        assert r.returncode == 0 and report(r, respelt) == report(
            finished[engine], done
        ), (
            f"a rerun naming the finished directory another way: the same report "
            f"(stderr: {r.stderr[-200:]})"
        )

        held = hunt_files.acquire_lock(done, "sets.jsonl.lock")
        try:
            r = run_cli(
                FINDER, "fewest-markings", *BOARD, "--engine", engine, "--out", done
            )
        finally:
            hunt_files.release_lock(held)
        assert (
            r.returncode == 2 and "sets.jsonl is locked" in r.stderr and not r.stdout
        ), (
            f"a run into a directory another run holds is refused "
            f"({r.stderr.strip()[-60:]!r})"
        )
        for flags, why in (
            (["--rows", 4, "--cols", 4, "--timeout", 5], "another time limit"),
            ([*BOARD, "--circles", "r2c4"], "another condition"),
            ([*BOARD, "--engine", hybrid_engines.MARKING_ENGINES[1]], "another engine"),
        ):
            r = run_cli(FINDER, "fewest-markings", *flags, "--out", done)
            assert (
                r.returncode == 2
                and "another config" in r.stderr
                and not r.stdout
                and (done / "sets.jsonl").read_text() == "".join(whole)
            ), (
                f"a run into a directory {why} wrote is refused "
                f"({r.stderr.strip()[:70]!r})"
            )

        stopped = Path(d) / "stopped below"
        stopped.mkdir()
        first = next(
            i for i, line in enumerate(whole) if i and json.loads(line)["size"] == 1
        )
        pair = [json.loads(line) for line in whole[first : first + 2]]
        timed = {frozenset(line["windows"]) for line in pair}
        (stopped / "sets.jsonl").write_text(
            "".join(
                json.dumps({**json.loads(line), "status": "timeout"}) + "\n"
                if first <= i < first + 2
                else line
                for i, line in enumerate(whole)
            )
        )
        r = run_cli(
            FINDER, "fewest-markings", *BOARD, "--engine", engine, "--out", stopped
        )
        lines = r.stdout.splitlines()
        assert (
            r.returncode == 0
            and pair[0]["mirror"] == pair[1]["windows"]
            and len(timed) == 2
            and all(
                f"time limit reached: {' '.join(line['windows'])}" in lines
                for line in pair
            )
            and size_line(
                1, {**counts(HELD, 1), "infeasible": WINDOWS - 2, "timeout": 2}
            )
            in lines
        ), (
            f"a single marking that timed out, and its mirror: both are named in "
            f"the report ({[line for line in lines if 'time limit' in line][:3]})"
        )
        assert (
            not any(line.startswith("minimum") for line in lines)
            and f"smallest found {MINIMUM}: not proven on {engine}, 2 sets of "
            f"{MINIMUM} or fewer markings reached the time limit"
            in lines
            and len([line for line in lines if line.startswith("unique: ")])
            == len(SMALLEST)
        ), (
            f"and the minimum is not called proven "
            f"({[line for line in lines if 'proven' in line]})"
        )

        out = Path(d) / "no time"
        r = run_cli(FINDER,
            "fewest-markings", "--rows", 4, "--cols", 4, "--timeout", 0,
            "--max-size", 1, "--out", out,
        )  # fmt: skip
        lines = r.stdout.splitlines()
        tried = sets_tried(out)
        assert (
            r.returncode == 0
            and {line["status"] for line in tried} == {"timeout"}
            and len(tried) == 1 + WINDOWS
            and "time limit reached: no markings" in lines
            and all(
                f"time limit reached: {' '.join(line['windows'])}" in lines
                for line in tried
                if line["windows"]
            )
            and lines[-1]
            == f"no unique set found up to 1 on {hybrid_engines.DEFAULT_ENGINE}: not proven, "
            f"{1 + WINDOWS} sets reached the time limit"
            and not subdirectories(out)
        ), (
            f"a zero time limit: every set is a timeout, each named, and no "
            f"unique set is claimed up to the cap, not proven ({lines[-1:]})"
        )

        out = Path(d) / "capped"
        r = run_cli(
            FINDER, "fewest-markings", *BOARD, "--max-size", MINIMUM - 1, "--out", out
        )
        capped = r.stdout
        assert (
            r.returncode == 0
            and r.stdout.splitlines()
            == [
                *(size_line(k, counts(HELD, k)) for k in range(MINIMUM)),
                f"no unique set up to {MINIMUM - 1} on {hybrid_engines.DEFAULT_ENGINE}",
            ]
            and not subdirectories(out)
        ), (
            f"--max-size {MINIMUM - 1}, below the minimum: 'no unique set up to "
            f"{MINIMUM - 1}', exit 0 and no example ({r.stdout.splitlines()[-1:]})"
        )

        two = Path(d) / "two workers"
        r = run_cli(FINDER,
            "fewest-markings", *BOARD, "--max-size", MINIMUM - 1, "--workers", 2,
            "--out", two,
        )  # fmt: skip

        def answers(directory):
            return sorted(
                (sorted(line["windows"]), line["status"], line["how"])
                for line in sets_tried(directory)
            )

        assert (
            r.returncode == 0 and r.stdout == capped and answers(two) == answers(out)
        ), (
            f"--workers 2: the same report as one worker, and the same answer on "
            f"file for every set (stderr: {r.stderr[-300:]})"
        )

        def circled(board):
            return hybrid.parse_cell("r2c4") in hybrid.valid_circles(board)

        out = Path(d) / "a circle"
        r = run_cli(
            FINDER,
            "fewest-markings",
            *BOARD,
            "--circles",
            "r2c4",
            "--max-size",
            1,
            "--out",
            out,
        )
        tried = sets_tried(out)
        assert (
            r.returncode == 0
            and len(tried) == 1 + WINDOWS
            and all(
                line["how"] == "solved" and line["mirror"] is None for line in tried
            )
            and r.stdout.splitlines()[:2]
            == [size_line(k, counts(by_brute(circled), k)) for k in (0, 1)]
        ), (
            f"with r2c4 circled every set is solved and none names a mirror, and "
            f"the counts are the brute force's under the circle "
            f"({r.stdout.splitlines()[:2]})"
        )

        strip_windows = len(hybrid.windows(hybrid.board_cells(4, 4, True)))
        for flags, held, windows in (
            (
                ["--min-bananas", 2],
                by_brute(lambda board: len(hybrid.bananas(board)) >= 2),
                WINDOWS,
            ),
            (
                ["--number-circles", 3],
                by_brute(lambda board: len(hybrid.number_cell_circles(board)) >= 3),
                WINDOWS,
            ),
            (["--blank-strip"], by_brute(blank_strip=True), strip_windows),
        ):
            out = Path(d) / flags[0]
            r = run_cli(
                FINDER, "fewest-markings", *BOARD, *flags, "--max-size", 1, "--out", out
            )
            want = [size_line(k, counts(held, k, windows)) for k in (0, 1)]
            assert (
                r.returncode == 0
                and r.stdout.splitlines()[:2] == want
                and want != [size_line(k, counts(HELD, k)) for k in (0, 1)]
            ), (
                f"with {' '.join(map(str, flags))} the counts are the brute force's "
                f"under it, and not the plain board's ({r.stdout.splitlines()[:2]})"
            )

        exactly = network.Exactly.parse("4:branch:r2")
        held = {
            marked: kept
            for marked, nets in by_brute().items()
            if (kept := [net for net in nets if exactly.holds(net, 4, 4)])
        }
        out = Path(d) / "exactly"
        r = run_cli(
            FINDER, "fewest-markings", *BOARD, "--exactly", exactly.text(), "--out", out
        )
        lines = r.stdout.splitlines()
        assert (
            len(held[frozenset()]) == 1
            and r.returncode == 0
            and lines[:2]
            == [
                size_line(0, counts(held, 0)),
                f"minimum 0: proven on {hybrid_engines.DEFAULT_ENGINE}, 1 unique set of 0 markings",
            ]
            and lines[2:] == [f"unique: no markings: {out / 'no-markings'} (seed 0)"]
        ), (
            f"with {exactly.text()} the brute force has one grid with no "
            f"checkerboard window, and the command reports a minimum of 0 ({lines})"
        )
        (record,) = read_jsonl(out / "no-markings" / "examples.jsonl")
        assert (
            record["exactly"] == exactly.text()
            and record["battenberg_only"] is True
            and record["battenberg"] == record["checkerboard_windows"] == []
            and READER.candidate_from_record(record).network == held[frozenset()][0]
            and run_cli(FINDER, "verify", out / "no-markings").returncode == 0
        ), (
            "its example carries the condition and the negative constraint, has no "
            "checkerboard window, and is the brute force's grid"
        )

        unused = Path(d) / "unused"
        for flags, named in (
            (["--engine", "cpsat"], "--engine cpsat"),
            (["--battenberg", "c1:turn"], "--battenberg"),
            (["--max-size", -1], "--max-size"),
            (["--workers", 0], "--workers"),
        ):
            r = run_cli(FINDER, "fewest-markings", *BOARD, *flags, "--out", unused)
            assert (
                r.returncode == 2
                and f"hybrid_finder fewest-markings: {named}" in r.stderr
                and not r.stdout
                and not unused.exists()
            ), (
                f"fewest-markings {flags[0]} {flags[1]} is refused, exit 2, naming "
                f"the flag ({r.stderr.strip()!r})"
            )


def test_help_names_fewest_markings_and_its_flags():

    r = run_cli(FINDER, "--help")
    assert r.returncode == 0 and all(
        word in r.stdout for word in ("fewest-markings", "--max-size", "--workers")
    ), "--help names fewest-markings and its flags"
