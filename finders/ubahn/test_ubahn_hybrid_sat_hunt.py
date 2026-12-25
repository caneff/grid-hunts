"""The hybrid finder's CLI on its PySAT engine (#784, #785), black-box: the
hunt and `classify` with `--engine pysat-lazy`, on five conditions of the
decision log's table, § Hybrid (`test_ubahn_hybrid_sat.py` holds the rest)."""

import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import hybrid
import hybrid_engines
import hybrid_sat
from cli_checks import run_cli
from hunt_test_helpers import assert_seeds_accounted, meeting
from hunt_test_helpers import hunt as run_hunt

FINDER = HERE / "hybrid_finder.py"
BOARD = ["--rows", "4", "--cols", "4", "--timeout", "10"]


def test_the_hunt_and_classify_run_on_this_engine():
    READER = hybrid_engines.HybridFinder(hybrid.Conditions(4, 4))

    def hunt(d, engine, name, *flags, seeds=40):
        label = f"{engine}, {name}"
        found = run_hunt(
            FINDER,
            Path(d) / f"{engine} {name}",
            label,
            *BOARD,
            "--engine",
            engine,
            *flags,
            seeds=seeds,
        )
        assert_seeds_accounted(label, found.summary, seeds)
        assert all(ex["engine"] == engine for ex in found.examples), (
            f"{label}: every record names its engine"
        )
        return (
            found.examples,
            [READER.candidate_from_record(ex).network for ex in found.examples],
            found.empty_reasons,
            found.config,
        )

    engine = "pysat-lazy"
    with tempfile.TemporaryDirectory() as d:
        examples, nets, _, config = hunt(d, engine, "no condition")
        want = meeting([])
        assert len(nets) >= 5 and set(nets) <= want and len(set(nets)) == len(nets), (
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

    # Five rows only; `test_ubahn_hybrid_sat.py`'s table holds every circle
    # condition.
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
    assert r.stdout.splitlines()[1:] == hybrid.drawing(only, 4, 4, [(-1, 0), (1, 3)]), (
        f"{engine}, classify draws the one grid of a unique condition"
    )


def test_engine_pysat_lazy_is_a_pysat_engine():
    assert isinstance(hybrid_engines.ENGINES["pysat-lazy"], hybrid_sat.Engine), (
        "--engine pysat-lazy is a hybrid_sat.Engine"
    )


def test_engines_are_clingo_and_pysat_lazy_only():
    assert set(hybrid_engines.ENGINES) == {"clingo", "pysat-lazy"}, (
        "cpsat and pysat-propagator are retired (#245)"
    )


def test_help_names_every_engine():
    r = run_cli(FINDER, "--help")
    assert r.returncode == 0 and all(
        engine in r.stdout for engine in hybrid_engines.ENGINES
    ), f"--help names every engine ({', '.join(hybrid_engines.ENGINES)})"
