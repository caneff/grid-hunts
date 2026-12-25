"""Box-safe defaults for the hunt CLI: `--workers` and the load gate (#488)."""

import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cli_checks import check_refusal, read_jsonl, run_cli

HERE = Path(__file__).resolve().parent

WORKERS_FINDER = f"""
import sys
sys.path.insert(0, {str(HERE)!r})
from driver import run
from protocol import Verdict

class WorkersFinder:
    def propose(self, rng):
        return (0,)

    def verify(self, candidate):
        return Verdict(ok=True)

    def record(self, candidate):
        return {{"workers": self.workers}}

    def key(self, candidate):
        return candidate

sys.exit(run(WorkersFinder(), sys.argv[1:]))
"""


@pytest.fixture(scope="module")
def workers_hunt(tmp_path_factory):
    script = tmp_path_factory.mktemp("workers") / "workers_finder.py"
    script.write_text(WORKERS_FINDER)

    def hunt(out, extra_args, env=None):
        return run_cli(script, "--out", out, "--seeds", "0:1", *extra_args, env=env)

    return hunt


def test_the_finder_receives_the_workers_asked_for(workers_hunt):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        result = workers_hunt(out, [])
        assert result.returncode == 0, (
            f"no --workers exits 0 (stderr: {result.stderr[-500:]})"
        )
        examples = read_jsonl(out / "examples.jsonl")
        assert examples[0]["workers"] == 3, "without --workers, the finder receives 3"

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        result = workers_hunt(out, ["--workers", "8"])
        assert result.returncode == 0, (
            f"--workers 8 exits 0 (stderr: {result.stderr[-500:]})"
        )
        examples = read_jsonl(out / "examples.jsonl")
        assert examples[0]["workers"] == 8, "--workers 8 passes 8 to the finder"


def test_load_above_24_refuses_unless_forced(workers_hunt):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        result = workers_hunt(out, [], env={"HUNT_FAKE_LOAD1": "25"})
        check_refusal("load 25 refuses", result, "is above 24")
        assert not (out / "progress.jsonl").exists(), (
            "load 25 refuses before any seed runs"
        )

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        result = workers_hunt(out, ["--force-load"], env={"HUNT_FAKE_LOAD1": "25"})
        assert result.returncode == 0, (
            f"load 25 with --force-load exits 0 (stderr: {result.stderr[-500:]})"
        )
        assert (out / "progress.jsonl").exists(), (
            "load 25 with --force-load runs the seed"
        )

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        result = workers_hunt(out, [], env={"HUNT_FAKE_LOAD1": "24"})
        assert result.returncode == 0, (
            f"load exactly 24 runs (stderr: {result.stderr[-500:]})"
        )


def test_force_load_is_no_argv_mismatch_on_resume(workers_hunt):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        first = workers_hunt(out, [])
        assert first.returncode == 0, (
            f"base hunt exits 0 (stderr: {first.stderr[-500:]})"
        )
        resumed = workers_hunt(out, ["--force-load"])
        assert resumed.returncode == 0, (
            f"resuming with --force-load added is not an argv mismatch "
            f"(stderr: {resumed.stderr[-500:]})"
        )


def test_an_empty_fake_load_is_no_override(workers_hunt):
    with tempfile.TemporaryDirectory() as tmp:
        # An exported-but-empty HUNT_FAKE_LOAD1 (`export HUNT_FAKE_LOAD1=$X`, X unset)
        # is no override. It falls through to the real box load, so compare against a
        # run with the var unset (`None` deletes the key), not a fixed exit code.
        out = Path(tmp) / "hunt-out"
        result = workers_hunt(out, [], env={"HUNT_FAKE_LOAD1": ""})
        ref_out = Path(tmp) / "hunt-out-unset"
        reference = workers_hunt(ref_out, [], env={"HUNT_FAKE_LOAD1": None})
        assert "Traceback" not in result.stderr, (
            f"empty HUNT_FAKE_LOAD1 does not crash (stderr: {result.stderr[-500:]})"
        )
        assert "is not a valid load" not in result.stderr, (
            "empty HUNT_FAKE_LOAD1 is not read as a malformed number "
            f"(stderr: {result.stderr[-500:]})"
        )
        assert result.returncode == reference.returncode, (
            "empty HUNT_FAKE_LOAD1 behaves exactly like no override at all "
            f"(exit {result.returncode} vs {reference.returncode})"
        )


def test_a_bad_fake_load_is_refused(workers_hunt):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        result = workers_hunt(out, [], env={"HUNT_FAKE_LOAD1": "not-a-number"})
        check_refusal(
            "non-numeric HUNT_FAKE_LOAD1 refuses cleanly", result, "is not a valid load"
        )
        assert "Traceback" not in result.stderr, "and prints no traceback"

    with tempfile.TemporaryDirectory() as tmp:
        # `nan` parses as a float and `nan > LOAD_LIMIT` is False, so a naive
        # comparison starts the hunt whatever the real load. A negative override must
        # not pass either.
        out = Path(tmp) / "hunt-out"
        result = workers_hunt(out, [], env={"HUNT_FAKE_LOAD1": "nan"})
        check_refusal(
            "HUNT_FAKE_LOAD1=nan refuses instead of bypassing the gate",
            result,
            "'nan' is not a valid load",
        )

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        result = workers_hunt(out, [], env={"HUNT_FAKE_LOAD1": "-1"})
        check_refusal("HUNT_FAKE_LOAD1=-1 refuses", result, "'-1' is not a valid load")


def test_fewer_than_one_worker_is_refused(workers_hunt):
    with tempfile.TemporaryDirectory() as tmp:
        # --workers 0 would hand a CP-SAT finder "pick automatically": the
        # whole box.
        out = Path(tmp) / "hunt-out"
        result = workers_hunt(out, ["--workers", "0"])
        check_refusal(
            "--workers 0 refuses", result, "--workers must be at least 1, got 0"
        )

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        result = workers_hunt(out, ["--workers", "-1"])
        check_refusal(
            "--workers -1 refuses", result, "--workers must be at least 1, got -1"
        )
