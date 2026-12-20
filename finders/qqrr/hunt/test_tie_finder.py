"""The qqrr tie finder's `hunt` CLI run (#491), black-box.

`hunt verify DIR` over a hand-written examples.jsonl holding a grid the 34-36
hunt found (explorer preset "33 at r1c5, r1c4 < 8, QR 10 at r7c7 ... bl #1")
and three corruptions of it; then a fresh hunt with a solve cap too short to
find anything, for the config run.json records and the empty seed's reason.
One CP-SAT worker; about ten seconds in all. Also the `--warm-from` sources the
finder refuses (a malformed example) or tolerates (a blank line), and a resume
after the source changed (#643); the warm start's own checks are test_tie_warm.py.

    uv run pytest finders/qqrr/hunt/test_tie_finder.py
"""

import json
import resource
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "finders" / "hunt"))
from cli_checks import run_cli
from verified_io import read_verified

HERE = Path(__file__).resolve().parent
FINDER = HERE / "tie_finder.py"
# Found by chan_big.py in the 34-36 hunt (docs/research/2026-09-22-qqrr-tie-r5c1.md).
GOOD = "436781529/978265134/125394876/217839465/354176982/689452713/763948251/591627348/842513697"
# The tie hunt's first br grid (same doc): cage 33 at r5c1, a tie, QR 10 at r6c6, but r4c1 = 8.
BR1 = "591247638/672183954/438695127/865934271/927516483/143872569/284369715/716458392/359721846"
# hunt_common's r1c5 seed grid: everything but the tie holds at QR r6c6, corner br.
SEED_R1C5 = "356791428/974286531/128534967/215948673/483617295/697352814/562873149/749165382/831429756"
# GOOD with r1c1 and r1c2 swapped: row 1 still holds 1..9, column 1 and box 1 do not.
NOT_SUDOKU = "346781529" + GOOD[9:]


def record(grid, **over):
    rec = {"grid": grid, "hunt": "r1c5", "ten": "r7c7", "corner": "bl", "q34": True}
    rec.update(over)
    return rec


def test_hunt_verify_exits_0():

    with tempfile.TemporaryDirectory() as d:
        out = Path(d)
        cases = [
            ("the found grid", record(GOOD), True, ""),
            (
                "the found grid filed under another corner",
                record(GOOD, corner="tl"),
                False,
                ("corner QQRR", "not 5"),
            ),
            (
                "the found grid filed under another QR-10 window",
                record(GOOD, ten="r6c6"),
                False,
                "QR 13 at r6c6, not 10",
            ),
            ("a grid that is not a sudoku", record(NOT_SUDOKU), False, "sudoku"),
            (
                "the found grid filed under the other cage",
                record(GOOD, hunt="r5c1"),
                False,
                ("cage QQRR", "not 33"),
            ),
            (
                "a grid with no tie",
                record(SEED_R1C5, ten="r6c6", corner="br"),
                False,
                "tie",
            ),
            (
                "a grid over the bound",
                record(BR1, hunt="r5c1", ten="r6c6", corner="br", q34=False),
                False,
                ("bounded cell", "> 7"),
            ),
            (
                "a grid with no 34-36 cell",
                record(BR1, hunt="r5c1", ten="r6c6", corner="br"),
                False,
                "34-36",
            ),
        ]
        (out / "examples.jsonl").write_text(
            "".join(json.dumps(rec) + "\n" for _, rec, _, _ in cases)
        )
        (out / "progress.jsonl").write_text(
            "".join(
                json.dumps({"event": "seed_done", "seed": k, "outcome": "example"})
                + "\n"
                for k in range(len(cases))
            )
        )
        # The tie finder is stateful: a real hunt saves state.json after each
        # seed, and a hunt directory without it reads as no seed done yet.
        (out / "state.json").write_text(
            json.dumps({"seed": len(cases) - 1, "state": {"found": []}})
        )
        r = run_cli(FINDER, "verify", str(out))
        assert r.returncode == 0, "hunt verify exits 0"
        stamp, verdicts = read_verified(out / "verified.jsonl")
        assert "verified_examples" in stamp, "verified.jsonl starts with the stamp"
        for (name, _, want, reason), v in zip(cases, verdicts, strict=True):
            assert v["ok"] is want, f"verify: {name} -> {want}"
            # A refusal names the rule part and its number: both, so a reworded part or a
            # moved number each fails here.
            for part in (
                (reason,) if isinstance(reason, str) and reason else reason or ()
            ):
                assert part in v.get("reason", ""), f"verify: {name} says why ({part})"


