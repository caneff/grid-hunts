"""Deferred verification through the `hunt` CLI, black-box (#489)."""

import fcntl
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cli_checks import check_refusal, read_jsonl, run_cli, write_example_progress
from subprocess_env import pin_idle_load
from verified_io import read_verified

pin_idle_load()

HERE = Path(__file__).resolve().parent
TOY_FINDER = HERE / "toy_finder.py"
TOY_STATEFUL_FINDER = HERE / "toy_stateful_finder.py"


def test_exit_code_0_stderr():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        result = run_cli(
            str(TOY_FINDER), "--out", str(out), "--seeds", "0:200", "--no-verify"
        )
        assert result.returncode == 0, f"exit code 0 (stderr: {result.stderr[-500:]})"

        examples = read_jsonl(out / "examples.jsonl")

        # toy_finder.py's verifier rejects an odd shading count.
        any_odd = any(sum(ex["grid"]) % 2 != 0 for ex in examples)
        assert any_odd, (
            "with --no-verify, a candidate the verifier would reject reached "
            "examples.jsonl"
        )

        verify_result = run_cli(str(TOY_FINDER), "verify", str(out))
        assert verify_result.returncode == 0, (
            f"hunt verify exits 0 (stderr: {verify_result.stderr[-500:]})"
        )
        assert (out / "verified.jsonl").exists(), "verified.jsonl was written"

        stamp, verified = read_verified(out / "verified.jsonl")
        assert stamp == {"verified_examples": len(examples)}, (
            "verified.jsonl opens with the count of examples it verified (#517)"
        )
        assert len(verified) == len(examples), (
            "verified.jsonl has one line per examples.jsonl line"
        )

        expected_ok = [sum(ex["grid"]) % 2 == 0 for ex in examples]
        assert [v["ok"] for v in verified] == expected_ok, (
            "verified.jsonl marks each candidate the verifier would reject as rejected"
        )
        assert all(v.get("reason") for v in verified if not v["ok"]), (
            "every rejected line carries a reason"
        )
        assert all(
            v.get("record") == ex for v, ex in zip(verified, examples, strict=True)
        ), (
            "each verified.jsonl line carries its own record, not just position "
            "(#489 review S4/P1/C4)"
        )

        # Refused like a dir holding examples.jsonl: else a second hunt would leave
        # these verdicts beside a different search's examples.jsonl.
        (out / "does-not-exist").mkdir()
        (out / "does-not-exist" / "verified.jsonl").write_text('{"ok": true}\n')
        refused = run_cli(
            str(TOY_FINDER), "--out", str(out / "does-not-exist"), "--seeds", "0:5"
        )
        check_refusal(
            "a fresh --out already holding verified.jsonl refuses",
            refused,
            "already has verified.jsonl",
        )

        with (out / "examples.jsonl").open("a") as f:
            f.write('{"grid": [0, 0')
        corrupted_verify = run_cli(str(TOY_FINDER), "verify", str(out))
        assert corrupted_verify.returncode == 0, (
            f"hunt verify tolerates a half-written trailing line (stderr: "
            f"{corrupted_verify.stderr[-500:]})"
        )
        restamp, reverified = read_verified(out / "verified.jsonl")
        assert restamp == {"verified_examples": len(examples)}, (
            "the stamp counts the lines verified, not a half-written tail"
        )
        assert len(reverified) == len(examples), (
            "a half-written trailing line is dropped, not counted"
        )


def test_a_verify_that_changes_nothing_saves_no_verified_record():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        done = run_cli(TOY_FINDER, "--out", out, "--seeds", "0:20", "--no-verify")
        assert done.returncode == 0, done.stderr[-500:]
        done = run_cli(TOY_FINDER, "verify", out)
        assert done.returncode == 0, done.stderr[-500:]
        _, verdicts = read_verified(out / "verified.jsonl")
        assert verdicts, "the toy hunt found nothing"
        assert all("verified_record" not in v for v in verdicts), verdicts


def test_the_inherited_verify_hook_runs_on_a_stateful_finder():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        result = run_cli(
            str(TOY_STATEFUL_FINDER),
            "--out",
            str(out),
            "--seeds",
            "0:50",
            "--no-verify",
        )
        assert result.returncode == 0, (
            f"stateful finder --no-verify exits 0 (stderr: {result.stderr[-500:]})"
        )
        verify_result = run_cli(str(TOY_STATEFUL_FINDER), "verify", str(out))
        assert verify_result.returncode == 0, (
            "hunt verify on a finder inheriting candidate_from_record exits 0 "
            f"(stderr: {verify_result.stderr[-500:]})"
        )
        assert (out / "verified.jsonl").exists(), "verified.jsonl was written"
        inherited_examples = read_jsonl(out / "examples.jsonl")
        _, inherited_verdicts = read_verified(out / "verified.jsonl")
        assert [v["ok"] for v in inherited_verdicts] == [
            sum(ex["grid"]) % 2 == 0 for ex in inherited_examples
        ] and any(sum(ex["grid"]) % 2 for ex in inherited_examples), (
            "the inherited candidate_from_record rebuilds each candidate: every "
            "verdict matches its grid's parity, and the run has odd ones"
        )


