"""What this suite pins: `render DIR` draws each example's own picture from its
record (`candidate_from_record`), swaps renders/ in as one set, and refuses a
failing draw, a locked directory, a finder with no render and a non-hunt
directory, leaving the previous set; a kill mid-pass leaves it too.

    uv run pytest finders/hunt/test_render_dir.py
"""

import fcntl
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hunt_files
from cli_checks import check_refusal, read_jsonl, run_cli
from subprocess_env import pin_idle_load, success_env
from toy_render_finder import ToyRenderFinder

pin_idle_load()

HERE = Path(__file__).resolve().parent
TOY_FINDER = HERE / "toy_finder.py"
TOY_RENDER_FINDER = HERE / "toy_render_finder.py"

# A render finder whose record is not a candidate (so only
# `candidate_from_record` rebuilds one) and that, with TOY_RENDER_STALL=N,
# touches the file TOY_RENDER_MARK and stalls on its Nth draw, after N-1
# pictures are drawn and before any is saved, so a test can kill the process
# mid-pass.
HOOK_FINDER = """\
import os
import sys
import time

sys.path.insert(0, {hunt!r})
from driver import run
from toy_render_finder import ToyRenderFinder


class HookFinder(ToyRenderFinder):
    draws = 0

    def record(self, candidate):
        return {{"cells": list(candidate)}}

    def candidate_from_record(self, record):
        return tuple(record["cells"])

    def render(self, candidate):
        assert isinstance(candidate, tuple), "render got the raw record"
        self.draws += 1
        if self.draws == int(os.environ.get("TOY_RENDER_STALL", "0")):
            open(os.environ["TOY_RENDER_MARK"], "w").close()
            time.sleep(60)
        return super().render(candidate)


sys.exit(run(HookFinder(), sys.argv[1:]))
"""


def example_seeds(out):
    return sorted(
        e["seed"]
        for e in read_jsonl(out / "progress.jsonl")
        if e["outcome"] == "example"
    )


def own_pictures(out, field):
    """True when every renders/<seed>.png is pixel-for-pixel the picture the
    finder draws for that seed's own record, and the examples differ."""
    from PIL import Image

    pairs = hunt_files.read_examples(out)
    for seed, record in pairs:
        expected = ToyRenderFinder().render(tuple(record[field]))
        with Image.open(out / "renders" / f"{seed}.png") as img:
            if img.convert("RGB").tobytes() != expected.convert("RGB").tobytes():
                return False
    return len({tuple(record[field]) for _, record in pairs}) > 1


def renders_state(out):
    d = out / "renders"
    return {p.name: p.read_bytes() for p in d.iterdir()} if d.is_dir() else None


def test_the_hunt_found_examples():

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt-out"
        r = run_cli(TOY_RENDER_FINDER, "--out", str(out), "--seeds", "0:200")
        assert r.returncode == 0, f"hunt exits 0 ({r.stderr[-300:]})"
        seeds = example_seeds(out)
        assert len(seeds) > 0, "the hunt found examples"
        assert not (out / "renders").exists(), "a hunt draws no pictures: no renders/"

        r = run_cli(TOY_RENDER_FINDER, "--out", str(out), "--seeds", "0:200")
        assert not (out / "renders").exists(), "a resume draws no pictures either"

        r = run_cli(TOY_RENDER_FINDER, "render", str(out))
        assert r.returncode == 0, f"render exits 0 ({r.stderr[-300:]})"
        names = sorted(p.name for p in (out / "renders").iterdir())
        assert names == sorted(f"{s}.png" for s in seeds), (
            "renders/ holds one <seed>.png per example and nothing else"
        )
        from PIL import Image

        decodes = True
        for p in (out / "renders").iterdir():
            with Image.open(p) as img:
                img.load()
                decodes = decodes and img.format == "PNG"
        assert decodes, "every picture decodes as a PNG"
        assert own_pictures(out, "grid"), "each picture is its own example's drawing"
        first = renders_state(out)

        # A stale picture, a stale scratch directory a kill left: a re-run
        # replaces the set whole and sweeps the scratch.
        (out / "renders" / "9999.png").write_bytes(b"stale")
        (out / "renders.tmp").mkdir()
        (out / "renders.tmp" / "1.png").write_bytes(b"half")
        (out / "renders.old").mkdir()
        r = run_cli(TOY_RENDER_FINDER, "render", str(out))
        assert r.returncode == 0, "re-run exits 0"
        assert renders_state(out) == first, "re-run converges to the same full set"
        assert (
            not (out / "renders.tmp").exists() and not (out / "renders.old").exists()
        ), "re-run sweeps renders.tmp and renders.old"

        # A failing draw refuses and leaves the previous set untouched.
        r = run_cli(TOY_RENDER_FINDER, "render", str(out), env={"TOY_RENDER_FAIL": "1"})
        check_refusal("a failing render refuses", r, "did not draw")
        assert f"seed {seeds[0]}" in r.stderr, "it names the seed"
        assert renders_state(out) == first, "the previous set is untouched"
        assert not (out / "renders.tmp").exists(), "no scratch directory is left"

        # A held lock refuses.
        lock = os.open(out / ".lock", os.O_RDWR)
        fcntl.flock(lock, fcntl.LOCK_EX)
        r = run_cli(TOY_RENDER_FINDER, "render", str(out))
        os.close(lock)
        check_refusal("a locked directory refuses", r, "is locked")
        assert renders_state(out) == first, "and changes nothing"


