"""Smoke test for the hunt scripts here (the finder, its drivers and tools): each compiles, its
repo-relative paths resolve, and none reads a cwd-relative or absolute log or source path.
Some run a hunt or read sys.argv at import (pair_sweep, measure), so this test compiles the
scripts and never imports them; the importable ones have their own tests."""

import py_compile
import re
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def test_hunt_smoke():
    scripts = sorted(p for p in HERE.glob("*.py") if p.name != Path(__file__).name)
    assert scripts, "no hunt scripts found"
    # The two directories the scripts reach with parents[1] (finders/qqrr) and parents[3] (repo root).
    assert (HERE.parent / "model.py").exists() and (HERE.parent / "oracle.py").exists()
    with tempfile.TemporaryDirectory() as d:
        for p in [*scripts, HERE / "scheduler4.sh"]:
            text = p.read_text()
            assert "/home/" not in text, p
            assert 'glob.glob(".scratch' not in text, f"{p}: cwd-relative log glob"
            # parents index 1 is finders/qqrr, 3 is the repo root.
            for n in re.findall(r"__file__\)\.resolve\(\)\.parents\[(\d)\]", text):
                assert n in "13", (
                    f"{p}: parents[{n}] is neither finders/qqrr nor the repo root"
                )
            if p.suffix == ".py":
                py_compile.compile(
                    str(p), cfile=str(Path(d) / (p.name + "c")), doraise=True
                )
