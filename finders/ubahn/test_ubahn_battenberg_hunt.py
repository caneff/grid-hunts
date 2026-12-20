"""The hybrid finder's CLI under Battenberg markings (spec #20, #22),
black-box, on each engine that takes markings.

`--battenberg "CELLS"` names the windows that carry a marking, each by its
top-left cell, and `--battenberg-only` turns the negative constraint on. On
4x4 every example of a hunt must be one of the brute force's grids for its
conditions and pass the hunt's own `verify`, which is the solver-free rule
reader, and `classify` must give the word of four rows of the decision log's
table, § Hybrid: Battenberg markings, the 4x4 answers (the sat suite holds
every row). Then the record's
fields, a record older than the condition, the refusals, and on 5x5 the
symmetry the markings leave.

One CaDiCaL thread; about thirty-five seconds.

    uv run pytest finders/ubahn/test_ubahn_battenberg_hunt.py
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
from cli_checks import read_jsonl, run_cli
from dedupe import IDENTITY
from verified_io import read_verified

FINDER = HERE / "hybrid_finder.py"


def transposed(net):
    return frozenset(
        tuple(sorted(((r1, c1)[::-1], (r2, c2)[::-1]))) for (r1, c1), (r2, c2) in net
    )


def meeting(names, only=False):
    marked = hybrid.parse_windows(" ".join(names), 4, 4)
    return {
        net
        for net in brute.hybrid_grids(4, 4)
        if not hybrid.why_not_hybrid(
            net,
            hybrid.Conditions(4, 4, battenberg=frozenset(marked), battenberg_only=only),
        )
    }


# Four rows only, one per word and flag; every row on both engines is held in
# `test_ubahn_battenberg_sat.py`'s TABLE.
TABLE = (
    ([], "not_unique", "more than one grid"),
    (["--battenberg", "c1:turn"], "unique", "exactly one grid"),
    (
        ["--battenberg", "c1:turn c2:turn r3c1", "--battenberg-only"],
        "unique",
        "exactly one grid",
    ),
    (["--battenberg", "c1:turn", "--battenberg-only"], "infeasible", "no grid"),
)


def test_the_hunt_exits_0_stderr():
    READER = hybrid_engines.HybridFinder(hybrid.Conditions(4, 4))

    def hunt(d, engine, name, *flags, side=4, seeds=20):
        out = Path(d) / f"{engine} {name}"
        board = ["--rows", str(side), "--cols", str(side), "--timeout", "10"]
        r = run_cli(
            FINDER,
            *board,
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
        r = run_cli(FINDER, "verify", str(out))
        _, verdicts = read_verified(out / "verified.jsonl") if examples else (None, [])
        assert (
            r.returncode == 0
            and len(verdicts) == len(examples)
            and all(v["ok"] for v in verdicts)
        ), f"{label}: `verify` passes every example ({len(verdicts)})"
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

    for engine in hybrid_engines.MARKING_ENGINES:
        with tempfile.TemporaryDirectory() as d:
            examples, nets, _, config = hunt(
                d, engine, "c1:turn", "--battenberg", "c1:turn"
            )
            want = meeting(["c1:turn"])
            assert len(want) == 1 and set(nets) == want and len(nets) == 1, (
                f"{engine}, c1:turn marked: one example, the brute force's one grid"
            )
            assert [
                (ex["battenberg"], ex["battenberg_only"], ex["checkerboard_windows"])
                for ex in examples
            ] == [(["c1:turn"], False, ["c1:turn", "c2:turn", "r3c1"])], (
                f"{engine}, c1:turn marked: the record carries the marking, the "
                f"negative constraint off, and the grid's checkerboard windows"
            )
            assert (
                config is not None
                and config.get("battenberg") == ["c1:turn"]
                and "battenberg_only" not in config
            ), f"{engine}, c1:turn marked: run.json carries the marking ({config})"

            old = Path(d) / f"{engine} old"
            old.mkdir()
            record = dict(examples[0])
            for field in ("battenberg", "battenberg_only", "checkerboard_windows"):
                del record[field]
            (old / "examples.jsonl").write_text(json.dumps(record) + "\n")
            (old / "progress.jsonl").write_text(
                json.dumps({"event": "seed_done", "seed": 0, "outcome": "example"})
                + "\n"
            )
            r = run_cli(FINDER, "verify", str(old))
            asked = READER.candidate_from_record(record).conditions
            assert (
                r.returncode == 0
                and [v["ok"] for v in read_verified(old / "verified.jsonl")[1]]
                == [True]
                and asked.battenberg == frozenset()
                and asked.battenberg_only is False
            ), (
                f"{engine}: a record older than the condition verifies, as no "
                f"markings and the constraint off (stderr: {r.stderr[-300:]})"
            )

            for field, value in (
                ("battenberg_only", None),
                ("battenberg_only", "false"),
                ("battenberg_only", 0),
                ("battenberg", None),
                ("battenberg", [3]),
                ("battenberg", "r1c3"),
            ):
                try:
                    READER.candidate_from_record({**examples[0], field: value})
                    refused = "no error"
                except ValueError as e:
                    refused = str(e)
                assert refused.startswith(f"{field} is {value!r}"), (
                    f"{engine}: a record with {field} {value!r} is refused, naming "
                    f"the field ({refused!r})"
                )

            bad = Path(d) / f"{engine} bad"
            bad.mkdir()
            (bad / "examples.jsonl").write_text(
                json.dumps({**examples[0], "battenberg": ["r1c1"]})
                + "\n"
                + json.dumps({**examples[0], "battenberg_only": True})
                + "\n"
            )
            (bad / "progress.jsonl").write_text(
                "".join(
                    json.dumps({"event": "seed_done", "seed": k, "outcome": "example"})
                    + "\n"
                    for k in range(2)
                )
            )
            r = run_cli(FINDER, "verify", str(bad))
            verdicts = read_verified(bad / "verified.jsonl")[1]
            assert (
                r.returncode == 0
                and [v["ok"] for v in verdicts] == [False, False]
                and "Battenberg marking at r1c1: not a checkerboard window"
                in verdicts[0]["reason"]
                and "checkerboard window at c2:turn has no Battenberg marking"
                in verdicts[1]["reason"]
            ), (
                f"{engine}: `verify` rejects a marking that fails and a forbidden "
                f"checkerboard window, each by its window "
                f"({[v.get('reason') for v in verdicts]})"
            )

            examples, nets, _, config = hunt(d, engine, "only", "--battenberg-only")
            want = meeting([], only=True)
            assert (
                len(want) == 16
                and len(nets) >= 5
                and set(nets) <= want
                and all(transposed(a) != b for a in nets for b in nets if a != b)
            ), (
                f"{engine}, --battenberg-only: every example is one of the brute "
                f"force's {len(want)}, none the transpose of another ({len(nets)})"
            )
            assert (
                all(
                    ex["battenberg_only"] is True
                    and ex["battenberg"] == []
                    and ex["checkerboard_windows"] == []
                    for ex in examples
                )
                and config.get("battenberg_only") is True
            ), (
                f"{engine}, --battenberg-only: every record has the constraint on "
                f"and lists no checkerboard window, and run.json has it on"
            )

            _, nets, _, _ = hunt(
                d, engine, "all three", "--battenberg", "r1:turn r2:turn r1c3",
                "--battenberg-only", seeds=3,
            )  # fmt: skip
            want = meeting(["r1:turn", "r2:turn", "r1c3"], only=True)
            assert len(want) == 1 and set(nets) == want and len(nets) == 1, (
                f"{engine}, a grid's three markings and the negative constraint: "
                f"one example, the brute force's one grid"
            )

            examples, _, reasons, _ = hunt(
                d, engine, "one of three", "--battenberg", "c1:turn",
                "--battenberg-only", seeds=3,
            )  # fmt: skip
            assert (
                not examples
                and len(reasons) == 3
                and all("infeasible" in reason for reason in reasons)
            ), (
                f"{engine}, c1:turn marked under the negative constraint: no "
                f"example, three seeds empty as infeasible ({reasons})"
            )

            examples, nets, _, _ = hunt(
                d, engine, "with a circle", "--battenberg", "r3c1", "--circles", "r2c4",
                seeds=3,
            )  # fmt: skip
            assert set(nets) == meeting(["r3c1"]) and [
                (ex["battenberg"], ex["circles"]) for ex in examples
            ] == [(["r3c1"], ["r2c4"])], (
                f"{engine}, r3c1 marked and r2c4 circled: the one grid, the record "
                f"carrying both"
            )

            # The symmetry the markings leave, on 5x5 (the 4x4 grids with a
            # checkerboard window are too few). r2c2's window is its own image in
            # the main diagonal, so the reflection is kept and a grid's transpose
            # is a repeat; c3:straight's image is r3:straight, so a marking there
            # leaves no symmetry and a grid and its transpose are two examples.
            _, nets, _, _ = hunt(d, engine, "5x5 r2c2", "--battenberg", "r2c2", side=5)
            assert len(nets) == 2 and all(
                transposed(a) != b for a in nets for b in nets if a != b
            ), (
                f"{engine}, 5x5 with r2c2 marked: no example is the transpose of "
                f"another ({len(nets)} examples)"
            )
            _, nets, _, _ = hunt(
                d, engine, "5x5 c3:straight", "--battenberg", "c3:straight", side=5
            )
            assert any(transposed(a) == b for a in nets for b in nets if a != b), (
                f"{engine}, 5x5 with c3:straight marked: a grid and its transpose "
                f"are two examples ({len(nets)} examples)"
            )

        for flags, word, said in TABLE:
            label = f"{engine}, classify {' '.join(flags) or 'no condition'}"
            r = run_cli(FINDER,
                "classify", "--rows", "4", "--cols", "4", "--timeout", "10",
                "--engine", engine, *flags,
            )  # fmt: skip
            first = r.stdout.splitlines()[:1]
            assert r.returncode == 0 and first == [f"{word}: {said}"], (
                f"{label}: {word}, {said} ({first}, stderr: {r.stderr[-300:]})"
            )

        with tempfile.TemporaryDirectory() as d:
            for i, (name, off) in enumerate(
                (("r4c4", "r4c5"), ("r4:turn", "r5:turn"), ("r1:blank", "r1:blank"))
            ):
                out = Path(d) / str(i)
                flags = ["--rows", "4", "--cols", "4", "--engine", engine]
                flags += ["--battenberg", name]
                r = run_cli(
                    FINDER, *flags, "--out", str(out), "--seeds=0:1", "--workers", "1"
                )
                assert (
                    r.returncode == 2
                    and f"--battenberg: window {name} is not wholly on" in r.stderr
                    and f"{off} is off it" in r.stderr
                    and not out.exists()
                ), (
                    f"{engine}: hunt --battenberg {name} is refused, exit 2, naming "
                    f"{off} ({r.stderr.strip()[-120:]!r})"
                )
                r = run_cli(FINDER, "classify", *flags)
                assert (
                    r.returncode == 2
                    and f"{off} is off it" in r.stderr
                    and not r.stdout
                ), (
                    f"{engine}: classify --battenberg {name} is refused, exit 2, "
                    f"naming {off}"
                )


def test_retired_engines_are_refused_exit_2_naming_the_two_left():
    """`cpsat` and `pysat-propagator` were retired (#245): every subcommand
    that takes `--engine` refuses them, naming the engines left."""
    with tempfile.TemporaryDirectory() as d:
        for retired in ("cpsat", "pysat-propagator"):
            for i, command in enumerate(
                ("hunt", "classify", "climb", "fewest-markings")
            ):
                out = Path(d) / f"{retired}-{i}"
                board = ["--rows", "4", "--cols", "4", "--engine", retired]
                run = [] if command == "hunt" else [command]
                tail = ["--out", str(out)] if command != "classify" else []
                if command == "hunt":
                    tail += ["--seeds=0:1", "--workers", "1"]
                r = run_cli(FINDER, *run, *board, *tail)
                assert (
                    r.returncode == 2
                    and "'clingo'" in r.stderr
                    and "'pysat-lazy'" in r.stderr
                    and retired in r.stderr
                    and not r.stdout
                    and not out.exists()
                ), (
                    f"{command} --engine {retired} is refused, exit 2, naming "
                    f"clingo and pysat-lazy ({r.stderr.strip()[-160:]!r})"
                )


def test_a_hunt_recorded_under_a_retired_engine_still_reads():
    """A hunt directory written when `cpsat` or `pysat-propagator` ran
    (config and every record say so) still passes `verify` and prints
    `summary` and `links`: nothing reads the engine back (#245)."""
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        r = run_cli(FINDER, "--rows", "4", "--cols", "4", "--engine", "pysat-lazy",
            "--out", str(out), "--seeds=0:2", "--workers", "1",
        )  # fmt: skip
        assert r.returncode == 0, r.stderr[-300:]
        for retired in ("cpsat", "pysat-propagator"):
            for path in out.rglob("*.json*"):
                text = path.read_text()
                path.write_text(text.replace("pysat-lazy", retired))
            assert retired in (out / "run.json").read_text(), (
                f"the hunt's config says {retired}"
            )
            for command in ("verify", "summary", "links"):
                r = run_cli(FINDER, command, out)
                assert r.returncode == 0, (
                    f"{command} on a hunt recorded under {retired}: "
                    f"exit {r.returncode} ({r.stderr[-200:]!r})"
                )
            # The next loop's retired name replaces this one.
            for path in out.rglob("*.json*"):
                path.write_text(path.read_text().replace(retired, "pysat-lazy"))


def test_verify_and_render_refuse_the_battenberg_flags():
    for command in ("verify", "render"):
        for flags, named in (
            (["--battenberg", "c1:turn"], "--battenberg"),
            (["--battenberg-only"], "--battenberg-only"),
        ):
            r = run_cli(FINDER, *flags, command, "nowhere")
            assert (
                r.returncode == 2
                and f"hybrid_finder: {named} is not for `{command}`" in r.stderr
            ), f"{command} {' '.join(flags)} is refused, exit 2, naming the flag"


def test_the_reflection_is_kept_only_for_self_mapping_markings():
    # The condition's symmetry counts markings: the reflection in the main
    # diagonal is kept only when the marked windows map onto themselves.
    for names, kept in (
        ("", True),
        ("r2c2", True),
        ("c3:straight r3:straight", True),
        ("c3:straight", False),
        ("r2c2 r1c2", False),
    ):
        marked = hybrid.parse_windows(names, 5, 5)
        group = hybrid_engines.condition_symmetry(
            hybrid.Conditions(5, 5, battenberg=marked)
        )
        assert (group != IDENTITY) is kept, (
            f"5x5 markings {names or 'none'}: the reflection is "
            f"{'kept' if kept else 'not a symmetry'}"
        )


def test_help_names_battenberg_and_battenberg_only():
    r = run_cli(FINDER, "--help")
    assert (
        r.returncode == 0
        and "--battenberg " in r.stdout
        and "--battenberg-only" in r.stdout
    ), "--help names --battenberg and --battenberg-only"