def test_a_finder_with_no_render_refuses():

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "plain"
        run_cli(TOY_FINDER, "--out", str(out), "--seeds", "0:50")
        r = run_cli(TOY_FINDER, "render", str(out))
        check_refusal("a finder with no render refuses", r, "the finder has no render")
        assert not (out / "renders").exists(), "and draws nothing"


def test_a_directory_with_no_examples_jsonl_refuses():

    with tempfile.TemporaryDirectory() as tmp:
        r = run_cli(TOY_RENDER_FINDER, "render", str(Path(tmp) / "empty"))
        check_refusal(
            "a directory with no examples.jsonl refuses", r, "not a hunt directory"
        )


def test_render_via_candidate_from_record_exits_0():

    with tempfile.TemporaryDirectory() as tmp:
        # candidate_from_record is the rebuild; a kill mid-pass leaves the
        # previous set (or none), and a re-run converges.
        script = Path(tmp) / "hook_finder.py"
        script.write_text(HOOK_FINDER.format(hunt=str(HERE)))
        out = Path(tmp) / "hunt-out"
        run_cli(script, "--out", str(out), "--seeds", "0:200")
        seeds = example_seeds(out)
        r = run_cli(script, "render", str(out))
        assert r.returncode == 0, (
            f"render via candidate_from_record exits 0 ({r.stderr[-300:]})"
        )
        full = renders_state(out)
        assert sorted(full) == sorted(f"{s}.png" for s in seeds), (
            "one picture per example"
        )
        assert own_pictures(out, "cells"), "each picture is its own example's drawing"
        assert len(seeds) >= 3, "the hook finder has three or more examples"

        def killed_render(out):
            """Start a render that stalls on its third draw, kill it once it has
            reached that draw."""
            mark = Path(tmp) / "stalled"
            mark.unlink(missing_ok=True)
            proc = subprocess.Popen(
                [sys.executable, str(script), "render", str(out)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=success_env(
                    {"TOY_RENDER_STALL": "3", "TOY_RENDER_MARK": str(mark)}
                ),
            )
            deadline = time.time() + 20  # only a regression waits this out
            while time.time() < deadline and proc.poll() is None and not mark.exists():
                time.sleep(0.02)
            mid = proc.poll() is None and mark.exists()
            proc.send_signal(signal.SIGKILL)
            proc.wait()
            return mid

        assert killed_render(out), "the stalled render was killed mid-pass"
        assert renders_state(out) == full, (
            "a kill during render leaves the previous set"
        )
        r = run_cli(script, "render", str(out))
        assert r.returncode == 0 and renders_state(out) == full, (
            "a re-run after the kill converges"
        )

        fresh = Path(tmp) / "fresh"
        run_cli(script, "--out", str(fresh), "--seeds", "0:200")
        assert killed_render(fresh), "kill mid-pass with no earlier set"
        assert not (fresh / "renders").exists(), (
            "a kill during a first render leaves no renders/"
        )
        r = run_cli(script, "render", str(fresh))
        assert r.returncode == 0 and renders_state(fresh) == full, (
            "and a re-run draws the full set"
        )
