"""Spec #781 end to end, through the commands Chris runs: the enumeration,
a hunt on the default engine with each kind of condition and one on
clingo, `verify`,
`render`, `classify` on every engine, the timing script's run and report,
and the plain finder beside them.

One chain on small boards, each step reading the files the step before
wrote. The other hybrid tests each take one command against the brute
force; this one is that the commands fit together.

Blind to: the app (this puzzle has no SudokuMaker link), and how a rendered
picture reads to a person. The pictures are checked here for existing and
decoding only; `test_ubahn_hybrid_render.py` reads pixels at chosen points,
and nothing but an open of the PNG says the board reads as the puzzle.

One solver thread throughout; about fifteen seconds.

    uv run pytest finders/ubahn/test_ubahn_hybrid_e2e.py
"""

import json
import sys
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import hybrid_engines
from cli_checks import read_jsonl, run_cli
from verified_io import read_verified

BOARD = ["--rows", "4", "--cols", "4", "--timeout", "10"]
# The decision log's 4x4 answers (§ Hybrid), brute force's: the condition and
# the word `classify` must give for it.
ANSWERS = (
    ((), "not_unique"),
    (("--circles", "c1:turn r2c4"), "unique"),
    (("--circles", "r2c2 r2c4"), "infeasible"),
    (("--blank-strip",), "not_unique"),
    (("--min-bananas", "3"), "infeasible"),
    (("--number-circles", "3"), "infeasible"),
)


def verified(script, out, examples):
    """Whether `verify` read every example of the hunt in `out` and passed
    each one. Its exit status is 0 whatever the verdicts, so the verdicts
    are read from the file it writes."""
    r = run_cli(HERE / script, "verify", str(out))
    if r.returncode != 0:
        return False
    stamp, verdicts = read_verified(out / "verified.jsonl")
    return (
        stamp == {"verified_examples": len(examples)}
        and len(verdicts) == len(examples)
        and all(v["ok"] is True for v in verdicts)
    )


def test_the_enumeration_18_valid_4x4_grids_one_with_c1_turn_and():

    r = run_cli(HERE / "brute.py", "4", "4", "--circles", "c1:turn r2c4")
    assert (
        r.returncode == 0
        and "valid hybrid grids, no condition: 18" in r.stdout
        and "circles c1:turn r2c4: unique (1)" in r.stdout
    ), (
        f"the enumeration: 18 valid 4x4 grids, one with c1:turn and r2c4 circled "
        f"({r.stdout.splitlines()[1:]})"
    )