def test_a_finder_without_candidate_from_record_refuses_verify():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        wrapped_finder_script = f"""
import sys
sys.path.insert(0, {str(HERE)!r})
from driver import run
from protocol import Verdict

class WrappedRecordFinder:
    def propose(self, rng):
        return (rng.randint(0, 1),)

    def verify(self, candidate):
        return Verdict(ok=sum(candidate) % 2 == 0)

    def record(self, candidate):
        return {{"grid": list(candidate)}}

    def key(self, candidate):
        return candidate

sys.exit(run(WrappedRecordFinder(), sys.argv[1:]))
"""
        seed_result = run_cli(
            "-c", wrapped_finder_script, "--out", str(out), "--seeds", "0:5"
        )
        assert seed_result.returncode == 0, (
            f"seeding the no-candidate_from_record fixture exits 0 (stderr: "
            f"{seed_result.stderr[-300:]})"
        )
        verify_result = run_cli("-c", wrapped_finder_script, "verify", str(out))
        check_refusal(
            "hunt verify on a finder without candidate_from_record refuses",
            verify_result,
            "needs a candidate_from_record",
        )
        assert (
            "candidate_from_record" in verify_result.stderr
            and "Traceback" not in verify_result.stderr
        ), "the refusal names candidate_from_record, not a raw traceback"


def test_a_mid_file_verify_failure_still_refuses():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        out.mkdir()
        (out / "examples.jsonl").write_text(
            "\n".join(
                [
                    json.dumps({"grid": [0, 0, 0, 0], "__dedupe_key__": [0, 0, 0, 0]}),
                    json.dumps({"grid": [1, 1, 1, 1], "__dedupe_key__": [1, 1, 1, 1]}),
                    json.dumps({"broken": True}),
                ]
            )
            + "\n"
        )
        # Each example is confirmed by a progress event, as a hunt writes them: a
        # directory without progress.jsonl is refused before any record verifies.
        write_example_progress(out, 3)
        verify_result = run_cli(str(TOY_FINDER), "verify", str(out))
        check_refusal(
            "a mid-file verify failure still refuses",
            verify_result,
            "raised (KeyError: 'grid')",
        )
        assert not (out / "verified.jsonl").exists(), (
            "verified.jsonl was not published for a failed run that had "
            "nothing to preserve -- a failure publishes only on complete "
            "success (#527)"
        )


def test_a_failed_retry_keeps_a_complete_verified_jsonl():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        result = run_cli(
            str(TOY_FINDER), "--out", str(out), "--seeds", "0:20", "--no-verify"
        )
        assert result.returncode == 0, (
            f"seeding for the retry-after-success test exits 0 (stderr: "
            f"{result.stderr[-300:]})"
        )

        first_verify = run_cli(str(TOY_FINDER), "verify", str(out))
        assert first_verify.returncode == 0, (
            f"first (complete) verify exits 0 (stderr: {first_verify.stderr[-500:]})"
        )
        complete_verified_bytes = (out / "verified.jsonl").read_bytes()
        complete_verified_inode = (out / "verified.jsonl").stat().st_ino

        with (out / "examples.jsonl").open("a") as f:
            f.write(json.dumps({"broken": True}) + "\n")
        with (out / "progress.jsonl").open("a") as f:
            f.write(
                json.dumps({"event": "seed_done", "seed": 99, "outcome": "example"})
                + "\n"
            )

        retry_verify = run_cli(str(TOY_FINDER), "verify", str(out))
        check_refusal(
            "a retry that fails on the new record refuses",
            retry_verify,
            "raised (KeyError: 'grid')",
        )
        assert (out / "verified.jsonl").read_bytes() == complete_verified_bytes, (
            "the previously complete verified.jsonl is byte-for-byte unchanged"
        )
        assert (out / "verified.jsonl").stat().st_ino == complete_verified_inode, (
            "the file itself was never replaced (same inode), not just "
            "coincidentally rewritten with matching bytes"
        )


def test_verify_refuses_a_locked_hunt():
    with tempfile.TemporaryDirectory() as tmp:
        # verify must not read examples.jsonl while a hunt holds out/.lock: it could
        # publish a verified.jsonl missing what the hunt appends after the read.
        # Holding the lock file ourselves simulates a hunt.
        out = Path(tmp) / "hunt-out"
        result = run_cli(str(TOY_FINDER), "--out", str(out), "--seeds", "0:5")
        assert result.returncode == 0, (
            f"seeding for the lock test exits 0 (stderr: {result.stderr[-300:]})"
        )

        lock_fd = os.open(out / ".lock", os.O_CREAT | os.O_RDWR)
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            blocked = run_cli(str(TOY_FINDER), "verify", str(out))
            check_refusal(
                "hunt verify refuses while out/.lock is held", blocked, "is locked"
            )
            assert not (out / "verified.jsonl").exists(), (
                "no verified.jsonl was written while locked out"
            )
        finally:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)

        unblocked = run_cli(str(TOY_FINDER), "verify", str(out))
        assert unblocked.returncode == 0, (
            f"hunt verify succeeds once the lock is released (stderr: "
            f"{unblocked.stderr[-300:]})"
        )


def test_hunt_on_a_missing_dir_refuses():
    for subcommand, finder_script in (
        ("verify", TOY_FINDER),
        ("render", HERE / "toy_render_finder.py"),
        ("links", HERE / "toy_summary_finder.py"),
    ):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "no-such-dir"
            result = run_cli(str(finder_script), subcommand, str(missing))
            check_refusal(
                f"hunt {subcommand} on a missing DIR refuses",
                result,
                "not an existing directory",
            )
            assert not missing.exists(), (
                f"hunt {subcommand} on a missing DIR leaves no directory behind"
            )
