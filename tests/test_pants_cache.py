"""Pants's result cache, on a small tree built with the repo's own prelude.

A suite whose inputs have not changed is not run again, from any worktree on
the box; a data file it reads or a script it starts, once changed, runs it
again. The tree is a copy of what `code_dir()` wires, so what is checked is the
wiring `tests/pants_prelude.py` gives every finder folder.

    uv run pytest tests/test_pants_cache.py
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

TOY_TEST = """\
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def test_reads_data_and_starts_a_script():
    assert (HERE / "data.json").read_text().strip() == "1"
    out = subprocess.run(
        [sys.executable, str(HERE / "started.py")], capture_output=True, text=True
    )
    assert out.stdout.strip() == "started 1"
"""


def build_tree(root):
    (root / "tests").mkdir(parents=True)
    shutil.copy(REPO / "tests/pants_prelude.py", root / "tests/pants_prelude.py")
    shutil.copy(REPO / "pants.toml", root / "pants.toml")
    shutil.copytree(REPO / "3rdparty", root / "3rdparty")
    toy = root / "finders" / "toy"
    toy.mkdir(parents=True)
    (toy / "BUILD").write_text('code_dir(edges={"test_toy.py": ["./started.py:py"]})\n')
    (toy / "data.json").write_text("1\n")
    (toy / "started.py").write_text('print("started 1")\n')
    (toy / "test_toy.py").write_text(TOY_TEST)


def pants_test(root, store):
    """Run the toy suite; True when Pants reported it cached, not run."""
    r = subprocess.run(
        ["pants", "test", "finders/toy/test_toy.py"],
        cwd=root,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        env={
            **os.environ,
            "PANTS_LOCAL_STORE_DIR": str(store),
            "PANTS_WORKDIR": str(root / ".pants.d"),
        },
    )
    line = next(
        (
            l
            for l in (r.stdout + r.stderr).splitlines()
            if re.match(r"[✓✕] finders/toy", l)
        ),
        None,
    )
    assert r.returncode == 0 and line, r.stdout + r.stderr
    return "(cached" in line


def test_a_suite_reruns_only_when_its_inputs_change(tmp_path):
    store = tmp_path / "store"
    a, b = tmp_path / "a", tmp_path / "b"
    build_tree(a)
    assert pants_test(a, store) is False, "the first run runs the suite"
    assert pants_test(a, store) is True, "nothing changed: reported cached"

    shutil.copytree(a, b, ignore=shutil.ignore_patterns(".pants.d"))
    assert pants_test(b, store) is True, "a second worktree, same inputs: cached"

    (a / "finders/toy/data.json").write_text("1 \n")
    assert pants_test(a, store) is False, "a data file the suite reads changed: it runs"
    assert pants_test(a, store) is True

    (a / "finders/toy/started.py").write_text('print("started 1")\n# edit\n')
    assert pants_test(a, store) is False, "a script the suite starts changed: it runs"
