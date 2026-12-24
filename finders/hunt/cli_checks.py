"""Helpers for the finder tests that start a CLI (#8)."""

import json
import subprocess
import sys
import time
from pathlib import Path

from subprocess_env import success_env


def check_refusal(name, result, text):
    """A refusal check: the hunt exited 2 and said `text` on stderr. A bare
    nonzero exit would also pass on an unrelated crash (exit 1, traceback)."""
    assert result.returncode == 2 and text in result.stderr, (
        f"{name} (exit 2, stderr names {text!r}; exit {result.returncode}, "
        f"stderr: {result.stderr[-300:]})"
    )


def read_jsonl(path, missing_ok=False):
    path = Path(path)
    if missing_ok and not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def run_cli(script, *args, env=None):
    """Run `script` with `args` as a subprocess under `success_env(env)`; a
    test of the load gate passes its own HUNT_FAKE_LOAD1 in `env`."""
    return subprocess.run(
        [sys.executable, str(script), *map(str, args)],
        capture_output=True,
        text=True,
        env=success_env(env),
    )


def seed_done(out):
    """The seeds whose `seed_done` event `out`'s progress.jsonl holds so far."""
    return [
        e["seed"]
        for e in read_jsonl(Path(out) / "progress.jsonl", missing_ok=True)
        if e.get("event") == "seed_done"
    ]


def kill_partway(out, script, *args, min_done=3, deadline=20):
    """Start `script args` (which names `--out out`), SIGKILL it once `min_done`
    seeds are done, and return the dead process. The finder must sleep per seed
    (toy_slow_finder.py) or the hunt can finish before the kill lands."""
    proc = subprocess.Popen(
        [sys.executable, str(script), *map(str, args)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=success_env(),
    )
    stop = time.time() + deadline
    while time.time() < stop and proc.poll() is None:
        if len(seed_done(out)) >= min_done:
            break
        time.sleep(0.005)
    proc.kill()
    proc.wait(timeout=10)
    return proc


def write_example_progress(out, count=1):
    """Write the progress.jsonl a hunt of `count` seeds that each found an
    example leaves, for a test that types `examples.jsonl` out by hand."""
    (Path(out) / "progress.jsonl").write_text(
        "".join(
            json.dumps({"event": "seed_done", "seed": k, "outcome": "example"}) + "\n"
            for k in range(count)
        )
    )
