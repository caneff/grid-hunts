"""`tests/all.sh` on a throwaway tree of fake suites, so the real suites never run.

uv run tests/test_all_sh.py
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "finders" / "hunt"))
from cli_checks import check, finish

ALL = Path(__file__).resolve().parent / "all.sh"

# With `LOGGER_RENDEZVOUS` set the suite waits until both starts are logged, so
# the order is decided by the runner starting both, not by a sleep; a runner
# that starts one at a time gives up after 20 s. Otherwise it pauses 0.5 s,
# long enough for a wrongly concurrent second suite to log its start.
LOGGER = """\
import os
import time
from pathlib import Path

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
# A suite that kills the runner's own shell for it, as the OOM killer might:
# of the processes above it that run `all.sh`, the one just below the runner
# itself. Nothing at or above the runner is touched.
KILLER = """\
import os
import signal


def read(pid):
    with open(f"/proc/{pid}/cmdline", "rb") as f:
        cmdline = f.read()
    with open(f"/proc/{pid}/stat") as f:
        stat = f.read()
    return b"all.sh" in cmdline, int(stat[stat.rindex(")") + 2 :].split()[1])


chain = []
pid = os.getppid()
while pid > 1:
    runs_all, parent = read(pid)
    if runs_all:
        chain.append(pid)
    elif chain:
        break
    pid = parent
if len(chain) >= 2:
    os.kill(chain[-2], signal.SIGKILL)
"""


def tree(root, suites):
    (root / "tests").mkdir(parents=True)
    lines = ALL.read_text().splitlines(keepends=True)
    (root / "tests" / "all.sh").write_text(
        "".join(
            line
            for line in lines
            if 'printf \'test\\t%s\\n\' "$runner_test" "$edges_test"' not in line
        )
    )
    (root / "finders" / "fake").mkdir(parents=True)
    for name, body in suites.items():
        (root / "finders" / "fake" / name).write_text(body)
    return root / "tests" / "all.sh"


def run(script, *args, gate_jobs=None, rendezvous=False):
    env = {k: v for k, v in os.environ.items() if k != "GATE_JOBS"}
    if rendezvous:
        env["LOGGER_RENDEZVOUS"] = "1"
    if gate_jobs is not None:
        env["GATE_JOBS"] = gate_jobs
    return subprocess.run(
        ["bash", str(script), "--group", "test", *args],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )


def starts_and_ends(root):
    log = root / "log"
    words = [line.split()[0] for line in log.read_text().splitlines()]
    log.unlink()
    return words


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
        check(
            f"{label}: both suites pass, run as {want} ({r.stdout.splitlines()[-1:]})",
            r.returncode == 0
            and r.stdout.splitlines()[-1] == "2 of 2 suites passed (group: test)"
            and starts_and_ends(root) == want,
        )

with tempfile.TemporaryDirectory() as d:
    root = Path(d) / "failing"
    script = tree(
        root,
        {
            "test_a_bad.py": "print('the reason')\nraise SystemExit(1)\n",
            "test_b_slow.py": LOGGER.format(name="b"),
            "test_c_never.py": LOGGER.format(name="c"),
        },
    )
    r = run(script, "--jobs", "2")
    lines = r.stdout.splitlines()
    check(
        "--jobs 2, one suite fails: it is named with its output, the suite "
        "already running finishes before the count line, the next never "
        f"starts, exit 1 ({lines})",
        r.returncode == 1
        and lines[0] == "FAIL uv run finders/fake/test_a_bad.py"
        and "the reason" in lines
        and lines[-2] == "PASS uv run finders/fake/test_b_slow.py"
        and lines[-1]
        == "1 of 3 suites passed, 1 failed: uv run finders/fake/test_a_bad.py "
        "(group: test)"
        and starts_and_ends(root) == ["start", "end"]
        and r.stderr == "",
    )

