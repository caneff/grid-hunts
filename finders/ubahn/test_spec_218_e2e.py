"""Spec #218 at the `just check` seam, on the 4x4 board, through the commands
Chris runs: a hunt on `--engine clingo` with Battenberg markings and the
negative constraint, and one with `--min-bananas` and `--number-circles`, each
passing `verify`, the first finding the one grid `pysat-lazy` finds
(stories 1-3); the
same seeds giving the same grids on a second clingo hunt (story 4);
`fewest-markings` on clingo answering as on `pysat-lazy` (story 2); cpsat
refusing a marking by name, exit 2 (story 7); and `time_engines.py report
--against pysat-lazy` reading the committed timing (story 6). `classify`'s
four words and its time limit on every engine (story 5), and every condition
on every engine, are `test_ubahn_hybrid_e2e.py`'s and
`test_ubahn_engine_conformance.py`'s.

WHAT A GREEN RUN DOES NOT COVER (AGENTS.md's Blind to): the slow tests
(`just test-slow`: the five slowest U-Bahn suites among them), a hunt's own
output beyond 4x4 (the timing of record is by hand,
`docs/research/2026-12-10-ubahn-clingo-timing.md`), and how a found grid
reads once it is built into a puzzle link (no link is opened here).

    uv run finders/ubahn/test_spec_218_e2e.py
"""

import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import hunt_files
from cli_checks import check, finish, run_cli
from verified_io import read_verified

FINDER = HERE / "hybrid_finder.py"
TIMER = HERE / "time_engines.py"
BOARD = ["--rows", "4", "--cols", "4", "--timeout", "20"]
SEEDS = ["--seeds=0:6", "--workers", "1"]
TIMING = ROOT / "docs/research/2026-12-10-u-bahn-clingo-timing"
# Two hunts of the conformance suite's answers, each with whether it has
# exactly one grid: three markings with the negative constraint do; at least
# 2 bananas and 2 number circles have more than one, so two engines' seeds
# may find different ones.
HUNTS = (
    ("markings c1:turn c2:turn r3c1, negative constraint",
        ["--battenberg", "c1:turn c2:turn r3c1", "--battenberg-only"], True),
    ("at least 2 bananas and 2 number circles",
        ["--min-bananas", "2", "--number-circles", "2"], False),
)  # fmt: skip


def hunt(out, engine, flags):
    """The grids a hunt on `engine` wrote, by seed, or None when it failed."""
    r = run_cli(FINDER, *BOARD, *flags, "--engine", engine, "--out", out, *SEEDS)
    if r.returncode != 0:
        print(r.stderr[-300:])
        return None
    examples = hunt_files.read_examples(out)
    return {seed: (tuple(ex["h"]), tuple(ex["v"])) for seed, ex in examples}


def verified(out, count):
    """Whether `verify` re-read all `count` examples in `out` and passed each."""
    r = run_cli(FINDER, "verify", out)
    if r.returncode != 0:
        return False
    stamp, verdicts = read_verified(out / "verified.jsonl")
    return stamp == {"verified_examples": count} and all(v["ok"] for v in verdicts)


def sizes(r):
    """The `size K: ...` lines of a fewest-markings report."""
    return [line for line in r.stdout.splitlines() if line.startswith("size ")]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for i, (name, flags, unique) in enumerate(HUNTS):
            lazy = hunt(tmp / f"lazy-{i}", "pysat-lazy", flags)
            asp = hunt(tmp / f"clingo-{i}", "clingo", flags)
            again = hunt(tmp / f"again-{i}", "clingo", flags)
            check(f"{name}: pysat-lazy's hunt found a grid", bool(lazy))
            check(
                f"{name}: clingo's hunt finds a grid and verify passes each one",
                bool(asp) and verified(tmp / f"clingo-{i}", len(asp)),
            )
            if unique:
                check(
                    f"{name}: clingo finds the one grid pysat-lazy finds",
                    bool(asp)
                    and set(asp.values()) == set(lazy.values())
                    and len(asp) == 1,
                )
            check(
                f"{name}: a second clingo hunt gives each seed the same grid",
                asp is not None and again == asp,
            )

        reports = {}
        for engine in ("pysat-lazy", "clingo"):
            r = run_cli(FINDER, "fewest-markings", *BOARD, "--engine", engine,
                "--out", tmp / f"fewest-{engine}", "--max-size", "1")  # fmt: skip
            check(f"fewest-markings on {engine} exits 0 ({r.stderr[-300:]})",
                r.returncode == 0)  # fmt: skip
            reports[engine] = sizes(r)
        check(
            f"fewest-markings: clingo answers each size as pysat-lazy does "
            f"({reports['clingo']})",
            len(reports["clingo"]) == 2 and reports["clingo"] == reports["pysat-lazy"],
        )

        r = run_cli(FINDER, "classify", *BOARD, "--engine", "cpsat",
            "--battenberg", "c1:turn")  # fmt: skip
        check(
            "cpsat refuses a marking by name, exit 2",
            r.returncode == 2 and "--engine cpsat does not take battenberg" in r.stderr,
        )

    r = run_cli(TIMER, "report", "--against", "pysat-lazy",
        TIMING / "pysat-lazy.jsonl", TIMING / "clingo.jsonl")  # fmt: skip
    check(
        f"report --against pysat-lazy reads the timing of record ({r.stderr[-300:]})",
        r.returncode == 0
        and "| 8x8 | clingo | 55.5 | 43.5 | 1.28 |" in r.stdout
        and "| 10x10 | clingo | 123.0 | 97.8 | 1.26 |" in r.stdout,
    )
    finish()


if __name__ == "__main__":
    main()
