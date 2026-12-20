"""Helpers for the finder tests that start a CLI (#8).

`run_cli` runs a finder under `success_env` so the load gate reads idle.
Not named `test_*`: it holds no test."""

import json
import subprocess
import sys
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
