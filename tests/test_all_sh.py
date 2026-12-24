"""`tests/all.sh` on a throwaway tree of fake suites, so the real suites never run.

uv run pytest tests/test_all_sh.py
"""

import contextlib
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

ALL = Path(__file__).resolve().parent / "all.sh"

# With `LOGGER_RENDEZVOUS` set the suite waits until both starts are logged, so
# the order is decided by the runner starting both, not by a sleep; a runner
# that starts one at a time gives up after 20 s. Otherwise it pauses 0.5 s,
# long enough for a wrongly concurrent second suite to log its start.
LOGGER = """\
import os
import time
from pathlib import Path



def test_log():
    log = Path(__file__).resolve().parents[2] / "log"
    with log.open("a") as f:
        f.write("start {name}\\n")
    if os.environ.get("LOGGER_RENDEZVOUS"):
        deadline = time.time() + 20
        while log.read_text().count("start") < 2 and time.time() < deadline:
            time.sleep(0.01)
    else:
        time.sleep(0.5)
    with log.open("a") as f:
        f.write("end {name}\\n")
"""
# A suite that kills `pants` for the runner, as the OOM killer might: the
# nearest process above it whose command line names pants. Nothing at or above
# the runner is touched.
KILLER = """\
import os
import signal


def test_kill():
    pid, pants = os.getppid(), None
    while pid > 1:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            cmdline = f.read()
        with open(f"/proc/{pid}/stat") as f:
            stat = f.read()
        if b"all.sh" in cmdline:
            break
        if b"bin/pants" in cmdline:
            pants = pid
        pid = int(stat[stat.rindex(")") + 2 :].split()[1])
    if pants:
        os.kill(pants, signal.SIGKILL)
"""


# A suite that keeps writing in the tree for as long as it runs, so a killed
# shell leaves it writing into the folder the test is about to delete.
WRITER = """\
from pathlib import Path


def test_write():
    out = Path(__file__).parent / "out"
    out.mkdir(exist_ok=True)
    for i in range(20000):
        (out / f"f{i}").write_text("x")
"""


def uncached(line):
    """The count line without its `, K cached`, which depends on what ran before."""
    return re.sub(r", \d+ cached", "", line)


PASSES = "def test_ok():\n    pass\n"


def tree(root, suites):
    (root / "tests").mkdir(parents=True)
    lines = ALL.read_text().splitlines(keepends=True)
    (root / "tests" / "all.sh").write_text(
        "".join(
            line.replace(
                "finders/penpa_bridge/test_card.py", "finders/fake/test_outside.py"
            )
            for line in lines
            if 'printf \'test\\t%s\\n\' "$runner_test" "$edges_test"' not in line
        )
    )
    (root / "finders" / "fake").mkdir(parents=True)
    for name, body in suites.items():
        (root / "finders" / "fake" / name).write_text(body)
    stub = root.parent / "bin" / "pants"
    stub.parent.mkdir(exist_ok=True)
    stub.write_text(STUB_PANTS)
    stub.chmod(0o755)
    return root / "tests" / "all.sh"