def test_hunt_r2c2_circled_no_engine_examples_on_clingo():

    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        r = run_cli(HERE / "hybrid_finder.py", *BOARD, "--circles", "r2c2",
            "--out", str(out), "--seeds=0:20", "--workers", "1",
        )  # fmt: skip
        examples = read_jsonl(out / "examples.jsonl") if r.returncode == 0 else []
        assert bool(examples) and all(ex["engine"] == "clingo" for ex in examples), (
            f"hunt, r2c2 circled, no --engine: examples on clingo ({r.stderr[-300:]})"
        )
        assert all(ex["circles"] == ["r2c2"] for ex in examples), (
            "hunt: every record carries the circle it was asked for"
        )

        assert verified("hybrid_finder.py", out, examples), (
            "verify, the solver-free reader, passes every example of the hunt"
        )

        both = Path(d) / "both"
        r = run_cli(HERE / "hybrid_finder.py", *BOARD, "--circles", "c1:turn c4:turn",
            "--exactly", "2:cross:r2",
            "--out", str(both), "--seeds=0:20", "--workers", "1",
        )  # fmt: skip
        found = read_jsonl(both / "examples.jsonl") if r.returncode == 0 else []
        assert (
            len(found) == 2
            and all(
                ex["circles"] == ["c1:turn", "c4:turn"]
                and ex["exactly"] == "2:cross:r2"
                for ex in found
            )
            and verified("hybrid_finder.py", both, found)
        ), (
            f"hunt, c1:turn and c4:turn circled with 2 crosses in r2: both grids, "
            f"each once, verified ({len(found)})"
        )

        asp = Path(d) / "clingo"
        r = run_cli(HERE / "hybrid_finder.py", *BOARD, "--circles", "c1:turn c4:turn",
            "--exactly", "2:cross:r2", "--engine", "clingo",
            "--out", str(asp), "--seeds=0:20", "--workers", "1",
        )  # fmt: skip
        found_asp = read_jsonl(asp / "examples.jsonl") if r.returncode == 0 else []
        assert (
            sorted((ex["h"], ex["v"]) for ex in found_asp)
            == sorted((ex["h"], ex["v"]) for ex in found)
            and all(ex["engine"] == "clingo" for ex in found_asp)
            and verified("hybrid_finder.py", asp, found_asp)
        ), (
            f"hunt on clingo, the same conditions: the same two grids, verified "
            f"({r.stderr[-300:]})"
        )

        r = run_cli(HERE / "hybrid_finder.py", "render", str(out))
        pictures = sorted(p.name for p in (out / "renders").glob("*.png"))
        assert r.returncode == 0 and len(pictures) == len(examples), (
            f"render writes one picture per example ({len(pictures)})"
        )
        sizes = set()
        for name in pictures:
            with Image.open(out / "renders" / name) as image:
                image.load()
                sizes.add(image.size)
        assert len(sizes) == 1, f"render: every picture decodes, all one size ({sizes})"

        for engine in hybrid_engines.ENGINES:
            for flags, word in ANSWERS:
                r = run_cli(
                    HERE / "hybrid_finder.py",
                    "classify",
                    *BOARD,
                    "--engine",
                    engine,
                    *flags,
                )
                assert r.returncode == 0 and r.stdout.startswith(f"{word}:"), (
                    f"classify on {engine}, {' '.join(flags) or 'no condition'}: {word}"
                )
            r = run_cli(HERE / "hybrid_finder.py", "classify", "--rows", "4", "--cols", "4",
                "--engine", engine, "--timeout", "0",
            )  # fmt: skip
            assert r.returncode == 0 and r.stdout.startswith("timeout:"), (
                f"classify on {engine} with no time: timeout, never an answer"
            )
            r = run_cli(HERE / "hybrid_finder.py", "classify", *BOARD,
                "--engine", engine, "--workers", "0",
            )  # fmt: skip
            assert r.returncode == 2 and "--workers is 1 or more" in r.stderr, (
                f"classify on {engine} with --workers 0 is refused, exit 2, naming it"
            )

        progress = []
        for engine in hybrid_engines.ENGINES:
            progress.append(str(Path(d) / f"{engine}.jsonl"))
            r = run_cli(HERE / "time_engines.py", "run", "--engine", engine, "--progress", progress[-1],
                "--case", "6x6", "--seeds", "0:2",
            )  # fmt: skip
            assert (
                r.returncode == 0
                and sum("solve" in line for line in read_jsonl(Path(progress[-1]))) == 2
            ), (
                f"timing run on {engine}: two solves of 6x6 on record ({r.stderr[-200:]})"
            )
        r = run_cli(HERE / "time_engines.py", "report", *progress)
        assert r.returncode == 0 and all(
            f"| 6x6 | {engine} | 2 | 2 | 0 | 0 " in r.stdout
            for engine in hybrid_engines.ENGINES
        ), "timing report: a 6x6 row per engine, found and timed out apart"

        plain = Path(d) / "plain"
        r = run_cli(HERE / "ubahn_finder.py", "--rows", "4", "--cols", "4", "--timeout", "10",
            "--out", str(plain), "--seeds=0:3", "--workers", "1",
        )  # fmt: skip
        config = json.loads((plain / "run.json").read_text())["config"]
        assert r.returncode == 0 and "engine" not in config, (
            f"the plain finder still hunts, with no engine in its config ({config})"
        )
        assert verified(
            "ubahn_finder.py", plain, read_jsonl(plain / "examples.jsonl")
        ), "the plain finder's verify passes every example of its own hunt"
