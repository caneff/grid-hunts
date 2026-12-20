"""A fresh toy hunt through the `hunt` CLI, black-box (#484).

Runs finders/hunt/toy_finder.py as a subprocess and checks only what a
caller of the hunt CLI can see: exit code, the four output files, and their
contents -- never an internal of driver.py or toy_finder.py.

    uv run pytest finders/hunt/test_toy_hunt.py
"""

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cli_checks import check_refusal
from dedupe import D4, canonical_key
from subprocess_env import pin_idle_load, success_env

pin_idle_load()

HERE = Path(__file__).resolve().parent
TOY_FINDER = HERE / "toy_finder.py"
SLOW_FINDER = HERE / "toy_slow_finder.py"


def test_exit_code_0_stderr():

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        result = subprocess.run(
            [sys.executable, str(TOY_FINDER), "--out", str(out), "--seeds", "0:200"],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        assert result.returncode == 0, f"exit code 0 (stderr: {result.stderr[-500:]})"

        for name in ("examples.jsonl", "summary.json", "progress.jsonl", "run.json"):
            assert (out / name).exists(), f"{name} was written"

        examples = [
            json.loads(line)
            for line in (out / "examples.jsonl").read_text().splitlines()
            if line
        ]
        summary = json.loads((out / "summary.json").read_text())
        run_info = json.loads((out / "run.json").read_text())
        progress = [
            json.loads(line)
            for line in (out / "progress.jsonl").read_text().splitlines()
            if line
        ]

        assert summary.get("examples") == len(examples), (
            "summary.json's example count matches examples.jsonl's line count"
        )
        assert run_info.get("argv") == ["--out", str(out), "--seeds", "0:200"], (
            "run.json records the argv used"
        )
        assert sum(1 for e in progress if e.get("event") == "seed_done") == 200, (
            "progress.jsonl has one seed_done event per seed in the range"
        )

        # Recheck toy_finder.py's even-count rule against every line written.
        all_even = all(sum(ex["grid"]) % 2 == 0 for ex in examples)
        assert all_even, "no rejected (odd-count) candidate reached examples.jsonl"

        assert len(examples) > 0, "at least one example was found over 200 seeds"

        keys = [canonical_key(tuple(ex["grid"]), D4) for ex in examples]
        assert len(keys) == len(set(keys)), "no two examples are equal under D4"


def test_an_out_holding_examples_jsonl_but_no_run_json_is():

    with tempfile.TemporaryDirectory() as tmp:
        # An --out that holds a hunt's output file but no run.json is not a
        # hunt this driver can resume, and it is not empty: the hunt refuses
        # (exit 2, naming the file) and leaves what is there untouched, instead
        # of appending to someone's examples.jsonl (#669).
        out = Path(tmp) / "hunt-out"
        out.mkdir()
        occupant = out / "examples.jsonl"
        occupant.write_text('{"grid": [9]}\n')
        result = subprocess.run(
            [sys.executable, str(TOY_FINDER), "--out", str(out), "--seeds", "0:5"],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        assert result.returncode == 2 and "examples.jsonl" in result.stderr, (
            f"an --out holding examples.jsonl but no run.json is refused, naming "
            f"the file (exit {result.returncode}, stderr: {result.stderr[-300:]})"
        )
        assert occupant.read_text() == '{"grid": [9]}\n' and sorted(
            p.name for p in out.iterdir()
        ) == [".lock", "examples.jsonl"], (
            "the refused hunt left the occupant and added no hunt file"
        )


def test_the_refused_hunt_wrote_nothing_each_seed_appears_once():

    with tempfile.TemporaryDirectory() as tmp:
        # A second hunt on an --out whose first hunt is still running must
        # refuse and leave the first one's output alone. The first is slow and
        # the second starts only once the first's progress.jsonl exists, so the
        # overlap is certain.
        out = Path(tmp) / "hunt-out"
        argv = [sys.executable, str(SLOW_FINDER), "--out", str(out), "--seeds", "0:400"]
        first = subprocess.Popen(
            argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=success_env()
        )
        try:
            deadline = time.time() + 10
            while not (out / "progress.jsonl").exists() and time.time() < deadline:
                time.sleep(0.01)
            assert first.poll() is None, "the first hunt is running"
            second = subprocess.run(
                argv, capture_output=True, text=True, env=success_env()
            )
            assert (
                second.returncode == 2 and "an active hunt (locked)" in second.stderr
            ), (
                f"a second hunt on a running hunt's --out exits 2 "
                f"(exit {second.returncode}, stderr: {second.stderr[-300:]})"
            )
            assert first.poll() is None, "the first hunt is still running"
        finally:
            first.kill()
            first.communicate()
        seeds_logged = [
            json.loads(line)["seed"]
            for line in (out / "progress.jsonl").read_text().splitlines()
            if line
        ]
        assert (
            seeds_logged
            and seeds_logged == sorted(set(seeds_logged))
            and seeds_logged == list(range(len(seeds_logged)))
        ), "the refused hunt wrote nothing: each seed appears once, in order"


def test_empty_range_exits_0_stderr():

    with tempfile.TemporaryDirectory() as tmp:
        # An empty seed range is a completed hunt that found nothing, not an
        # error: all four files exist, summary.json's counts zero.
        out = Path(tmp) / "hunt-out"
        result = subprocess.run(
            [sys.executable, str(TOY_FINDER), "--out", str(out), "--seeds", "5:5"],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        assert result.returncode == 0, (
            f"empty range exits 0 (stderr: {result.stderr[-500:]})"
        )
        for name in ("examples.jsonl", "summary.json", "progress.jsonl", "run.json"):
            assert (out / name).exists(), f"empty range still writes {name}"
        summary = json.loads((out / "summary.json").read_text())
        assert summary.get("seeds_done") == 0 and summary.get("examples") == 0, (
            "empty range's summary.json has zero seeds_done and examples"
        )


def test_a_finder_with_a_partial_symmetry_group_refuses():

    with tempfile.TemporaryDirectory() as tmp:
        # A finder whose declared symmetry group isn't closed under composition
        # ([identity, rotate90] on a 2x2 board is missing rotate180 and
        # rotate270) must be refused before any output file exists (#508) --
        # not partway through the seed loop, on the first candidate that
        # reaches canonical_key.
        out = Path(tmp) / "hunt-out"
        bad_finder_script = f"""
import sys
sys.path.insert(0, {str(HERE)!r})
from driver import run
from protocol import Verdict

class PartialGroupFinder:
    symmetry = [(0, 1, 2, 3), (1, 3, 0, 2)]

    def propose(self, rng):
        return (0, 0, 0, 0)

    def verify(self, candidate):
        return Verdict(ok=True)

    def record(self, candidate):
        return {{"grid": list(candidate)}}

    def key(self, candidate):
        return candidate

sys.exit(run(PartialGroupFinder(), sys.argv[1:]))
"""
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                bad_finder_script,
                "--out",
                str(out),
                "--seeds",
                "0:5",
            ],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        # Exact code 2 and the message: an unrelated crash also exits nonzero.
        check_refusal(
            "a finder with a partial symmetry group refuses",
            result,
            "invalid symmetry group",
        )
        assert not out.exists(), "a finder with a partial symmetry group writes nothing"


def test_a_typo_d_string_symmetry_refuses():

    with tempfile.TemporaryDirectory() as tmp:
        # A typo'd string symmetry (e.g. "d4" instead of dedupe.D4) must not
        # slip past the pre-flight gate and reach `canonical_key` uncaught
        # mid-loop, after output already exists.
        out = Path(tmp) / "hunt-out"
        typo_finder_script = f"""
import sys
sys.path.insert(0, {str(HERE)!r})
from driver import run
from protocol import Verdict

class TypoSymmetryFinder:
    symmetry = "d4"

    def propose(self, rng):
        return (0, 0, 0, 0)

    def verify(self, candidate):
        return Verdict(ok=True)

    def record(self, candidate):
        return {{"grid": list(candidate)}}

    def key(self, candidate):
        return candidate

sys.exit(run(TypoSymmetryFinder(), sys.argv[1:]))
"""
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                typo_finder_script,
                "--out",
                str(out),
                "--seeds",
                "0:5",
            ],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        check_refusal(
            "a typo'd string symmetry refuses", result, "invalid symmetry group"
        )
        assert not out.exists(), "a typo'd string symmetry writes nothing"


def test_a_symmetry_group_whose_map_length_doesn_t_match_key():

    with tempfile.TemporaryDirectory() as tmp:
        # A structurally valid, closed custom group (#511's own checks all pass)
        # whose maps are simply the wrong length for the finder's real key()
        # must not reach canonical_key uncaught mid-loop, after run.json and
        # summary.json already exist (#509). validate_group derives n from the
        # maps (4) and never sees the 9-cell key, so only canonical_key catches
        # it.
        out = Path(tmp) / "hunt-out"
        mismatched_length_script = f"""
import sys
sys.path.insert(0, {str(HERE)!r})
from driver import run
from protocol import Verdict

class MismatchedLengthFinder:
    symmetry = [(0, 1, 2, 3), (1, 3, 0, 2), (2, 0, 3, 1), (3, 2, 1, 0)]

    def propose(self, rng):
        return (0,) * 9

    def verify(self, candidate):
        return Verdict(ok=True)

    def record(self, candidate):
        return {{"grid": list(candidate)}}

    def key(self, candidate):
        return candidate

sys.exit(run(MismatchedLengthFinder(), sys.argv[1:]))
"""
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                mismatched_length_script,
                "--out",
                str(out),
                "--seeds",
                "0:5",
            ],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        check_refusal(
            "a symmetry group whose map length doesn't match key() refuses",
            result,
            "invalid symmetry group",
        )
        assert (
            "a custom cell map must be a permutation of range(9), got (0, 1, 2, 3)"
            in result.stderr
        ), "the refusal names the length mismatch"
        assert out.exists() and {p.name for p in out.iterdir()} == {".lock"}, (
            "a mismatched-length symmetry group leaves only .lock behind (#519, "
            "see driver.py's _cleanup_partial_output)"
        )

    with tempfile.TemporaryDirectory() as tmp:
        # A generator-typed `symmetry` is a second shape of the same bug: the
        # pre-flight's list() drains it, so canonical_key later sees it empty
        # and fails "must not be empty" with output already on disk.
        out = Path(tmp) / "hunt-out"
        generator_symmetry_script = f"""
import sys
sys.path.insert(0, {str(HERE)!r})
from driver import run
from protocol import Verdict

class GeneratorSymmetryFinder:
    symmetry = (m for m in [(0, 1, 2, 3), (1, 3, 0, 2), (2, 0, 3, 1), (3, 2, 1, 0)])

    def propose(self, rng):
        return (0, 0, 0, 0)

    def verify(self, candidate):
        return Verdict(ok=True)

    def record(self, candidate):
        return {{"grid": list(candidate)}}

    def key(self, candidate):
        return candidate

sys.exit(run(GeneratorSymmetryFinder(), sys.argv[1:]))
"""
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                generator_symmetry_script,
                "--out",
                str(out),
                "--seeds",
                "0:5",
            ],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        check_refusal(
            "a generator-typed symmetry group refuses", result, "invalid symmetry group"
        )
        assert "must not be empty" in result.stderr, (
            "the refusal names the exhausted-generator failure"
        )
        assert out.exists() and {p.name for p in out.iterdir()} == {".lock"}, (
            "a generator-typed symmetry group leaves only .lock behind (#519, "
            "see driver.py's _cleanup_partial_output)"
        )

    with tempfile.TemporaryDirectory() as tmp:
        # A ValueError raised by the finder's own key() -- nothing to do with
        # the symmetry group -- must not be relabelled a symmetry failure and
        # must not have its output silently removed: finder.key() is called
        # outside the try that catches canonical_key's ValueError.
        out = Path(tmp) / "hunt-out"
        finder_bug_script = f"""
import sys
sys.path.insert(0, {str(HERE)!r})
from driver import run
from protocol import Verdict

class FinderOwnBugFinder:
    symmetry = [(0, 1, 2, 3), (1, 3, 0, 2), (2, 0, 3, 1), (3, 2, 1, 0)]

    def propose(self, rng):
        return (0, 0, 0, 0)

    def verify(self, candidate):
        return Verdict(ok=True)

    def record(self, candidate):
        return {{"grid": list(candidate)}}

    def key(self, candidate):
        raise ValueError("finder's own bug: bad int literal")

sys.exit(run(FinderOwnBugFinder(), sys.argv[1:]))
"""
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                finder_bug_script,
                "--out",
                str(out),
                "--seeds",
                "0:5",
            ],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        assert "invalid symmetry group" not in result.stderr, (
            "a finder's own ValueError from key() is not relabelled an invalid "
            f"symmetry group (stderr: {result.stderr[-300:]})"
        )
        assert (
            result.returncode == 1
            and "finder's own bug: bad int literal" in result.stderr
        ), (
            "a finder's own ValueError from key() still surfaces: exit 1 and its "
            f"message on stderr (exit {result.returncode}, stderr: "
            f"{result.stderr[-300:]})"
        )

    with tempfile.TemporaryDirectory() as tmp:
        # The built-in D4 group raising on a non-square grid is a separate,
        # out-of-scope bug (#509 is about custom groups only) -- it must not be
        # caught and relabelled "invalid symmetry group".
        out = Path(tmp) / "hunt-out"
        d4_mismatch_script = f"""
import sys
sys.path.insert(0, {str(HERE)!r})
from driver import run
from protocol import Verdict

class NonSquareD4Finder:
    def propose(self, rng):
        return (0,) * 6

    def verify(self, candidate):
        return Verdict(ok=True)

    def record(self, candidate):
        return {{"grid": list(candidate)}}

    def key(self, candidate):
        return candidate

sys.exit(run(NonSquareD4Finder(), sys.argv[1:]))
"""
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                d4_mismatch_script,
                "--out",
                str(out),
                "--seeds",
                "0:5",
            ],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        assert "invalid symmetry group" not in result.stderr, (
            "a non-square grid under the built-in D4 group is not relabelled "
            f"an invalid symmetry group (stderr: {result.stderr[-300:]})"
        )
        assert "D4 needs a square grid" in result.stderr, (
            "D4 needs a square grid still surfaces its own message"
        )

    with tempfile.TemporaryDirectory() as tmp:
        # A --out that already holds content this run didn't write (and that
        # isn't one of the four hunt output files) must survive a symmetry
        # refusal: cleanup removes only what this run itself may have created,
        # never a blanket rmtree of the whole directory.
        out = Path(tmp) / "hunt-out"
        out.mkdir()
        sentinel = out / "notes.txt"
        sentinel.write_text("unrelated content the driver never wrote\n")
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                mismatched_length_script,
                "--out",
                str(out),
                "--seeds",
                "0:5",
            ],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        check_refusal(
            "a mismatched-length refusal into a --out holding unrelated content still refuses",
            result,
            "invalid symmetry group",
        )
        assert (
            sentinel.exists()
            and sentinel.read_text() == "unrelated content the driver never wrote\n"
        ), "unrelated content in --out survives the cleanup"
        assert (
            not (out / "run.json").exists() and not (out / "summary.json").exists()
        ), "the hunt's own output files are still removed from --out"
        assert (out / ".lock").exists(), (
            "--out/.lock survives the cleanup (#519): unlinking it here while "
            "this process's own finally block still holds its flock would let "
            "a second process's fresh .lock (a new inode, same path) be locked "
            "while this process is still inside its own now-meaningless unlock"
        )

    with tempfile.TemporaryDirectory() as tmp:
        # A symmetry mismatch that surfaces on a *resume*, not a fresh hunt,
        # must not delete a prior attempt's genuine completed results -- only
        # this attempt's own output, if any. Hand-
        # built the same way test_hunt_resume.py hand-corrupts its resume
        # fixtures: a completed, confirmed seed 0 (matching progress.jsonl and
        # examples.jsonl, the way an uninterrupted prior run would leave them)
        # and an untouched seed 1, so resuming over the same 2-seed range must
        # reprocess only seed 1 -- with a finder whose key() no longer matches
        # the declared group.
        out = Path(tmp) / "hunt-out"
        out.mkdir()
        argv = ["--out", str(out), "--seeds", "0:2"]
        (out / "run.json").write_text(
            json.dumps(
                {
                    "argv": argv,
                    "git_sha": "0" * 40,
                    "start_time": "2026-01-01T00:00:00+00:00",
                }
            )
        )
        (out / "progress.jsonl").write_text(
            json.dumps({"event": "seed_done", "seed": 0, "outcome": "example"}) + "\n"
        )
        base_examples = (
            json.dumps({"grid": [0, 1, 2, 3], "__dedupe_key__": [0, 1, 2, 3]}) + "\n"
        )
        (out / "examples.jsonl").write_text(base_examples)
        (out / "summary.json").write_text(
            json.dumps(
                {
                    "seeds_done": 1,
                    "examples": 1,
                    "rejected": 0,
                    "duplicates": 0,
                    "empty": 0,
                }
            )
        )

        resumed = subprocess.run(
            [sys.executable, "-c", mismatched_length_script, *argv],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        check_refusal(
            "resuming into a symmetry mismatch still refuses",
            resumed,
            "invalid symmetry group",
        )
        assert out.exists() and (out / "examples.jsonl").read_text() == base_examples, (
            "the prior run's genuine example survives a resume-time symmetry mismatch"
        )
        assert (out / "run.json").exists(), (
            "run.json from the base hunt is left in place, not deleted"
        )

    with tempfile.TemporaryDirectory() as tmp:
        # The symmetry check runs ahead of reconciliation and any write (#525),
        # so a refused resume leaves every hunt file exactly as the base hunt
        # produced it. A genuine base hunt supplies the files; progress.jsonl is
        # then truncated to orphan the one example, so reconciliation would
        # trim examples.jsonl and rewrite summary.json if the symmetry check did
        # not refuse first.
        out = Path(tmp) / "hunt-out"
        valid_script = f"""
import sys
sys.path.insert(0, {str(HERE)!r})
from driver import run
from protocol import Verdict

class ValidGroupFinder:
    symmetry = [(0, 1, 2, 3), (1, 3, 0, 2), (2, 0, 3, 1), (3, 2, 1, 0)]

    def propose(self, rng):
        return (0, 1, 2, 3)

    def verify(self, candidate):
        return Verdict(ok=True)

    def record(self, candidate):
        return {{"grid": list(candidate)}}

    def key(self, candidate):
        return candidate

sys.exit(run(ValidGroupFinder(), sys.argv[1:]))
"""
        base = subprocess.run(
            [sys.executable, "-c", valid_script, "--out", str(out), "--seeds", "0:1"],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        assert base.returncode == 0, (
            f"base hunt for the byte-for-byte-unchanged test exits 0 (stderr: "
            f"{base.stderr[-300:]})"
        )

        (out / "progress.jsonl").write_bytes(b"")  # orphan the one example

        snapshot = {
            name: (out / name).read_bytes()
            for name in ("run.json", "summary.json", "progress.jsonl", "examples.jsonl")
        }

        resumed = subprocess.run(
            [
                sys.executable,
                "-c",
                mismatched_length_script,
                "--out",
                str(out),
                "--seeds",
                "0:1",
            ],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        check_refusal(
            "resuming an orphan-example hunt into a symmetry mismatch still refuses",
            resumed,
            "invalid symmetry group",
        )
        assert all(
            (out / name).exists() and (out / name).read_bytes() == content
            for name, content in snapshot.items()
        ), (
            "every hunt file is still byte-for-byte what the base hunt wrote "
            "-- the symmetry check refused before reconciliation could rewrite "
            "anything"
        )


def test_resuming_a_reconcilable_away_done_seed_into_a_symmetry():

    with tempfile.TemporaryDirectory() as tmp:
        # The symmetry probe must check the seeds reconciliation will actually
        # leave un-done (#525), not a raw read of progress.jsonl. Seed 0 is
        # marked done with an example that examples.jsonl lacks, so
        # reconciliation un-dones it; only its candidate misfits the group. A
        # probe using the raw done set checks seed 1 and passes. The two
        # `randint` draws below are `random.Random(0)`/`random.Random(1)`'s
        # own first draw -- the only way `propose` can tell seeds apart, since
        # it only ever sees an already-seeded `rng`, never the seed itself.
        out = Path(tmp) / "hunt-out"
        out.mkdir()
        argv = ["--out", str(out), "--seeds", "0:2"]
        (out / "run.json").write_text(
            json.dumps(
                {
                    "argv": argv,
                    "git_sha": "0" * 40,
                    "start_time": "2026-01-01T00:00:00+00:00",
                }
            )
        )
        (out / "progress.jsonl").write_text(
            json.dumps({"event": "seed_done", "seed": 0, "outcome": "example"}) + "\n"
        )
        progress_before = (out / "progress.jsonl").read_text()
        reconciled_probe_script = f"""
import sys
sys.path.insert(0, {str(HERE)!r})
from driver import run
from protocol import Verdict

class ReconciledFirstSeedFinder:
    symmetry = [(0, 1, 2, 3), (1, 3, 0, 2), (2, 0, 3, 1), (3, 2, 1, 0)]

    def propose(self, rng):
        if rng.randint(0, 10 ** 9) == 906691059:  # random.Random(0)'s draw
            return (0,) * 9
        return (0, 1, 2, 3)

    def verify(self, candidate):
        return Verdict(ok=True)

    def record(self, candidate):
        return {{"grid": list(candidate)}}

    def key(self, candidate):
        return candidate

sys.exit(run(ReconciledFirstSeedFinder(), sys.argv[1:]))
"""
        resumed = subprocess.run(
            [sys.executable, "-c", reconciled_probe_script, *argv],
            capture_output=True,
            text=True,
        )
        check_refusal(
            "resuming a reconcilable-away 'done' seed into a symmetry mismatch still refuses",
            resumed,
            "invalid symmetry group",
        )
        assert (out / "progress.jsonl").read_text() == progress_before, (
            "progress.jsonl is untouched -- the check ran before reconciliation "
            "could trim the seed it depends on"
        )
        assert not (out / "summary.json").exists(), (
            "no summary.json was written -- the mismatch surfaced before the "
            "loop, not mid-loop after a truncate/rewrite"
        )
        assert not (out / "examples.jsonl").exists(), "examples.jsonl was never created"


def test_resuming_an_already_fully_done_hunt_into_a_stale():

    with tempfile.TemporaryDirectory() as tmp:
        # A resume whose whole seed range is done gives the live probe no
        # un-done seed to check, so a group that no longer fits the recorded
        # key (a length-9 identity against length-4 keys) must be caught by the
        # recorded key length alone. `propose` raises if called.
        out = Path(tmp) / "hunt-out"
        out.mkdir()
        argv = ["--out", str(out), "--seeds", "0:1"]
        (out / "run.json").write_text(
            json.dumps(
                {
                    "argv": argv,
                    "git_sha": "0" * 40,
                    "start_time": "2026-01-01T00:00:00+00:00",
                }
            )
        )
        (out / "progress.jsonl").write_text(
            json.dumps({"event": "seed_done", "seed": 0, "outcome": "example"}) + "\n"
        )
        base_examples = (
            json.dumps({"grid": [0, 1, 2, 3], "__dedupe_key__": [0, 1, 2, 3]}) + "\n"
        )
        (out / "examples.jsonl").write_text(base_examples)
        progress_before = (out / "progress.jsonl").read_text()
        all_done_stale_shape_script = f"""
import sys
sys.path.insert(0, {str(HERE)!r})
from driver import run
from protocol import Verdict

class AllDoneStaleShapeFinder:
    symmetry = [(0, 1, 2, 3, 4, 5, 6, 7, 8)]

    def propose(self, rng):
        raise AssertionError("propose() must not be called -- every seed "
                              "in range is already done")

    def verify(self, candidate):
        return Verdict(ok=True)

    def record(self, candidate):
        return {{"grid": list(candidate)}}

    def key(self, candidate):
        return candidate

sys.exit(run(AllDoneStaleShapeFinder(), sys.argv[1:]))
"""
        resumed = subprocess.run(
            [sys.executable, "-c", all_done_stale_shape_script, *argv],
            capture_output=True,
            text=True,
        )
        check_refusal(
            "resuming an already-fully-done hunt into a stale recorded shape still refuses",
            resumed,
            "invalid symmetry group",
        )
        assert (out / "progress.jsonl").read_text() == progress_before, (
            "progress.jsonl is untouched"
        )
        assert (out / "examples.jsonl").read_text() == base_examples, (
            "examples.jsonl is untouched"
        )
        assert not (out / "summary.json").exists(), "no summary.json was written"


def test_base_hunt_for_the_live_reference_state_test_exits_0():

    with tempfile.TemporaryDirectory() as tmp:
        # The probe's save_state()/load_state() round-trip must deep-copy: here
        # save_state returns a live list that propose appends to, so a shallow
        # snapshot would see the probe's own extra propose() bleed in.
        #
        # A base hunt of one seed completes, then state.json is deleted. A
        # stateful finder with no state.json cannot prove it caught up, so
        # reconciliation un-dones the seed and the probe's one candidate starts
        # from an empty log, where a live-reference bug is not masked.
        out = Path(tmp) / "hunt-out"
        live_reference_script = f"""
import sys
sys.path.insert(0, {str(HERE)!r})
from driver import run
from protocol import Verdict

class LiveReferenceStateFinder:
    symmetry = [(0, 1, 2, 3), (1, 3, 0, 2), (2, 0, 3, 1), (3, 2, 1, 0)]

    def __init__(self):
        self.log = []

    def propose(self, rng):
        self.log.append(1)
        return (0, 1, 2, 3)

    def verify(self, candidate):
        return Verdict(ok=True)

    def record(self, candidate):
        return {{"grid": list(candidate), "log_len_at_find": len(self.log)}}

    def key(self, candidate):
        return candidate

    def save_state(self):
        return self.log

    def load_state(self, state):
        self.log = state

sys.exit(run(LiveReferenceStateFinder(), sys.argv[1:]))
"""
        base = subprocess.run(
            [
                sys.executable,
                "-c",
                live_reference_script,
                "--out",
                str(out),
                "--seeds",
                "0:1",
            ],
            capture_output=True,
            text=True,
        )
        assert base.returncode == 0, (
            f"base hunt for the live-reference-state test exits 0 (stderr: "
            f"{base.stderr[-500:]})"
        )
        (out / "state.json").unlink()  # simulate a kill before the save landed

        resumed = subprocess.run(
            [
                sys.executable,
                "-c",
                live_reference_script,
                "--out",
                str(out),
                "--seeds",
                "0:1",
            ],
            capture_output=True,
            text=True,
        )
        assert resumed.returncode == 0, (
            f"resume with a live-reference save_state and no state.json exits "
            f"0 (stderr: {resumed.stderr[-500:]})"
        )
        examples = [
            json.loads(line)
            for line in (out / "examples.jsonl").read_text().splitlines()
            if line
        ]
        assert len(examples) == 1 and examples[0]["log_len_at_find"] == 1, (
            "the probe's own extra propose() call didn't leak into seed 0's "
            "real log_len_at_find"
        )
