"""The hybrid finder's CLI on its PySAT engines (#784, #785), black-box.

`test_ubahn_hybrid_hunt.py` is the CLI's own test, on the CP-SAT engine. This
one runs the hunt and `classify` again with `--engine` naming each PySAT
engine: every example must be one of the brute force's valid hybrid grids for
its conditions and pass the hunt's own `verify`, which is the solver-free
rule reader, and `classify` must give the decision log's words for five
conditions of its table, § Hybrid (`test_ubahn_hybrid_sat.py` holds the rest).
One CaDiCaL thread; about eight seconds an engine.

    uv run pytest finders/ubahn/test_ubahn_hybrid_sat_hunt.py
"""

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import brute
import hybrid
import hybrid_engines
import hybrid_sat
import network
from cli_checks import read_jsonl, run_cli

FINDER = HERE / "hybrid_finder.py"
BOARD = ["--rows", "4", "--cols", "4", "--timeout", "10"]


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


def test_the_hunt_exits_0_stderr():
    READER = hybrid_engines.HybridFinder(hybrid.Conditions(4, 4))

    def hunt(d, engine, name, *flags, seeds=40):
        out = Path(d) / f"{engine} {name}"
        r = run_cli(
            FINDER,
            *BOARD,
            "--engine",
            engine,
            *flags,
            "--out",
            str(out),
            f"--seeds=0:{seeds}",
            "--workers",
            "1",
        )
        label = f"{engine}, {name}"
        assert r.returncode == 0, (
            f"{label}: the hunt exits 0 (stderr: {r.stderr[-500:]})"
        )
        examples = read_jsonl(out / "examples.jsonl")
        summary = json.loads((out / "summary.json").read_text())
        assert (
            summary.get("seeds_done") == seeds
            and summary["examples"] + summary["duplicates"] + summary["empty"] == seeds
            and summary["rejected"] == 0
        ), f"{label}: every seed is accounted for, none rejected by verify"
        assert all(ex["engine"] == engine for ex in examples), (
            f"{label}: every record names its engine"
        )
        return (
            examples,
            [READER.candidate_from_record(ex).network for ex in examples],
            [
                e.get("empty_reason")
                for e in read_jsonl(out / "progress.jsonl")
                if e.get("outcome") == "empty"
            ],
            json.loads((out / "run.json").read_text()).get("config"),
        )

    for engine in hybrid_engines.PYSAT_ENGINES:
        with tempfile.TemporaryDirectory() as d:
            examples, nets, _, config = hunt(d, engine, "no condition")
            want = meeting([])
            assert (
                len(nets) >= 5 and set(nets) <= want and len(set(nets)) == len(nets)
            ), (
                f"{engine}, no condition: the hunt wrote examples, each a "
                f"brute-force hybrid grid and no two the same ({len(nets)})"
            )
            assert config is not None and config["engine"] == engine, (
                f"{engine}, no condition: run.json records the engine"
            )

            _, nets, _, _ = hunt(d, engine, "r2c4", "--circles", "r2c4")
            want = meeting(["r2c4"])
            assert nets and set(nets) <= want and len(set(nets)) == len(nets), (
                f"{engine}, r2c4 circled: every example is one of the brute force's "
                f"{len(want)}, each once ({len(nets)} examples)"
            )

            _, nets, _, _ = hunt(
                d,
                engine,
                "two crosses",
                "--circles",
                "c1:turn c4:turn",
                "--exactly",
                "2:cross:r2",
            )
            want = meeting(["c1:turn", "c4:turn"], "2:cross:r2")
            assert len(want) == 2 and nets and set(nets) <= want, (
                f"{engine}, 2 crosses in r2, c1:turn and c4:turn circled: every "
                f"example is one of the brute force's {len(want)} ({len(nets)})"
            )

            examples, _, reasons, _ = hunt(
                d, engine, "no grid", "--circles", "r2c2 r2c4", seeds=3
            )
            assert (
                not examples
                and len(reasons) == 3
                and all("infeasible" in reason for reason in reasons)
            ), (
                f"{engine}, r2c2 and r2c4 circled: no example, three seeds empty as "
                f"infeasible ({reasons})"
            )

        # Five rows only; every circle condition on both engines is held in
        # `test_ubahn_hybrid_sat.py`'s table.
        for flags, word, said in (
            ([], "not_unique", "more than one grid"),
            (["--circles", "c1:turn r2c4"], "unique", "exactly one grid"),
            (["--circles", "r2c2 r2c4"], "infeasible", "no grid"),
            (["--exactly", "2:cross:r2"], "not_unique", "more than one grid"),
            (["--exactly", "2:cross:r2", "--circles", "r2c4"], "infeasible", "no grid"),
        ):
            label = f"{engine}, classify {' '.join(flags) or 'no condition'}"
            r = run_cli(FINDER, "classify", *BOARD, "--engine", engine, *flags)
            first = r.stdout.splitlines()[:1]
            assert r.returncode == 0 and first == [f"{word}: {said}"], (
                f"{label}: {word}, {said} ({first}, stderr: {r.stderr[-300:]})"
            )
            r = run_cli(FINDER,
                "classify", "--rows", "4", "--cols", "4", "--engine", engine, *flags,
                "--timeout", "0",
            )  # fmt: skip
            assert r.returncode == 0 and r.stdout.splitlines() == [
                "timeout: time limit reached"
            ], f"{label} with a zero time limit: timeout ({r.stdout.strip()!r})"

        r = run_cli(
            FINDER, "classify", *BOARD, "--engine", engine, "--circles", "c1:turn r2c4"
        )
        (only,) = meeting(["c1:turn", "r2c4"])
        assert r.stdout.splitlines()[1:] == hybrid.drawing(
            only, 4, 4, [(-1, 0), (1, 3)]
        ), f"{engine}, classify draws the one grid of a unique condition"


def test_engine_pysat_lazy_is_the_pysat_engine_with_lazy():

    assert hybrid_engines.ENGINES["pysat-lazy"] == hybrid_sat.Engine(hybrid_sat.LAZY), (
        "--engine pysat-lazy is the PySAT engine with lazy connectivity cuts"
    )


def test_engine_pysat_propagator_is_the_one_with_the():
    assert hybrid_engines.ENGINES.get("pysat-propagator") == hybrid_sat.Engine(
        hybrid_sat.PROPAGATOR
    ), "--engine pysat-propagator is the one with the connectivity propagator"


def test_help_names_every_engine():
    r = run_cli(FINDER, "--help")
    assert r.returncode == 0 and all(
        engine in r.stdout for engine in hybrid_engines.ENGINES
    ), f"--help names every engine ({', '.join(hybrid_engines.ENGINES)})"