def test_a_hunt_capped_at_5_s_exits_0():

    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        args = ["--out", str(out), "--seeds=0:1", "--workers", "1"]
        config = ["--hunt", "r1c5", "--ten", "r7c7", "--corner", "bl", "--q34"]
        before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
        r = run_cli(FINDER, *args, *config, "--timeout", "5")
        cpu = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - before
        assert r.returncode == 0, "a hunt capped at 5 s exits 0"
        # --workers 1 reaches the solver: cpsat.solver's portfolio default of 8
        # workers spent 29 s of CPU over a 5 s cap, one worker 7 (measured
        # 2026-09-27). A shorter cap ends inside single-threaded presolve and
        # cannot tell the two apart.
        assert cpu < 15, f"--workers 1 solves on one worker ({cpu:.1f} s CPU < 15)"
        run_json = json.loads((out / "run.json").read_text())
        assert run_json.get("config") == {
            "hunt": "r1c5",
            "ten": "r7c7",
            "corner": "bl",
            "timeout": 5.0,
            "q34": True,
        }, "run.json records the finder's config"
        events = [
            json.loads(line)
            for line in (out / "progress.jsonl").read_text().splitlines()
        ]
        assert [(e["outcome"], e.get("empty_reason")) for e in events] == [
            ("empty", "timeout")
        ], "the capped seed is empty with reason timeout"

        r = run_cli(FINDER, *args, *config, "--timeout", "9")
        assert r.returncode == 2, "resuming under another timeout refuses"


def test_a_hunt_missing_hunt_corner_timeout_refuses_exit_2():

    with tempfile.TemporaryDirectory() as d:
        r = run_cli(
            FINDER, "--out", str(Path(d) / "hunt"), "--seeds=0:1", "--ten", "r7c7"
        )
        assert r.returncode == 2, (
            "a hunt missing --hunt/--corner/--timeout refuses (exit 2)"
        )
        for flag in ("--hunt", "--corner", "--timeout"):
            assert flag in r.stderr, f"the refusal names the missing {flag}"


def test_a_hunt_with_a_window_off_the_board_refuses_exit_2():

    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        flags = ["--hunt", "r1c5", "--corner", "bl", "--timeout", "1", "--ten", "r9c9"]
        r = run_cli(FINDER, "--out", str(out), "--seeds=0:1", *flags)
        assert r.returncode == 2, "a hunt with a window off the board refuses (exit 2)"
        assert not (out / "run.json").exists(), "the refused hunt wrote no run.json"


def test_the_first_run_over_the_source_with_the_lower_grid_exits():

    with tempfile.TemporaryDirectory() as d:
        flags = ["--hunt", "r1c5", "--ten", "r7c7", "--corner", "bl", "--timeout", "1"]
        flags += ["--seeds=0:1", "--q34"]
        good = json.dumps(record(GOOD)) + "\n"
        for name, text in [
            ("a record of another finder", good + '{"x": 1}\n'),
            ("a grid with a short row", good + json.dumps(record(GOOD[:-1])) + "\n"),
            (
                "a grid with no slashes",
                good + json.dumps(record(GOOD.replace("/", ""))) + "\n",
            ),
        ]:
            src = Path(d) / name.replace(" ", "-")
            src.mkdir()
            (src / "examples.jsonl").write_text(text)
            r = run_cli(
                FINDER,
                "--out",
                str(Path(d) / ("o-" + src.name)),
                *flags,
                "--warm-from",
                str(src),
            )
            assert r.returncode == 2, f"--warm-from over {name} refuses (exit 2)"
            assert "examples.jsonl record 2" in r.stderr, (
                f"... naming the file and record ({name})"
            )
        src = Path(d) / "edited"
        src.mkdir()
        low = record(SEED_R1C5, ten="r1c1", corner="tl")
        (src / "examples.jsonl").write_text(good + json.dumps(low) + "\n")
        out = str(Path(d) / "o-edited")
        r = run_cli(FINDER, "--out", out, *flags, "--warm-from", str(src))
        assert r.returncode == 0, (
            "the first run, over the source with the lower grid, exits 0"
        )
        (src / "examples.jsonl").write_text(good)
        r = run_cli(FINDER, "--out", out, *flags, "--warm-from", str(src))
        assert r.returncode == 2, (
            "resuming after the warm source lost a lower grid refuses"
        )
        src = Path(d) / "torn"
        src.mkdir()
        (src / "examples.jsonl").write_text(good + '{"grid": "4367')
        r = run_cli(
            FINDER, "--out", str(Path(d) / "o-torn"), *flags, "--warm-from", str(src)
        )
        assert r.returncode == 0, "--warm-from drops a last line cut short by a kill"
        src = Path(d) / "torn-mid"
        src.mkdir()
        (src / "examples.jsonl").write_text(good + '{"grid": "4367\n' + good)
        r = run_cli(
            FINDER, "--out", str(Path(d) / "o-mid"), *flags, "--warm-from", str(src)
        )
        assert r.returncode == 2, (
            "--warm-from refuses an unreadable line that is not last"
        )
        assert "examples.jsonl line 2" in r.stderr, "... naming the file and line"
        src = Path(d) / "blank"
        src.mkdir()
        (src / "examples.jsonl").write_text(good + "\n")
        r = run_cli(
            FINDER, "--out", str(Path(d) / "o-blank"), *flags, "--warm-from", str(src)
        )
        assert r.returncode == 0, "--warm-from tolerates a trailing blank line"