with tempfile.TemporaryDirectory() as d:
    script = tree(
        Path(d) / "killed",
        {"test_a_ok.py": "pass\n", "test_b_killed.py": KILLER},
    )
    r = run(script, "--jobs", "2")
    check(
        "a suite whose shell is killed is not a pass: exit 1, naming that "
        f"nothing was reported ({r.stdout.splitlines()[-1:]})",
        r.returncode == 1
        and r.stdout.splitlines()[-1]
        == "1 of 2 suites passed, the rest reported nothing (group: test)",
    )

with tempfile.TemporaryDirectory() as d:
    script = tree(Path(d) / "empty", {})
    r = run(script)
    check(
        f"no suite selected: nothing runs, 0 of 0 ({r.stdout.splitlines()})",
        r.returncode == 0
        and r.stdout.splitlines() == ["0 of 0 suites passed (group: test)"],
    )
    for value in ("0", "-1", "x"):
        r = run(script, "--jobs", value)
        check(
            f"--jobs {value} is refused, exit 2, naming the value",
            r.returncode == 2 and f"not '{value}'" in r.stderr and not r.stdout,
        )

BASE_ENV = {
    k: v for k, v in os.environ.items() if k != "GATE_JOBS" and not k.startswith("GIT_")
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


STUB_PANTS = """\
#!/usr/bin/env bash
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


def changed_tree(root):
    files = {
        "tests/all.sh": ALL.read_text(),
        "tests/test_all_sh.py": "pass\n",
        "tests/test_pants_edges.py": "pass\n",
        "finders/fake/test_a.py": "pass\n",
        "finders/fake/fixture.json": "",
        "finders/fake/BUILD": "",
        "finders/other-one/test_b.py": "pass\n",
        "finders/hunt/test_h.py": "pass\n",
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
        "finders/fake-two/test_f.py": "pass\n",
        "archive/finders/old/test_o.py": "pass\n",
    }
    for name, body in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(body)
    (root / ".gitignore").write_text("pants-*\n")
    (root / "pants-answer").write_text(
        "".join(f"{s}\t{a}\n" for s, addrs in ANSWER.items() for a in addrs)
    )
    stub = root.parent / "bin" / "pants"
    stub.parent.mkdir()
    stub.write_text(STUB_PANTS)
    stub.chmod(0o755)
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


LINT = [
    "uv run ruff check finders tests docs/research",
    "uv run ruff format --check finders tests docs/research",
    "uv lock --check",
]
ALWAYS = ["uv run tests/test_all_sh.py", "uv run tests/test_pants_edges.py"]
ALL_TESTS = [
    "uv run finders/fake-two/test_f.py",
    "uv run finders/fake/test_a.py",
    "uv run finders/hunt/test_h.py",
    "uv run finders/other-one/test_b.py",
]


def listing(script, *args, **kw):
    r = changed(script, "--list", *args, **kw)
    return r.returncode, r.stdout.splitlines()


def count_line(script, *args):
    r = changed(script, "--group", "test", *args)
    return r.returncode, r.stdout.splitlines()[-1]


def pants_calls(root):
    calls = root / "pants-calls"
    return calls.read_text().splitlines() if calls.exists() else []


with tempfile.TemporaryDirectory() as d:
    root = Path(d) / "changed"
    root.mkdir()
    script = changed_tree(root)

    touch_on_branch(root, "finders/other-one/test_b.py")
    got = listing(script)
    check(
        "--list --changed, one test file: lint, the always-kept suites and "
        f"the suites Pants lists ({got})",
        got == (0, [*LINT, *ALWAYS, "uv run finders/other-one/test_b.py"]),
    )
    calls = pants_calls(root)
    check(
        "Pants is asked once, for the transitive dependents of the changed "
        f"file and the file's own target ({calls})",
        calls == ["dependents --transitive --closed finders/other-one/test_b.py"],
    )
    got = count_line(script)
    check(
        "--changed run, one test file: counts the narrowed suites, no "
        f"widened note ({got})",
        got == (0, "3 of 3 suites passed (group: test)"),
    )

    touch_on_branch(root, "finders/fake/test_a.py")
    got = listing(script)
    check(
        f"--list --changed, finders/fake does not select finders/fake-two ({got})",
        got == (0, [*LINT, *ALWAYS, "uv run finders/fake/test_a.py"]),
    )

    touch_on_branch(root, "finders/hunt/helper.py")
    got = listing(script)
    check(
        "--list --changed, a shared helper: its dependents, not its folder's "
        f"other suites and not every suite ({got})",
        got == (0, [*LINT, *ALWAYS, "uv run finders/fake/test_a.py"]),
    )

    touch_on_branch(root, "finders/fake/fixture.json")
    got = listing(script)
    check(
        f"--list --changed, a data file: the suites that depend on it ({got})",
        got == (0, [*LINT, *ALWAYS, "uv run finders/fake/test_a.py"]),
    )

    touch_on_branch(root, "finders/fake/BUILD")
    got = listing(script)
    calls = pants_calls(root)
    check(
        "--list --changed, a BUILD file: placed like any file, its dependents "
        f"run ({got}, {calls})",
        got == (0, [*LINT, *ALWAYS, "uv run finders/fake/test_a.py"])
        and calls == ["dependents --transitive --closed finders/fake/BUILD"],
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
        check(
            f"--list --changed, {path}: widens to every suite, "
            f"{'without asking Pants' if shared else 'Pants placing nothing'} "
            f"({lines})",
            rc == 0
            and sorted(lines) == sorted([*LINT, *ALWAYS, *ALL_TESTS])
            and (pants_calls(root) == []) == shared,
        )
        got = count_line(script)
        check(
            f"--changed run, {path}: the count line names the path ({got})",
            got == (0, f"6 of 6 suites passed (group: test) (widened: {path})"),
        )

    touch_on_branch(root, "pyproject.toml", "justfile")
    got = count_line(script)
    check(
        f"two shared paths: the note names the first one in diff order ({got})",
        got == (0, "6 of 6 suites passed (group: test) (widened: justfile)"),
    )

    touch_on_branch(root, "docs/note.md", "pyproject.toml")
    got = count_line(script)
    calls = pants_calls(root)
    check(
        f"a shared path widens without asking Pants (ran: {got}, calls: {calls})",
        got[0] == 0 and calls == [],
    )

    # A path git quotes when core.quotepath is on must still be seen, by the
    # diff and by the placement check.
    touch_on_branch(root, "finders/fake/donnée.json")
    got = listing(script)
    check(
        f"a non-ASCII path Pants places narrows ({got})",
        got == (0, [*LINT, *ALWAYS]),
    )
    touch_on_branch(root, "docs/research/other/donnée.csv")
    got = listing(script)
    check(
        "a non-ASCII research file no finder reads changes nothing: lint and "
        f"the always-kept suites, Pants not asked ({got})",
        got == (0, [*LINT, *ALWAYS]) and pants_calls(root) == [],
    )
    got = count_line(script)
    check(
        f"an unread research file leaves the count line unwidened ({got})",
        got == (0, "2 of 2 suites passed (group: test)"),
    )

    git(root, "checkout", "-q", "-B", "work", "main")
    git(root, "mv", "finders/hunt/helper.py", "finders/fake/helper.py")
    git(root, "commit", "-q", "-m", "move")
    got = count_line(script)
    check(
        f"a deleted or renamed-away file widens, naming the old path ({got})",
        got
        == (
            0,
            "6 of 6 suites passed (group: test) (widened: finders/hunt/helper.py)",
        ),
    )

    touch_on_branch(root, "finders/other-one/test_b.py")
    git(root, "checkout", "-q", "main")
    (root / "justfile").write_text("# main moved\n")
    git(root, "commit", "-q", "-am", "main moves")
    git(root, "checkout", "-q", "work")
    got = listing(script)
    git(root, "checkout", "-q", "main")
    git(root, "reset", "-q", "--hard", "HEAD~1")
    check(
        f"a commit on the base after the branch was cut does not widen it ({got})",
        got == (0, [*LINT, *ALWAYS, "uv run finders/other-one/test_b.py"]),
    )

    for path in (
        "docs/research/fake/données.jsonl",
        "docs/research/fake/kept-by-finder.jsonl",
        "docs/research/moved-away/kept-by-finder.jsonl",
    ):
        touch_on_branch(root, path)
        got = count_line(script)
        check(
            f"a research file finder code names (by file name) widens ({path}: {got})",
            got == (0, f"6 of 6 suites passed (group: test) (widened: {path})"),
        )

    git(root, "checkout", "-q", "-B", "work", "main")
    git(root, "rm", "-q", "docs/research/fake/gone-unread.png")
    git(root, "commit", "-q", "-m", "delete")
    got = listing(script)
    check(
        f"a deleted research file no finder reads changes nothing ({got})",
        got == (0, [*LINT, *ALWAYS]),
    )

    git(root, "checkout", "-q", "-B", "work", "main")
    git(root, "rm", "-q", "docs/research/fake/kept-by-finder.jsonl")
    git(root, "commit", "-q", "-m", "delete")
    got = count_line(script)
    check(
        f"a deleted research file a finder reads still widens ({got})",
        got
        == (
            0,
            "6 of 6 suites passed (group: test) "
            "(widened: docs/research/fake/kept-by-finder.jsonl)",
        ),
    )

    touch_on_branch(root, "docs/research/fake/md-only-name.json")
    got = listing(script)
    check(
        f"a research file named only in a .md file under finders/ is unread ({got})",
        got == (0, [*LINT, *ALWAYS]),
    )
    touch_on_branch(root, "docs/research/fake/outside-only-name.json")
    got = listing(script)
    check(
        f"a research file named only outside finders/ is unread ({got})",
        got == (0, [*LINT, *ALWAYS]),
    )

    # git cannot answer "does a finder name it" (exit 128, not 1): widen.
    real_git = subprocess.check_output(["which", "git"], text=True).strip()
    stub = root.parent / "gitbin" / "git"
    stub.parent.mkdir()
    stub.write_text(f'#!/bin/sh\n[ "$1" = grep ] && exit 128\nexec {real_git} "$@"\n')
    stub.chmod(0o755)
    touch_on_branch(root, "docs/research/fake/md-only-name.json")
    got = changed(
        script,
        "--group",
        "test",
        path=f"{stub.parent}:{root.parent / 'bin'}:{BASE_ENV['PATH']}",
    )
    last = got.stdout.splitlines()[-1] if got.stdout else got.stderr
    check(
        f"a git grep that errors widens, naming the file ({last})",
        got.returncode == 0
        and last
        == "6 of 6 suites passed (group: test) "
        "(widened: docs/research/fake/md-only-name.json)",
    )

    touch_on_branch(root, "docs/other.json")
    got = count_line(script)
    check(
        "an unplaceable path outside docs/research still widens, whatever "
        f"else changed ({got})",
        got == (0, "6 of 6 suites passed (group: test) (widened: docs/other.json)"),
    )

    touch_on_branch(root, "archive/finders/old/test_o.py")
    got = listing(script)
    check(
        "a change under archive/ selects only lint and the always-kept "
        f"suites, and asks Pants nothing ({got})",
        got == (0, [*LINT, *ALWAYS]) and pants_calls(root) == [],
    )

    touch_on_branch(root, "docs/research/other/notes.md")
    got = listing(script)
    check(
        f"a .md file is docs only ({got})",
        got == (0, [*LINT, *ALWAYS]),
    )

    touch_on_branch(root, "docs/note.md", "AGENTS.md", "finders/fake/README.md")
    got = listing(script)
    check(
        "--list --changed, docs only (even a .md inside a finder folder): "
        f"lint and the always-kept suites, Pants not asked ({got})",
        got == (0, [*LINT, *ALWAYS]) and pants_calls(root) == [],
    )

    touch_on_branch(root, "finders/fake/test_a.py", "docs/note.md")
    got = listing(script)
    check(
        f"--list --changed, a test file plus a doc: the test runs ({got})",
        got == (0, [*LINT, *ALWAYS, "uv run finders/fake/test_a.py"]),
    )

    touch_on_branch(root, "finders/other-one/test_b.py")
    (root / "pants-fails").write_text("")
    r = changed(script, "--list")
    (root / "pants-fails").unlink()
    check(
        "Pants failing widens, saying so, and its error reaches stderr "
        f"({r.stdout.splitlines()[-1:]}, {r.stderr!r})",
        r.returncode == 0
        and sorted(r.stdout.splitlines()) == sorted([*LINT, *ALWAYS, *ALL_TESTS])
        and "stub pants: no answer" in r.stderr,
    )
    (root / "pants-fails").write_text("")
    r = changed(script, "--group", "test")
    (root / "pants-fails").unlink()
    check(
        f"Pants failing: the count line says why it widened ({r.stdout.splitlines()[-1:]})",
        r.stdout.splitlines()[-1]
        == "6 of 6 suites passed (group: test) (widened: Pants gave no answer)",
    )

    answer = (root / "pants-answer").read_text()
    (root / "pants-answer").write_text(
        answer + "finders/other-one/test_b.py\tnot an address\n"
    )
    r = changed(script, "--group", "test")
    (root / "pants-answer").write_text(answer)
    check(
        "an answer line that is not a target address widens "
        f"({r.stdout.splitlines()[-1:]})",
        r.stdout.splitlines()[-1] == "6 of 6 suites passed (group: test) "
        "(widened: Pants's answer cannot be read: not an address)",
    )

    rc, lines = listing(script, path="/usr/bin:/bin")
    r = changed(script, "--list", path="/usr/bin:/bin")
    check(
        f"no pants on the PATH widens, and stderr says so ({lines}, {r.stderr!r})",
        rc == 0
        and sorted(lines) == sorted([*LINT, *ALWAYS, *ALL_TESTS])
        and "no `pants` on the PATH" in r.stderr,
    )

    git(root, "checkout", "-q", "main")
    got = listing(script)
    check(
        f"--changed with an empty diff: lint and the always-kept suites ({got})",
        got == (0, [*LINT, *ALWAYS]),
    )
    r = subprocess.run(
        ["bash", str(script), "--changed", "no-such-ref", "--list"],
        capture_output=True,
        text=True,
    )
    check(
        "--changed with an unknown base is refused, exit 2, naming it",
        r.returncode == 2 and "no-such-ref" in r.stderr and not r.stdout,
    )
    r = subprocess.run(
        ["bash", str(script), "--changed"], capture_output=True, text=True
    )
    check(
        "--changed with no value is refused, exit 2",
        r.returncode == 2 and "--changed needs a value" in r.stderr,
    )

REPO = ALL.parent.parent
r = subprocess.run(
    ["bash", str(ALL), "--list"], capture_output=True, text=True, cwd=REPO
)
check(
    "the real gate lists no suite under archive/",
    r.returncode == 0 and r.stdout and "archive/" not in r.stdout,
)
RETIRED = (
    "renbanana",
    "banabner",
    "galaxy-copycat",
    "copycat-scan",
    "lmd-hybrid-scan",
    "doppelganger_rank",
)
# The slow list is written by hand, so it can name a folder that has moved.
slow = subprocess.run(
    ["bash", str(ALL), "--list", "--group", "slow"],
    capture_output=True,
    text=True,
    cwd=REPO,
)
check(
    "the slow group lists no suite of a retired finder",
    slow.returncode == 0
    and slow.stdout
    and not any(f"finders/{name}/" in slow.stdout for name in RETIRED),
)
for name in RETIRED:
    listed = subprocess.run(
        ["git", "ls-files", f"finders/{name}"],
        capture_output=True,
        text=True,
        cwd=REPO,
    )
    check(
        f"{name} is archived with a README and no file of it is left in finders/ "
        f"(git ls-files exit {listed.returncode}, stderr: {listed.stderr[-200:]})",
        listed.returncode == 0
        and (REPO / "archive" / "finders" / name / "README.md").is_file()
        and not listed.stdout,
    )

finish()
