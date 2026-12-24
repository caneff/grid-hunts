"""Hunt resume after a kill, black-box on the `hunt` CLI (#487).

Runs the toy finders in this directory as subprocesses and checks only what
a caller of the hunt CLI can see: exit code, stderr, and the output files.
The tests that call `driver.run()` in-process say why in their own comment.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cli_checks import check_refusal, read_jsonl, run_cli
from dedupe import D4, canonical_key
from subprocess_env import pin_idle_load, success_env
from toy_render_finder import ToyRenderFinder
from toy_stateful_finder import StatefulToyFinder
from toy_tiny_key_finder import TinyKeyFinder

pin_idle_load()

HERE = Path(__file__).resolve().parent
SLOW_FINDER = HERE / "toy_slow_finder.py"
STATEFUL_FINDER = HERE / "toy_stateful_finder.py"
TINY_KEY_FINDER = HERE / "toy_tiny_key_finder.py"
TOY_FINDER = HERE / "toy_finder.py"
START_STATE = {"seed": None, "state": {"seeds_seen": 0}}  # a fresh stateful hunt's


def seeded_hunt(finder, out, seeds):
    # One `--seeds=<value>` token, so a negative range like "-3:-2" cannot
    # read as an option (#516). The two-token form has its own test below.
    return run_cli(finder, "--out", out, f"--seeds={seeds}")


def run_verify(finder, out):
    return run_cli(finder, "verify", out)


def kill_partway(finder, out, seeds, min_seed_done_events=3, extra_args=()):
    """SIGKILL `finder` on `seeds` once progress.jsonl has grown; returns when
    it has exited. The finder must sleep per seed (toy_slow_finder.py) or the
    hunt can finish before the kill lands."""
    proc = subprocess.Popen(
        [
            sys.executable,
            str(finder),
            "--out",
            str(out),
            f"--seeds={seeds}",
            *extra_args,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=success_env(),
    )
    progress_path = out / "progress.jsonl"
    deadline = time.time() + 10
    while time.time() < deadline:
        if (
            progress_path.exists()
            and len(read_jsonl(progress_path, missing_ok=True)) >= min_seed_done_events
        ):
            break
        if proc.poll() is not None:
            break
        time.sleep(0.005)
    proc.kill()
    proc.wait(timeout=10)
    return proc


def test_reference_hunt_exits_0_stderr():
    with tempfile.TemporaryDirectory() as tmp:
        ref = Path(tmp) / "ref"
        ref_result = seeded_hunt(TOY_FINDER, ref, "0:60")
        assert ref_result.returncode == 0, (
            f"reference hunt exits 0 (stderr: {ref_result.stderr[-300:]})"
        )
        ref_examples = read_jsonl(ref / "examples.jsonl")
        ref_summary = json.loads((ref / "summary.json").read_text())

        out = Path(tmp) / "killed"
        kill_partway(SLOW_FINDER, out, "0:60")
        progress_before = read_jsonl(out / "progress.jsonl")
        assert 0 < len(progress_before) < 60, (
            "the kill left a genuine partial hunt (some seeds done, not all)"
        )

        resumed = seeded_hunt(SLOW_FINDER, out, "0:60")
        assert resumed.returncode == 0, (
            f"resume after a kill exits 0 (stderr: {resumed.stderr[-300:]})"
        )

        progress_after = read_jsonl(out / "progress.jsonl")
        seeds_seen = [
            e["seed"] for e in progress_after if e.get("event") == "seed_done"
        ]
        assert sorted(seeds_seen) == list(range(60)), (
            "exactly one seed_done event per seed, no seed runs twice"
        )

        resumed_examples = read_jsonl(out / "examples.jsonl")
        resumed_keys = [canonical_key(tuple(e["grid"]), D4) for e in resumed_examples]
        assert len(resumed_keys) == len(set(resumed_keys)), (
            "no duplicate example after resume"
        )
        ref_keys = {canonical_key(tuple(e["grid"]), D4) for e in ref_examples}
        assert set(resumed_keys) == ref_keys, (
            "resume finds the same examples as an uninterrupted hunt over the same range"
        )

        resumed_summary = json.loads((out / "summary.json").read_text())
        assert resumed_summary == ref_summary, (
            "summary.json after resume matches the uninterrupted reference"
        )


def test_the_kill_left_a_genuine_partial_stateful_hunt():
    with tempfile.TemporaryDirectory() as tmp:
        # seeds_seen is a counter this finder can only get right by continuing
        # from a saved value, not by restarting at zero.
        out = Path(tmp) / "stateful"
        kill_partway(STATEFUL_FINDER, out, "0:40")
        progress_before = read_jsonl(out / "progress.jsonl")
        assert 0 < len(progress_before) < 40, (
            "the kill left a genuine partial stateful hunt"
        )
        state_before = json.loads((out / "state.json").read_text())
        # save_state runs after progress.jsonl's write, not atomically with it: a kill
        # between the two leaves state.json one seed behind, so allow a gap of one.
        assert (
            0 <= len(progress_before) - state_before["state"].get("seeds_seen", -1) <= 1
        ), "state.json was written before the kill, within one seed of progress.jsonl"

        resumed = seeded_hunt(STATEFUL_FINDER, out, "0:40")
        assert resumed.returncode == 0, (
            f"resume of a stateful hunt exits 0 (stderr: {resumed.stderr[-300:]})"
        )
        state_after = json.loads((out / "state.json").read_text())
        assert state_after["state"].get("seeds_seen") == 40, (
            "state.json's counter reflects every seed, proving load_state picked up the saved value"
        )
        assert state_after.get("seed") == 39, (
            "state.json records which seed it reflects, ending at the last one"
        )
        progress_after = read_jsonl(out / "progress.jsonl")
        seeds_seen = [
            e["seed"] for e in progress_after if e.get("event") == "seed_done"
        ]
        assert sorted(seeds_seen) == list(range(40)), (
            "stateful resume: exactly one seed_done event per seed"
        )


def test_a_stateful_hunt_writes_state_json_before_its_first_seed():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "no-seeds"
        result = seeded_hunt(STATEFUL_FINDER, out, "0:0")
        assert result.returncode == 0, f"an empty seed range exits 0 ({result.stderr})"
        assert (out / "state.json").exists(), "state.json exists before any seed"
        assert json.loads((out / "state.json").read_text()) == START_STATE, (
            "state.json holds the start state with no seed done"
        )


def _kill_after_the_first_event(out):
    """The directory a kill leaves between a stateful hunt's first event and
    its first state save: one event, state.json as the hunt began it."""
    progress = read_jsonl(out / "progress.jsonl")[:1]
    kept = 1 if progress[0]["outcome"] == "example" else 0
    examples = read_jsonl(out / "examples.jsonl")[:kept]
    (out / "progress.jsonl").write_text("".join(json.dumps(e) + "\n" for e in progress))
    (out / "examples.jsonl").write_text("".join(json.dumps(e) + "\n" for e in examples))
    (out / "state.json").write_text(json.dumps(START_STATE))


def test_a_hunt_killed_before_its_first_state_save_reads_the_same_everywhere():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "killed"
        assert seeded_hunt(STATEFUL_FINDER, out, "0:3").returncode == 0
        _kill_after_the_first_event(out)

        verified = run_verify(STATEFUL_FINDER, out)
        assert verified.returncode == 0, f"verify exits 0 ({verified.stderr})"
        stamp = read_jsonl(out / "verified.jsonl")[0]
        assert stamp == {"verified_examples": 0}, "verify sees no example"
        summary = run_cli(STATEFUL_FINDER, "summary", out)
        assert summary.returncode == 0, f"summary exits 0 ({summary.stderr})"

        resumed = seeded_hunt(STATEFUL_FINDER, out, "0:3")
        assert resumed.returncode == 0, f"the resume exits 0 ({resumed.stderr})"
        seeds = [e["seed"] for e in read_jsonl(out / "progress.jsonl")]
        assert seeds == [0, 1, 2], "the resume reran seed 0, the event the readers drop"
        assert json.loads((out / "state.json").read_text())["state"] == {
            "seeds_seen": 3
        }, "the state counts each seed once"


def test_a_hunt_dir_from_before_state_json_was_written_at_the_start_reruns_its_events():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "old"
        assert seeded_hunt(STATEFUL_FINDER, out, "0:3").returncode == 0
        _kill_after_the_first_event(out)
        (out / "state.json").unlink()

        assert seeded_hunt(STATEFUL_FINDER, out, "0:3").returncode == 0
        assert [e["seed"] for e in read_jsonl(out / "progress.jsonl")] == [0, 1, 2]
        assert json.loads((out / "state.json").read_text())["state"] == {
            "seeds_seen": 3
        }, "the state counts every seed, the one the kill left included"


def test_a_stateless_finders_leftover_state_json_trims_once_then_goes():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "leftover"
        assert seeded_hunt(TOY_FINDER, out, "0:3").returncode == 0
        (out / "state.json").write_text(json.dumps({"seed": 0, "state": None}))

        assert run_verify(TOY_FINDER, out).returncode == 0
        assert read_jsonl(out / "verified.jsonl")[0] == {"verified_examples": 1}, (
            "the readers keep only what state.json's seed reaches"
        )
        resumed = seeded_hunt(TOY_FINDER, out, "0:3")
        assert resumed.returncode == 0, f"the resume exits 0 ({resumed.stderr})"
        assert sorted(e["seed"] for e in read_jsonl(out / "progress.jsonl")) == [
            0,
            1,
            2,
        ], "each seed is done once after the resume"
        assert not (out / "state.json").exists(), "the leftover is gone"
        assert run_verify(TOY_FINDER, out).returncode == 0
        done = json.loads((out / "summary.json").read_text())["examples"]
        assert read_jsonl(out / "verified.jsonl")[0] == {"verified_examples": done}, (
            "after the resume the readers see every example the resume counted"
        )


def test_base_stateful_hunt_exits_0_stderr():
    with tempfile.TemporaryDirectory() as tmp:
        # A kill between a seed's progress.jsonl event and its state.json save leaves
        # the seed done with its state lost. Simulated by hand: progress.jsonl
        # confirms one more seed than state.json reflects.
        out = Path(tmp) / "state-behind"
        result = seeded_hunt(STATEFUL_FINDER, out, "0:10")
        assert result.returncode == 0, (
            f"base stateful hunt exits 0 (stderr: {result.stderr[-300:]})"
        )
        state_path = out / "state.json"
        real_state = json.loads(state_path.read_text())
        assert real_state.get("seed") == 9, (
            "the base hunt's state.json reflects the last seed"
        )
        state_path.write_text(json.dumps({"seed": 8, "state": {"seeds_seen": 9}}))

        # Mark seed 9's progress event: a rerun writes a fresh event without the
        # mark, a resume that skips seed 9 leaves it (the seed numbers are the same
        # either way).
        marked = [
            {**e, "stale_mark": True} if e.get("seed") == 9 else e
            for e in read_jsonl(out / "progress.jsonl")
        ]
        (out / "progress.jsonl").write_text(
            "".join(json.dumps(e) + "\n" for e in marked)
        )

        rerun = seeded_hunt(STATEFUL_FINDER, out, "0:10")
        assert rerun.returncode == 0, (
            f"resume after a state/progress gap exits 0 (stderr: {rerun.stderr[-300:]})"
        )
        final_progress = read_jsonl(out / "progress.jsonl")
        seeds_seen = [
            e["seed"] for e in final_progress if e.get("event") == "seed_done"
        ]
        assert sorted(seeds_seen) == list(range(10)) and not any(
            e.get("stale_mark") for e in final_progress
        ), "the seed state.json hadn't caught up to reruns exactly once, not zero times"
        final_state = json.loads(state_path.read_text())
        assert (
            final_state.get("seed") == 9
            and final_state["state"].get("seeds_seen") == 10
        ), "state.json ends caught up to the last seed again"


def test_base_negative_seed_stateful_hunt_exits_0_stderr():
    with tempfile.TemporaryDirectory() as tmp:
        # Putting back the state.json a fresh hunt starts with (no seed done)
        # simulates a kill between seed -3's progress event and its state save.
        # The event survives either way, so the witness is whether state.json
        # comes back with seed -3.
        out = Path(tmp) / "negative-seed-no-state"
        result = seeded_hunt(STATEFUL_FINDER, out, "-3:-2")
        assert result.returncode == 0, (
            f"base negative-seed stateful hunt exits 0 (stderr: {result.stderr[-300:]})"
        )
        state_path = out / "state.json"
        real_state = json.loads(state_path.read_text())
        assert real_state.get("seed") == -3, (
            "the base hunt's state.json reflects the negative seed"
        )
        state_path.write_text(json.dumps(START_STATE))

        rerun = seeded_hunt(STATEFUL_FINDER, out, "-3:-2")
        assert rerun.returncode == 0, (
            f"resume after a negative-seed state gap exits 0 (stderr: {rerun.stderr[-300:]})"
        )
        assert state_path.exists(), (
            "state.json exists again after resume, proving seed -3 actually reran "
            "instead of staying done on the absent-state sentinel collision"
        )
        if state_path.exists():
            final_state = json.loads(state_path.read_text())
            assert (
                final_state.get("seed") == -3
                and final_state["state"].get("seeds_seen") == 1
            ), "state.json reflects the negative seed again"
            final_progress = read_jsonl(out / "progress.jsonl")
            seeds_seen = [
                e["seed"] for e in final_progress if e.get("event") == "seed_done"
            ]
            assert seeds_seen == [-3], (
                "exactly one seed_done event for the negative seed after resume"
            )


def test_seeds_and_a_negative_range_as_two_argv_tokens_exits_0():
    with tempfile.TemporaryDirectory() as tmp:
        # The CLI accepts a negative --seeds range as two argv tokens, the form
        # a user types by hand; argparse alone takes it only on Python 3.14+,
        # so this needs `_merge_seeds_token`.
        out = Path(tmp) / "two-token-negative-seeds"
        result = subprocess.run(
            [sys.executable, str(TOY_FINDER), "--out", str(out), "--seeds", "-3:-1"],
            capture_output=True,
            text=True,
            env=success_env(),
        )
        assert result.returncode == 0, (
            f"--seeds and a negative range as two argv tokens exits 0 "
            f"(stderr: {result.stderr[-300:]})"
        )
        progress = read_jsonl(out / "progress.jsonl")
        seeds_seen = [e["seed"] for e in progress if e.get("event") == "seed_done"]
        assert sorted(seeds_seen) == [-3, -2], "both negative seeds ran"


def test_the_kill_left_a_genuine_partial_tiny_key_hunt():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "tiny-key"
        kill_partway(TINY_KEY_FINDER, out, "0:50")
        progress_before = read_jsonl(out / "progress.jsonl")
        assert 0 < len(progress_before) < 50, (
            "the kill left a genuine partial tiny-key hunt"
        )
        assert any(e.get("outcome") == "duplicate" for e in progress_before), (
            "collisions were already happening before the kill (key space of 2 over several seeds)"
        )

        resumed = seeded_hunt(TINY_KEY_FINDER, out, "0:50")
        assert resumed.returncode == 0, (
            f"resume of a tiny-key hunt exits 0 (stderr: {resumed.stderr[-300:]})"
        )
        examples = read_jsonl(out / "examples.jsonl")
        assert {tuple(e["grid"]) for e in examples} == {(0,), (1,)} and len(
            examples
        ) == 2, (
            "dedupe was really rebuilt from the durable log: exactly the 2 possible keys ever appear, not one per resume"
        )
        progress_after = read_jsonl(out / "progress.jsonl")
        seeds_seen = [
            e["seed"] for e in progress_after if e.get("event") == "seed_done"
        ]
        assert sorted(seeds_seen) == list(range(50)), (
            "tiny-key resume: exactly one seed_done event per seed"
        )


def test_base_hunt_for_the_bad_middle_test_exits_0():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "bad-middle"
        assert seeded_hunt(TOY_FINDER, out, "0:30").returncode == 0, (
            "base hunt for the bad-middle test exits 0"
        )
        examples_path = out / "examples.jsonl"
        kept = examples_path.read_text().splitlines()
        examples_path.write_text("\n".join([kept[0], "{not json", *kept[1:]]) + "\n")
        before = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
        rerun = seeded_hunt(TOY_FINDER, out, "0:30")
        check_refusal(
            "a bad middle line refuses the resume, naming the file and line",
            rerun,
            "examples.jsonl line 2",
        )
        assert before == {
            p.name: p.read_bytes() for p in out.iterdir() if p.is_file()
        }, "a refused resume changes no file"


def test_base_hunt_for_corruption_test_exits_0_stderr():
    with tempfile.TemporaryDirectory() as tmp:
        # A half-written trailing line in examples.jsonl, corrupted by hand, while
        # progress.jsonl still confirms the seed: the seed must rerun and rewrite the
        # example, not leave summary.json counting a line that is gone.
        out = Path(tmp) / "corrupted"
        result = seeded_hunt(TOY_FINDER, out, "0:100")
        assert result.returncode == 0, (
            f"base hunt for corruption test exits 0 (stderr: {result.stderr[-300:]})"
        )

        examples_path = out / "examples.jsonl"
        examples_text = examples_path.read_text()
        last_line = examples_text.splitlines()[-1]
        examples_path.write_text(examples_text[: -(len(last_line) // 2)])

        rerun = seeded_hunt(TOY_FINDER, out, "0:100")
        assert rerun.returncode == 0, (
            f"resume after a half-written trailing example line exits 0 (stderr: {rerun.stderr[-300:]})"
        )

        final_progress = read_jsonl(out / "progress.jsonl")
        seeds_seen = [
            e["seed"] for e in final_progress if e.get("event") == "seed_done"
        ]
        assert sorted(seeds_seen) == list(range(100)), (
            "a half-written trailing line doesn't break resume: every seed still runs exactly once"
        )
        final_examples = read_jsonl(out / "examples.jsonl")
        final_keys = [canonical_key(tuple(e["grid"]), D4) for e in final_examples]
        assert len(final_keys) == len(set(final_keys)), (
            "no duplicate example after resuming past a half-written line"
        )
        final_summary = json.loads((out / "summary.json").read_text())
        assert final_summary.get("examples") == len(final_examples), (
            "summary.json's example count matches examples.jsonl's actual line count after reconciliation"
        )


def test_base_hunt_for_orphan_example_test_exits_0_stderr():
    with tempfile.TemporaryDirectory() as tmp:
        # The other direction: an example fully written, the kill before its
        # progress.jsonl event -- simulated by dropping progress.jsonl's last event.
        # One seed of the tiny-key finder, whose outcome is always "example"; the toy
        # finder's last seed is one only half the time, which would make this flaky.
        out = Path(tmp) / "orphan"
        result = seeded_hunt(TINY_KEY_FINDER, out, "0:1")
        assert result.returncode == 0, (
            f"base hunt for orphan-example test exits 0 (stderr: {result.stderr[-300:]})"
        )
        base_progress = read_jsonl(out / "progress.jsonl")
        assert (
            len(base_progress) == 1 and base_progress[0].get("outcome") == "example"
        ), "the one seed's outcome is deterministically 'example'"

        progress_path = out / "progress.jsonl"
        progress_path.write_text("")

        rerun = seeded_hunt(TINY_KEY_FINDER, out, "0:1")
        assert rerun.returncode == 0, (
            f"resume after an orphaned example line exits 0 (stderr: {rerun.stderr[-300:]})"
        )

        final_progress = read_jsonl(out / "progress.jsonl")
        seeds_seen = [
            e["seed"] for e in final_progress if e.get("event") == "seed_done"
        ]
        assert seeds_seen == [0], (
            "an orphaned example's seed reruns exactly once, not zero or twice"
        )
        final_examples = read_jsonl(out / "examples.jsonl")
        assert len(final_examples) == 1, (
            "no duplicate example after resolving an orphaned example"
        )
        final_summary = json.loads((out / "summary.json").read_text())
        assert final_summary.get("examples") == len(final_examples) == 1, (
            "summary.json's example count matches examples.jsonl's actual line count for an orphan too"
        )


def test_base_hunt_for_stray_renders_test_exits_0():
    with tempfile.TemporaryDirectory() as tmp:
        import driver as driver_module

        out = Path(tmp) / "stray-renders"
        argv = ["--out", str(out), "--seeds=0:2"]
        code = driver_module.run(TinyKeyFinder(), argv)
        assert code == 0, "base hunt for stray-renders test exits 0"
        assert not (out / "renders").exists(), "a render-less hunt writes no renders/"

        (out / "renders").mkdir()
        strays = {"0.png": b"stale", "9.png": b"orphan", "7.tmp-1.png": b"temp"}
        for name, data in strays.items():
            (out / "renders" / name).write_bytes(data)
        progress_lines = (out / "progress.jsonl").read_text().splitlines(keepends=True)
        (out / "progress.jsonl").write_text(progress_lines[0])

        code = driver_module.run(TinyKeyFinder(), argv)
        assert code == 0, "resume over stray pictures exits 0"
        assert {
            p.name: p.read_bytes() for p in (out / "renders").iterdir()
        } == strays, "the resume leaves every stray picture untouched and adds none"


def test_base_hunt_for_the_render_finder_resume_test_exits_0():
    with tempfile.TemporaryDirectory() as tmp:
        import driver as driver_module

        out = Path(tmp) / "render-finder-resume"
        argv = ["--out", str(out), "--seeds=0:6"]
        code = driver_module.run(ToyRenderFinder(), argv)
        assert code == 0, "base hunt for the render-finder resume test exits 0"
        assert not (out / "renders").exists(), (
            "a hunt of a finder with render still writes no renders/"
        )

        (out / "renders").mkdir()
        pictures = {"0.png": b"drawn", "3.png": b"drawn too"}
        for name, data in pictures.items():
            (out / "renders" / name).write_bytes(data)
        progress_lines = (out / "progress.jsonl").read_text().splitlines(keepends=True)
        (out / "progress.jsonl").write_text(progress_lines[0])

        code = driver_module.run(ToyRenderFinder(), argv)
        assert code == 0, "resume of a finder with render exits 0"
        assert {
            p.name: p.read_bytes() for p in (out / "renders").iterdir()
        } == pictures, (
            "the resume leaves a render finder's pictures untouched and adds none"
        )


def test_base_hunt_for_argv_mismatch_test_exits_0_stderr():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "mismatch"
        result = seeded_hunt(TOY_FINDER, out, "0:30")
        assert result.returncode == 0, (
            f"base hunt for argv-mismatch test exits 0 (stderr: {result.stderr[-300:]})"
        )

        before = sorted(p.name for p in out.iterdir())
        before_contents = {name: (out / name).read_bytes() for name in before}

        rerun = seeded_hunt(TOY_FINDER, out, "0:99")
        check_refusal("a differing argv (seeds) refuses", rerun, "argv differs")

        after = sorted(p.name for p in out.iterdir())
        after_contents = {name: (out / name).read_bytes() for name in after}
        assert before == after and before_contents == after_contents, (
            "a differing argv writes nothing -- not one new file, not one changed byte"
        )


def test_no_lock_exists_before_the_refused_rerun():
    with tempfile.TemporaryDirectory() as tmp:
        # The fresh-or-resumed check runs inside the lock, so a refusal creates
        # .lock (harmless) but writes no hunt data.
        out = Path(tmp) / "mismatch-lock-ok"
        out.mkdir()
        (out / "run.json").write_text(
            json.dumps({"argv": ["--out", str(out), "--seeds", "0:30"], "git_sha": "x"})
        )
        assert not (out / ".lock").exists(), "no .lock exists before the refused rerun"

        rerun = seeded_hunt(TOY_FINDER, out, "0:99")
        check_refusal(
            "a differing argv against a hand-written run.json refuses",
            rerun,
            "argv differs",
        )
        assert {p.name for p in out.iterdir()} <= {"run.json", ".lock"} and (
            out / "run.json"
        ).read_text() == json.dumps(
            {"argv": ["--out", str(out), "--seeds", "0:30"], "git_sha": "x"}
        ), (
            ".lock may now exist (locking runs before the argv check), "
            "but run.json itself is untouched and no hunt-data file appears"
        )


def test_thread_b_s_call_returned():
    with tempfile.TemporaryDirectory() as tmp:
        # The second hunt reads "no run.json" before the first starts but reaches
        # its lock only after the first has finished. A real race cannot land in
        # that window, so driver.run() runs in two threads: B pauses inside a
        # patched fcntl.flock until A finishes a whole hunt.
        import threading
        from unittest import mock

        sys.path.insert(0, str(HERE))
        import driver as driver_module
        from toy_finder import ToyFinder

        out = Path(tmp) / "toctou"
        out.mkdir()
        argv = ["--out", str(out), "--seeds", "0:30"]

        b_ready = threading.Event()
        release_b = threading.Event()
        import hunt_files

        real_flock = hunt_files.fcntl.flock

        def _patched_flock(fd, op):
            if threading.current_thread().name == "hunt-B":
                b_ready.set()
                release_b.wait(timeout=10)
            return real_flock(fd, op)

        hunt_files.fcntl.flock = _patched_flock
        b_result = {}
        try:
            with mock.patch.dict(os.environ, {"HUNT_FAKE_LOAD1": "0"}):
                b_thread = threading.Thread(
                    target=lambda: b_result.__setitem__(
                        "code", driver_module.run(ToyFinder(), argv)
                    ),
                    name="hunt-B",
                )
                b_thread.start()
                assert b_ready.wait(timeout=10), "thread B reached its lock acquisition"

                a_code = driver_module.run(ToyFinder(), argv)
                assert a_code == 0, (
                    "thread A's hunt (run first, in the main thread) exits 0"
                )
                a_progress = read_jsonl(out / "progress.jsonl")
                assert len(a_progress) == 30, (
                    "thread A ran the full range before B's lock was released"
                )

                release_b.set()
                b_thread.join(timeout=15)
        finally:
            hunt_files.fcntl.flock = real_flock

        assert "code" in b_result, "thread B's call returned"
        final_progress = read_jsonl(out / "progress.jsonl")
        seeds_seen = [
            e["seed"] for e in final_progress if e.get("event") == "seed_done"
        ]
        assert sorted(seeds_seen) == list(range(30)), (
            "B's stale 'no run.json yet' belief doesn't overwrite A's completed hunt: "
            "still exactly one seed_done per seed"
        )
        final_summary = json.loads((out / "summary.json").read_text())
        assert final_summary.get("seeds_done") == 30, (
            "summary.json still matches a single, uninterrupted 0:30 hunt"
        )


def test_base_hunt_for_sha_mismatch_test_exits_0_stderr():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "sha-mismatch"
        result = seeded_hunt(TOY_FINDER, out, "0:30")
        assert result.returncode == 0, (
            f"base hunt for sha-mismatch test exits 0 (stderr: {result.stderr[-300:]})"
        )

        run_info = json.loads((out / "run.json").read_text())
        run_info["git_sha"] = "0" * 40
        (out / "run.json").write_text(json.dumps(run_info))

        rerun = seeded_hunt(TOY_FINDER, out, "0:30")
        assert rerun.returncode == 0, (
            f"a differing git sha proceeds (exit 0, stderr: {rerun.stderr[-300:]})"
        )
        assert "warning -- git sha differs from the recorded run" in rerun.stderr, (
            "a differing git sha prints the sha warning"
        )


def test_the_kill_left_a_genuine_partial_hunt():
    for base_no_verify, resume_no_verify, label in (
        (True, False, "no-verify-then-verify"),
        (False, True, "verify-then-no-verify"),
    ):
        with tempfile.TemporaryDirectory() as tmp:
            # #527: a resume that flips --no-verify would mix verified and unverified
            # candidates. A killed, partial hunt is needed: a completed one has no
            # un-done seed for a wrong resume to touch.
            out = Path(tmp) / label
            base_extra = ("--no-verify",) if base_no_verify else ()
            kill_partway(SLOW_FINDER, out, "0:60", extra_args=base_extra)
            progress_before = read_jsonl(out / "progress.jsonl")
            assert 0 < len(progress_before) < 60, (
                f"the kill left a genuine partial {label} hunt"
            )

            before = sorted(p.name for p in out.iterdir())
            before_contents = {name: (out / name).read_bytes() for name in before}

            resume_extra = ["--no-verify"] if resume_no_verify else []
            resumed = subprocess.run(
                [
                    sys.executable,
                    str(SLOW_FINDER),
                    "--out",
                    str(out),
                    "--seeds=0:60",
                    *resume_extra,
                ],
                capture_output=True,
                text=True,
                env=success_env(),
            )
            check_refusal(
                f"resuming a mode-changing {label} hunt refuses",
                resumed,
                "argv differs",
            )
            after = sorted(p.name for p in out.iterdir())
            after_contents = {name: (out / name).read_bytes() for name in after}
            assert before == after and before_contents == after_contents, (
                "a mode-changing resume writes nothing -- not one new file, not one changed byte"
            )


def test_hunt_verify_before_the_resume_exits_0_stderr():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "verify-then-resume"
        seeded_hunt(TINY_KEY_FINDER, out, "0:1")
        verified = run_verify(TINY_KEY_FINDER, out)
        assert verified.returncode == 0 and (out / "verified.jsonl").exists(), (
            f"hunt verify before the resume exits 0 (stderr: {verified.stderr[-300:]})"
        )
        (out / "progress.jsonl").write_text("")
        rerun = seeded_hunt(TINY_KEY_FINDER, out, "0:1")
        assert rerun.returncode == 0, (
            f"resume that reconciles examples.jsonl exits 0 (stderr: {rerun.stderr[-300:]})"
        )
        assert not (out / "verified.jsonl").exists(), (
            "a resume that reconciles and re-appends examples.jsonl deletes verified.jsonl"
        )


def test_hunt_verify_of_a_finished_hunt_exits_0_stderr():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "verify-then-noop-resume"
        seeded_hunt(TINY_KEY_FINDER, out, "0:5")
        verified = run_verify(TINY_KEY_FINDER, out)
        assert verified.returncode == 0, (
            f"hunt verify of a finished hunt exits 0 (stderr: {verified.stderr[-300:]})"
        )
        before = (out / "verified.jsonl").read_bytes()
        rerun = seeded_hunt(TINY_KEY_FINDER, out, "0:5")
        assert rerun.returncode == 0, (
            f"resume of a finished hunt exits 0 (stderr: {rerun.stderr[-300:]})"
        )
        assert (out / "verified.jsonl").exists() and (
            out / "verified.jsonl"
        ).read_bytes() == before, (
            "a resume that changes nothing keeps a current verified.jsonl"
        )


def test_hunt_verify_of_a_killed_hunt_exits_0_stderr():
    with tempfile.TemporaryDirectory() as tmp:
        # #517: a resume that appends a new example (the kill landed before the
        # range finished) deletes verified.jsonl even with no reconciliation.
        out = Path(tmp) / "verify-then-append"
        kill_partway(SLOW_FINDER, out, "0:200")
        verified = run_verify(SLOW_FINDER, out)
        assert verified.returncode == 0, (
            f"hunt verify of a killed hunt exits 0 (stderr: {verified.stderr[-300:]})"
        )
        assert (out / "verified.jsonl").exists(), (
            "verify of a killed hunt wrote verified.jsonl"
        )
        rerun = seeded_hunt(SLOW_FINDER, out, "0:200")
        assert rerun.returncode == 0, (
            f"resume of the killed hunt exits 0 (stderr: {rerun.stderr[-300:]})"
        )
        assert not (out / "verified.jsonl").exists(), (
            "a resume that appends examples deletes verified.jsonl"
        )


def test_a_finder_with_is_refused_at_launch_exit_2_stderr():
    with tempfile.TemporaryDirectory() as tmp:
        import driver as driver_module

        class LoadOnlyFinder(StatefulToyFinder):
            save_state = None

        class SaveOnlyFinder(StatefulToyFinder):
            load_state = None

        for label, dirname, cls in (
            ("load_state only", "half-load", LoadOnlyFinder),
            ("save_state only", "half-save", SaveOnlyFinder),
        ):
            out = Path(tmp) / dirname
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                code = driver_module.run(cls(), ["--out", str(out), "--seeds=0:3"])
            assert code == 2 and "a stateful finder needs both" in stderr.getvalue(), (
                f"a finder with {label} is refused at launch (exit 2, stderr: "
                f"{stderr.getvalue()[-300:]})"
            )
            assert not out.exists() or not any(out.iterdir()), (
                f"a finder with {label} leaves no hunt file behind"
            )