def run(script, *args, gate_jobs=None, rendezvous=False):
    """The runner's result; no process it started outlives this call.

    The runner runs in its own session. A killed shell leaves the suites it
    started running, still writing in the tree, so what is left of the session
    is killed and waited for before the caller deletes the tree.
    """
    env = {k: v for k, v in os.environ.items() if k != "GATE_JOBS"}
    env["PATH"] = f"{script.parents[2] / 'bin'}:{env['PATH']}"
    if rendezvous:
        env["LOGGER_RENDEZVOUS"] = "1"
    if gate_jobs is not None:
        env["GATE_JOBS"] = gate_jobs
    proc = subprocess.Popen(
        ["bash", str(script), "--group", "test", *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=120)
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        _wait_for_session_to_end(proc.pid)
    return subprocess.CompletedProcess(proc.args, proc.returncode, stdout, stderr)


def _wait_for_session_to_end(sid):
    """Return once no live process is left in session `sid`; fail if one will not die."""
    deadline = time.time() + 10
    while True:
        ps = subprocess.run(
            ["ps", "-s", str(sid), "-o", "pid=,stat="], capture_output=True, text=True
        )
        # procps exits 1 when nothing matches, with nothing on stderr; any
        # other failure is not "the session ended".
        assert ps.returncode in (0, 1) and not ps.stderr, f"ps failed: {ps.stderr}"
        left = [
            line
            for line in ps.stdout.splitlines()
            if line.strip() and "Z" not in line.split()[1]
        ]
        if not left:
            return
        assert time.time() < deadline, f"processes of the test still running: {left}"
        time.sleep(0.02)


def starts_and_ends(root):
    log = root / "log"
    words = [line.split()[0] for line in log.read_text().splitlines()]
    log.unlink()
    return words


STUB_PANTS = """\
#!/usr/bin/env bash
# `test`: runs each file under pytest as Pants does, up to
# PANTS_PROCESS_EXECUTION_LOCAL_PARALLELISM at once, and says `✓`/`✕` per file;
# with STUB_CACHE set, a file that passed before is `(cached locally)` unless
# `--force` is given.
if [ "$1" = test ]; then
  shift; files=(); force=0
  while [ $# -gt 0 ] && [ "$1" != -- ]; do
    case $1 in --force) force=1 ;; *) files+=("$1") ;; esac; shift
  done
  shift
  echo "test force=$force ${files[*]} -- $*" >>"$PWD/pants-test-calls"
  [ ! -e "$PWD/pants-test-error" ] || { echo "stub pants: the lock is out of date" >&2; exit 1; }
  rc=0
  for f in "${files[@]}"; do
    while [ "$(jobs -rp | wc -l)" -ge "${PANTS_PROCESS_EXECUTION_LOCAL_PARALLELISM:-1}" ]; do wait -n; done
    (
      mark="$PWD/pants-cache-$(echo "$f" | tr / _)"
      if [ "$force" = 0 ] && [ -n "${STUB_CACHE:-}" ] && [ -e "$mark" ]; then
        echo "✓ $f:tests succeeded in 1.00s (cached locally)."
      elif out=$(uv run pytest "$f" -q "$@" 2>&1 </dev/null); then
        touch "$mark"; echo "✓ $f:tests succeeded in 1.00s."
      else
        printf '%s\\n' "$out"; echo "✕ $f:tests failed in 1.00s."; touch "$PWD/pants-test-failed"
      fi
    ) &
  done
  wait
  [ ! -e "$PWD/pants-test-failed" ] || { rm "$PWD/pants-test-failed"; exit 1; }
  exit 0
fi
echo "$*" >>pants-calls
[ ! -e pants-fails ] || { echo "stub pants: no answer" >&2; exit 1; }
for spec in "$@"; do
  awk -F'\\t' -v s="$spec" '$1 == s { print $2 }' pants-answer
done | sort -u
"""
ANSWER = {
    "finders/fake/test_a.py": ["finders/fake/test_a.py:py"],
    "finders/fake-two/test_f.py": ["finders/fake-two/test_f.py:py"],
    "finders/other-one/test_b.py": ["finders/other-one/test_b.py:py"],
    "finders/hunt/test_h.py": ["finders/hunt/test_h.py:py"],
    "finders/hunt/helper.py": [
        "finders/hunt/helper.py:py",
        "finders/fake/test_a.py:py",
    ],
    "finders/fake/fixture.json": [
        "finders/fake/fixture.json:data",
        "finders/fake/test_a.py:py",
    ],
    "finders/fake/donnée.json": ["finders/fake/donnée.json:data"],
    # A research folder a suite reads is a target; one no suite reads is unowned.
    "docs/research/fake/kept-by-finder.jsonl": [
        "docs/research/fake/kept-by-finder.jsonl:research",
        "finders/fake/test_a.py:tests",
    ],
    "docs/research/fake/données.jsonl": [
        "docs/research/fake/données.jsonl:research",
        "finders/fake/test_a.py:tests",
    ],
    # Placed, so only the runner's own list of shared paths can widen them.
    **{
        path: [f"{path}:shared"]
        for path in (
            "pyproject.toml",
            "uv.lock",
            "tests/new_helper.py",
            "justfile",
            "pants.toml",
            ".github/workflows/ci.yml",
        )
    },
    "finders/fake/BUILD": ["finders/fake/BUILD:data", "finders/fake/test_a.py:py"],
}


LINT = [
    "uv run ruff check finders tests docs/research",
    "uv run ruff format --check finders tests docs/research",
    "uv lock --check",
]
ALWAYS = [
    "uv run pytest tests/test_all_sh.py -q",
    "uv run pytest tests/test_pants_edges.py -q",
    "uv run pytest tests/test_pants_lock.py -q",
]
# Only a widened run holds the cache check.
WIDE = ["uv run pytest tests/test_pants_cache.py -q"]
ALL_TESTS = [
    "pants test finders/fake-two/test_f.py",
    "pants test finders/fake/test_a.py",
    "pants test finders/hunt/test_h.py",
    "pants test finders/other-one/test_b.py",
]


def pants_calls(root):
    calls = root / "pants-calls"
    return calls.read_text().splitlines() if calls.exists() else []


REPO = ALL.parent.parent
RETIRED = (
    "renbanana",
    "banabner",
    "galaxy-copycat",
    "copycat-scan",
    "lmd-hybrid-scan",
    "doppelganger_rank",
)


def test_two_passing_suites():

    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "loggers"
        script = tree(
            root,
            {f"test_{n}.py": LOGGER.format(name=n) for n in "ab"},
        )
        for label, args, env, want in (
            ("no flag, no GATE_JOBS", (), None, ["start", "end", "start", "end"]),
            ("--jobs 1", ("--jobs", "1"), None, ["start", "end", "start", "end"]),
            ("--jobs 2", ("--jobs", "2"), None, ["start", "start", "end", "end"]),
            ("GATE_JOBS=2", (), "2", ["start", "start", "end", "end"]),
            ("--jobs 1 over GATE_JOBS=2", ("--jobs", "1"), "2", ["start", "end"] * 2),
        ):
            r = run(script, *args, gate_jobs=env, rendezvous=want[1] == "start")
            assert (
                r.returncode == 0
                and uncached(r.stdout.splitlines()[-1])
                == "2 of 2 suites passed (group: test)"
                and starts_and_ends(root) == want
            ), (
                f"{label}: both suites pass, run as {want} ({r.stdout.splitlines()[-1:]})"
            )


def test_a_failing_suite_is_named_with_its_output():

    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "failing"
        script = tree(
            root,
            {
                "test_a_bad.py": (
                    "def test_bad():\n    print('the reason')\n    raise SystemExit(1)\n"
                ),
                "test_b_slow.py": LOGGER.format(name="b"),
                "test_c_never.py": LOGGER.format(name="c"),
            },
        )
        r = run(script, "--jobs", "2")
        lines = r.stdout.splitlines()
        assert (
            r.returncode == 1
            and "FAIL pants test finders/fake/test_a_bad.py" in lines
            and "the reason" in lines
            and "PASS pants test finders/fake/test_b_slow.py" in lines
            and "PASS pants test finders/fake/test_c_never.py" in lines
            and lines[-1]
            == "2 of 3 suites passed, 1 failed: pants test finders/fake/test_a_bad.py, "
            "0 cached (group: test)"
            and r.stderr == ""
        ), (
            "one suite fails: it is named with its output, the others still "
            f"pass, exit 1 ({lines})"
        )


def test_a_suite_whose_shell_is_killed_is_not_a_pass_exit_1():

    with tempfile.TemporaryDirectory() as d:
        script = tree(
            Path(d) / "killed",
            {"test_a_writes.py": WRITER, "test_b_killed.py": KILLER},
        )
        r = run(script, "--jobs", "2")
        assert (
            r.returncode == 1
            and r.stdout.splitlines()[-1]
            == "0 of 2 suites passed, the rest reported nothing, 0 cached (group: test)"
        ), (
            "a suite whose shell is killed is not a pass: exit 1, naming that "
            f"nothing was reported ({r.stdout.splitlines()[-1:]})"
        )


def test_no_suite_selected_nothing_runs_0_of_0():

    with tempfile.TemporaryDirectory() as d:
        script = tree(Path(d) / "empty", {})
        r = run(script)
        assert r.returncode == 0 and r.stdout.splitlines() == [
            "0 of 0 suites passed (group: test)"
        ], f"no suite selected: nothing runs, 0 of 0 ({r.stdout.splitlines()})"
        for value in ("0", "-1", "x"):
            r = run(script, "--jobs", value)
            assert (
                r.returncode == 2 and f"not '{value}'" in r.stderr and not r.stdout
            ), f"--jobs {value} is refused, exit 2, naming the value"


def test_changed_selects_suites_by_what_changed():

    BASE_ENV = {
        k: v
        for k, v in os.environ.items()
        if k != "GATE_JOBS" and not k.startswith("GIT_")
    }
    GIT_ENV = {
        **BASE_ENV,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }

    def git(root, *args):
        subprocess.run(
            ["git", *args], cwd=root, env=GIT_ENV, check=True, capture_output=True
        )

    def changed_tree(root):
        files = {
            "tests/all.sh": ALL.read_text(),
            "tests/test_all_sh.py": PASSES,
            "tests/test_pants_edges.py": PASSES,
            "tests/test_pants_lock.py": PASSES,
            "tests/test_pants_cache.py": PASSES,
            "finders/fake/test_a.py": PASSES,
            "finders/fake/fixture.json": "",
            "finders/fake/BUILD": "",
            "finders/other-one/test_b.py": PASSES,
            "finders/hunt/test_h.py": PASSES,
            "finders/hunt/helper.py": "",
            "finders/loose.py": "",
            "pyproject.toml": "",
            "uv.lock": "",
            "justfile": "",
            "pants.toml": "",
            ".github/workflows/ci.yml": "",
            "docs/note.md": "",
            "AGENTS.md": "",
            "finders/fake/README.md": "",
            "finders/fake/reader.py": (
                "DATA = ROOT / 'docs' / 'research' / 'fake' / 'kept-by-finder.jsonl'\n"
                "OTHER = ROOT / 'docs' / 'research' / 'fake' / 'données.jsonl'\n"
            ),
            "docs/research/fake/kept-by-finder.jsonl": "",
            "docs/research/fake/gone-unread.png": "",
            "docs/research/fake/données.jsonl": "",
            "docs/research/fake/md-only-name.json": "",
            "docs/research/fake/outside-only-name.json": "",
            "finders/fake/NOTES.md": "see md-only-name.json\n",
            "docs/elsewhere.txt": "see outside-only-name.json\n",
            "finders/fake-two/test_f.py": PASSES,
            "archive/finders/old/test_o.py": PASSES,
        }
        for name, body in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(body)
        (root / ".gitignore").write_text("pants-*\n__pycache__/\n.pytest_cache/\n")
        (root / "pants-answer").write_text(
            "".join(f"{s}\t{a}\n" for s, addrs in ANSWER.items() for a in addrs)
        )
        stub = root.parent / "bin" / "pants"
        stub.parent.mkdir()
        stub.write_text(STUB_PANTS)
        stub.chmod(0o755)
        # Every suite here is a one-line pass, so a real `uv` (the lint, the
        # lock check, the pytest calls) would only spend ~30 s proving nothing.
        uv = stub.parent / "uv"
        uv.write_text("#!/usr/bin/env bash\nexit 0\n")
        uv.chmod(0o755)
        git(root, "init", "-q", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        return root / "tests" / "all.sh"

    def touch_on_branch(root, *names):
        git(root, "checkout", "-q", "-B", "work", "main")
        for name in names:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            with (root / name).open("a") as f:
                f.write("# change\n")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "change")
        (root / "pants-calls").unlink(missing_ok=True)

    def changed(script, *args, path=None):
        stub_dir = str(script.parents[2] / "bin")
        return subprocess.run(
            ["bash", str(script), "--changed", "main", *args],
            capture_output=True,
            text=True,
            timeout=120,
            env={
                **BASE_ENV,
                "UV_NO_PROJECT": "1",
                "PATH": path or f"{stub_dir}:{BASE_ENV['PATH']}",
            },
        )

    def listing(script, *args, **kw):
        r = changed(script, "--list", *args, **kw)
        return r.returncode, r.stdout.splitlines()

    def count_line(script, *args):
        r = changed(script, "--group", "test", *args)
        return r.returncode, uncached(r.stdout.splitlines()[-1])

    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "changed"
        root.mkdir()
        script = changed_tree(root)

        touch_on_branch(root, "finders/other-one/test_b.py")
        got = listing(script)
        assert got == (
            0,
            [*LINT, *ALWAYS, "pants test finders/other-one/test_b.py"],
        ), (
            "--list --changed, one test file: lint, the always-kept suites and "
            f"the suites Pants lists ({got})"
        )
        calls = pants_calls(root)
        assert calls == [
            "dependents --transitive --closed finders/other-one/test_b.py"
        ], (
            "Pants is asked once, for the transitive dependents of the changed "
            f"file and the file's own target ({calls})"
        )
        got = count_line(script)
        assert got == (0, "4 of 4 suites passed (group: test)"), (
            "--changed run, one test file: counts the narrowed suites, no "
            f"widened note ({got})"
        )

        touch_on_branch(root, "finders/fake/test_a.py")
        got = listing(script)
        assert got == (
            0,
            [*LINT, *ALWAYS, "pants test finders/fake/test_a.py"],
        ), f"--list --changed, finders/fake does not select finders/fake-two ({got})"

        touch_on_branch(root, "finders/hunt/helper.py")
        got = listing(script)
        assert got == (
            0,
            [*LINT, *ALWAYS, "pants test finders/fake/test_a.py"],
        ), (
            "--list --changed, a shared helper: its dependents, not its folder's "
            f"other suites and not every suite ({got})"
        )

        touch_on_branch(root, "finders/fake/fixture.json")
        got = listing(script)
        assert got == (
            0,
            [*LINT, *ALWAYS, "pants test finders/fake/test_a.py"],
        ), f"--list --changed, a data file: the suites that depend on it ({got})"

        touch_on_branch(root, "finders/fake/BUILD")
        got = listing(script)
        calls = pants_calls(root)
        assert got == (
            0,
            [*LINT, *ALWAYS, "pants test finders/fake/test_a.py"],
        ) and calls == ["dependents --transitive --closed finders/fake/BUILD"], (
            "--list --changed, a BUILD file: placed like any file, its dependents "
            f"run ({got}, {calls})"
        )

        for path in (
            "finders/loose.py",
            "pyproject.toml",
            "uv.lock",
            "tests/new_helper.py",
            "justfile",
            "pants.toml",
            ".github/workflows/ci.yml",
            ".python-version",
            "conftest.py",
            "finders/loose.txt",
        ):
            touch_on_branch(root, "finders/other-one/test_b.py", path)
            rc, lines = listing(script)
            shared = path in ANSWER
            assert (
                rc == 0
                and sorted(lines) == sorted([*LINT, *ALWAYS, *WIDE, *ALL_TESTS])
                and (pants_calls(root) == []) == shared
            ), (
                f"--list --changed, {path}: widens to every suite, "
                f"{'without asking Pants' if shared else 'Pants placing nothing'} "
                f"({lines})"
            )
            got = count_line(script)
            assert got == (
                0,
                f"8 of 8 suites passed (group: test) (widened: {path})",
            ), f"--changed run, {path}: the count line names the path ({got})"

        touch_on_branch(root, "pyproject.toml", "justfile")
        got = count_line(script)
        assert got == (0, "8 of 8 suites passed (group: test) (widened: justfile)"), (
            f"two shared paths: the note names the first one in diff order ({got})"
        )

        touch_on_branch(root, "docs/note.md", "pyproject.toml")
        got = count_line(script)
        calls = pants_calls(root)
        assert got[0] == 0 and calls == [], (
            f"a shared path widens without asking Pants (ran: {got}, calls: {calls})"
        )

        # A path git quotes when core.quotepath is on must still be seen, by the
        # diff and by the placement check.
        touch_on_branch(root, "finders/fake/donnée.json")
        got = listing(script)
        assert got == (0, [*LINT, *ALWAYS]), (
            f"a non-ASCII path Pants places narrows ({got})"
        )
        touch_on_branch(root, "docs/research/other/donnée.csv")
        got = listing(script)
        calls = pants_calls(root)
        assert got == (0, [*LINT, *ALWAYS]) and calls == [
            "dependents --transitive --closed docs/research/other/donnée.csv"
        ], (
            "a non-ASCII research file no target owns changes nothing, and Pants "
            f"was asked ({got}, {calls})"
        )
        got = count_line(script)
        assert got == (0, "3 of 3 suites passed (group: test)"), (
            f"an unowned research file leaves the count line unwidened ({got})"
        )

        git(root, "checkout", "-q", "-B", "work", "main")
        git(root, "mv", "finders/hunt/helper.py", "finders/fake/helper.py")
        git(root, "commit", "-q", "-m", "move")
        got = count_line(script)
        assert got == (
            0,
            "8 of 8 suites passed (group: test) (widened: finders/hunt/helper.py)",
        ), f"a deleted or renamed-away file widens, naming the old path ({got})"

        touch_on_branch(root, "finders/other-one/test_b.py")
        git(root, "checkout", "-q", "main")
        (root / "justfile").write_text("# main moved\n")
        git(root, "commit", "-q", "-am", "main moves")
        git(root, "checkout", "-q", "work")
        got = listing(script)
        git(root, "checkout", "-q", "main")
        git(root, "reset", "-q", "--hard", "HEAD~1")
        assert got == (
            0,
            [*LINT, *ALWAYS, "pants test finders/other-one/test_b.py"],
        ), f"a commit on the base after the branch was cut does not widen it ({got})"

        for path in (
            "docs/research/fake/données.jsonl",
            "docs/research/fake/kept-by-finder.jsonl",
        ):
            touch_on_branch(root, path)
            got = listing(script)
            assert got == (
                0,
                [*LINT, *ALWAYS, "pants test finders/fake/test_a.py"],
            ), (
                f"a research file a target owns selects what depends on it ({path}: {got})"
            )

        for path in (
            "docs/research/fake/gone-unread.png",
            "docs/research/fake/kept-by-finder.jsonl",
        ):
            git(root, "checkout", "-q", "-B", "work", "main")
            git(root, "rm", "-q", path)
            git(root, "commit", "-q", "-m", "delete")
            got = count_line(script)
            assert got == (
                0,
                f"8 of 8 suites passed (group: test) (widened: {path})",
            ), f"a deleted research file widens, naming it ({path}: {got})"

        for path in (
            "docs/research/fake/md-only-name.json",
            "docs/research/fake/outside-only-name.json",
            "docs/research/other/notes.md",
        ):
            touch_on_branch(root, path)
            got = listing(script)
            assert got == (0, [*LINT, *ALWAYS]), (
                f"a research file no target owns changes nothing ({path}: {got})"
            )

        touch_on_branch(root, "docs/other.json")
        got = count_line(script)
        assert got == (
            0,
            "8 of 8 suites passed (group: test) (widened: docs/other.json)",
        ), (
            "an unplaceable path outside docs/research still widens, whatever "
            f"else changed ({got})"
        )

        touch_on_branch(root, "archive/finders/old/test_o.py")
        got = listing(script)
        assert got == (0, [*LINT, *ALWAYS]) and pants_calls(root) == [], (
            "a change under archive/ selects only lint and the always-kept "
            f"suites, and asks Pants nothing ({got})"
        )

        touch_on_branch(root, "docs/research/other/notes.md")
        got = listing(script)
        assert got == (0, [*LINT, *ALWAYS]), f"a .md file is docs only ({got})"

        touch_on_branch(root, "docs/note.md", "AGENTS.md", "finders/fake/README.md")
        got = listing(script)
        assert got == (0, [*LINT, *ALWAYS]) and pants_calls(root) == [], (
            "--list --changed, docs only (even a .md inside a finder folder): "
            f"lint and the always-kept suites, Pants not asked ({got})"
        )

        touch_on_branch(root, "finders/fake/test_a.py", "docs/note.md")
        got = listing(script)
        assert got == (
            0,
            [*LINT, *ALWAYS, "pants test finders/fake/test_a.py"],
        ), f"--list --changed, a test file plus a doc: the test runs ({got})"

        touch_on_branch(root, "finders/other-one/test_b.py")
        (root / "pants-fails").write_text("")
        r = changed(script, "--list")
        (root / "pants-fails").unlink()
        assert (
            r.returncode == 0
            and sorted(r.stdout.splitlines())
            == sorted([*LINT, *ALWAYS, *WIDE, *ALL_TESTS])
            and "stub pants: no answer" in r.stderr
        ), (
            "Pants failing widens, saying so, and its error reaches stderr "
            f"({r.stdout.splitlines()[-1:]}, {r.stderr!r})"
        )
        (root / "pants-fails").write_text("")
        r = changed(script, "--group", "test")
        (root / "pants-fails").unlink()
        assert (
            uncached(r.stdout.splitlines()[-1])
            == "8 of 8 suites passed (group: test) (widened: Pants gave no answer)"
        ), (
            f"Pants failing: the count line says why it widened ({r.stdout.splitlines()[-1:]})"
        )

        answer = (root / "pants-answer").read_text()
        (root / "pants-answer").write_text(
            answer + "finders/other-one/test_b.py\tnot an address\n"
        )
        r = changed(script, "--group", "test")
        (root / "pants-answer").write_text(answer)
        assert (
            uncached(r.stdout.splitlines()[-1]) == "8 of 8 suites passed (group: test) "
            "(widened: Pants's answer cannot be read: not an address)"
        ), (
            "an answer line that is not a target address widens "
            f"({r.stdout.splitlines()[-1:]})"
        )

        rc, lines = listing(script, path="/usr/bin:/bin")
        r = changed(script, "--list", path="/usr/bin:/bin")
        assert (
            rc == 0
            and sorted(lines) == sorted([*LINT, *ALWAYS, *WIDE, *ALL_TESTS])
            and "no `pants` on the PATH" in r.stderr
        ), f"no pants on the PATH widens, and stderr says so ({lines}, {r.stderr!r})"

        git(root, "checkout", "-q", "main")
        got = listing(script)
        assert got == (0, [*LINT, *ALWAYS]), (
            f"--changed with an empty diff: lint and the always-kept suites ({got})"
        )
        r = subprocess.run(
            ["bash", str(script), "--changed", "no-such-ref", "--list"],
            capture_output=True,
            text=True,
        )
        assert r.returncode == 2 and "no-such-ref" in r.stderr and not r.stdout, (
            "--changed with an unknown base is refused, exit 2, naming it"
        )
        r = subprocess.run(
            ["bash", str(script), "--changed"], capture_output=True, text=True
        )
        assert r.returncode == 2 and "--changed needs a value" in r.stderr, (
            "--changed with no value is refused, exit 2"
        )


MARKED = {
    "test_fast.py": PASSES,
    "test_slow.py": (
        "import pytest\n\npytestmark = pytest.mark.slow\n\n\n"
        "def test_long():\n    pass\n"
    ),
    # Each test fails in the group it does not belong to.
    "test_mixed.py": (
        "import os\n\nimport pytest\n\n\n"
        "def test_quick():\n    assert os.environ['GROUP'] == 'test'\n\n\n"
        "@pytest.mark.slow\n"
        "def test_long():\n    assert os.environ['GROUP'] == 'slow'\n"
    ),
}


@pytest.mark.parametrize(
    "group, suites",
    [
        (
            "test",
            [
                "pants test finders/fake/test_fast.py",
                "pants test finders/fake/test_mixed.py",
            ],
        ),
        (
            "slow",
            [
                "uv run pytest finders/fake/test_mixed.py -q -m slow",
                "uv run pytest finders/fake/test_slow.py -q",
            ],
        ),
    ],
)
def test_the_slow_marker_splits_the_groups(tmp_path, monkeypatch, group, suites):
    script = tree(tmp_path / "marked", MARKED)
    monkeypatch.setenv("GROUP", group)
    listed = run(script, "--list", "--group", group)
    assert listed.stdout.splitlines() == suites, listed.stderr
    ran = run(script, "--group", group)
    assert ran.returncode == 0, ran.stdout
    assert ran.stdout.splitlines()[-1] == (
        f"2 of 2 suites passed, 0 cached (group: {group})"
        if group == "test"
        else "2 of 2 suites passed (group: slow)"
    )


def test_the_real_gate_lists_no_suite_under_archive():
    r = subprocess.run(
        ["bash", str(ALL), "--list"], capture_output=True, text=True, cwd=REPO
    )
    assert r.returncode == 0 and r.stdout and "archive/" not in r.stdout, (
        "the real gate lists no suite under archive/"
    )


def test_the_slow_group_holds_every_file_pytest_finds_a_slow_test_in():
    """The runner reads the mark by its spelling, pytest by the marker itself:
    a mark written some other way would leave a slow test in the gate."""
    collected = subprocess.run(
        [
            "uv",
            "run",
            "pytest",
            "finders",
            "-m",
            "slow",
            "--collect-only",
            "-q",
            "-p",
            "no:cacheprovider",
        ],
        capture_output=True,
        text=True,
        cwd=REPO,
    )
    listed = subprocess.run(
        ["bash", str(ALL), "--list", "--group", "slow"],
        capture_output=True,
        text=True,
        cwd=REPO,
    )
    assert (collected.returncode, listed.returncode) == (0, 0), collected.stdout
    marked = {l.split("::")[0] for l in collected.stdout.splitlines() if "::" in l}
    suites = {w for w in listed.stdout.split() if w.startswith("finders/")}
    assert suites == marked and marked


def test_is_archived_with_a_readme_and_no_file_of_it_is_left_in():
    for name in RETIRED:
        listed = subprocess.run(
            ["git", "ls-files", f"finders/{name}"],
            capture_output=True,
            text=True,
            cwd=REPO,
        )
        assert (
            listed.returncode == 0
            and (REPO / "archive" / "finders" / name / "README.md").is_file()
            and not listed.stdout
        ), (
            f"{name} is archived with a README and no file of it is left in finders/ "
            f"(git ls-files exit {listed.returncode}, stderr: {listed.stderr[-200:]})"
        )


def test_a_suite_that_passed_on_the_same_inputs_is_reported_cached(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("STUB_CACHE", "1")
    script = tree(tmp_path / "cached", {"test_a.py": PASSES, "test_b.py": PASSES})
    counts = []
    for args in ((), (), ("--force",)):
        r = run(script, *args)
        counts.append(r.stdout.splitlines()[-1])
    assert counts == [
        "2 of 2 suites passed, 0 cached (group: test)",
        "2 of 2 suites passed, 2 cached (group: test)",
        "2 of 2 suites passed, 0 cached (group: test)",
    ], "the second run reports both suites cached; --force runs them afresh"
    calls = (tmp_path / "cached" / "pants-test-calls").read_text().splitlines()
    assert calls[1:] == [
        "test force=0 finders/fake/test_a.py finders/fake/test_b.py -- -m not slow",
        "test force=1 finders/fake/test_a.py finders/fake/test_b.py -- -m not slow",
    ], "one Pants call hands over every selected file, the slow tests deselected"


def test_a_suite_pants_cannot_run_keeps_uv_run_pytest(tmp_path):
    script = tree(
        tmp_path / "outside", {"test_a.py": PASSES, "test_outside.py": PASSES}
    )
    listed = run(script, "--list")
    assert listed.stdout.splitlines() == [
        "pants test finders/fake/test_a.py",
        "uv run pytest finders/fake/test_outside.py -q",
    ], listed.stderr
    r = run(script)
    assert r.returncode == 0 and uncached(r.stdout.splitlines()[-1]) == (
        "2 of 2 suites passed (group: test)"
    ), r.stdout
    assert (tmp_path / "outside" / "pants-test-calls").read_text().count(
        "test_outside"
    ) == 0, "the outside suite is not handed to Pants"


def test_pants_failing_to_run_is_a_failed_gate_with_its_error(tmp_path):
    root = tmp_path / "broken"
    script = tree(root, {"test_a.py": PASSES})
    (root / "pants-test-error").write_text("")
    r = run(script)
    assert r.returncode == 1 and "the lock is out of date" in r.stdout, r.stdout
    assert r.stdout.splitlines()[-1] == (
        "0 of 1 suites passed, 1 failed: pants test, 0 cached (group: test)"
    )


def test_no_pants_on_the_path_fails_each_pants_suite_and_reports_no_cache(tmp_path):
    script = tree(tmp_path / "nopants", {"test_a.py": PASSES, "test_b.py": PASSES})
    uv = shutil.which("uv")
    bin_dir = tmp_path / "justuv"
    bin_dir.mkdir()
    (bin_dir / "uv").symlink_to(uv)
    r = subprocess.run(
        ["bash", str(script), "--group", "test"],
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": f"{bin_dir}:/usr/bin:/bin"},
    )
    assert r.returncode == 1 and "no `pants` on the PATH" in r.stderr, r.stderr
    assert r.stdout.splitlines()[-1] == (
        "0 of 2 suites passed, 2 failed: pants test finders/fake/test_a.py;"
        "pants test finders/fake/test_b.py (group: test)"
    )
