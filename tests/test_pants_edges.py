"""Pants's edges, checked against the real tree: an edge Pants does not see is
a suite a narrowed run skips in silence. A `.py` name in a string resolves as
a path from the source's directory or the repo root; else to every file of that
name in the same finder folder (all must be reached); else to the files of that
name in other finder folders (one must be). A name no tracked file has is
skipped. Pants is required: with none on the PATH this fails, naming it.

    uv run pytest tests/test_pants_edges.py
"""

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent

KNOWN_EDGES = [
    (
        "finders/hunt/verified_io.py",
        "the shared hunt layer: ubahn's finder imports it, and halver_lockout's "
        "hunt through finders/halver/halver_hunt.py",
        [
            "finders/ubahn/test_ubahn_hunt.py",
            "finders/halver_lockout/test_spec_52_e2e.py",
        ],
        ["finders/hunt/test_minimizer.py", "finders/qqrr/test_model.py"],
    ),
    (
        "finders/halver/halver_brute.c",
        "the shared halver layer's C source, data of finders/halver",
        [
            "finders/halver_between/test_brute.py",
            "finders/halver_lockout/test_brute.py",
        ],
        ["finders/ubahn/test_ubahn_brute.py"],
    ),
    (
        "finders/ubahn/fixtures/ubahn-8x8-null-bahn.txt",
        "a finder's fixture is data of every Python file in its folder",
        ["finders/ubahn/test_penpa.py"],
        ["finders/hunt/test_minimizer.py"],
    ),
    (
        "finders/hunt/toy_finder.py",
        "test_toy_hunt.py starts it as a subprocess, which no import shows",
        ["finders/hunt/test_toy_hunt.py"],
        ["finders/hunt/test_minimizer.py"],
    ),
    (
        "finders/hunt/render.py",
        "ubahn imports `render` through finders/hunt on its sys.path, not "
        "counting_shaded's module of the same name",
        ["finders/ubahn/test_ubahn_hybrid_render.py"],
        ["finders/counting_shaded/test_counting_shaded.py"],
    ),
    (
        "docs/research/2026-10-13-uniqueness-engine-timing/README.md",
        "a research folder a suite reads by path is a target in "
        "docs/research/BUILD, so a change to it reruns that suite and no other",
        ["finders/engine_timing/test_time_uniqueness.py"],
        ["finders/ubahn/test_ubahn_time_engines.py"],
    ),
    (
        "docs/research/2026-12-13-ubahn-zero-all-given/zero_all.lp",
        "test_zero_all.py starts the research script that reads it",
        ["finders/ubahn/test_zero_all.py"],
        ["finders/engine_timing/test_time_uniqueness.py"],
    ),
    (
        "docs/research/counting_shaded/examples-verified.jsonl",
        "test_counting_shaded.py runs outside Pants and reads the folder by path",
        ["finders/counting_shaded/test_counting_shaded.py"],
        ["finders/ubahn/test_ubahn_time_engines.py"],
    ),
]

PY_NAME = re.compile(r"""["']([\w./-]*\w\.py)["']""")


def graph():
    with tempfile.TemporaryDirectory() as work:
        try:
            r = subprocess.run(
                ["pants", "dependencies", "--format=json", "finders::"],
                capture_output=True,
                text=True,
                cwd=REPO,
                stdin=subprocess.DEVNULL,
                env={**os.environ, "PANTS_WORKDIR": work},
            )
        except FileNotFoundError:
            sys.exit(
                "test_pants_edges.py: no `pants` on the PATH. The gate needs the "
                "Pants launcher: docs/pants.md says how to install it."
            )
    if r.returncode != 0:
        sys.exit(f"pants dependencies failed:\n{r.stderr}")
    return json.loads(r.stdout), r.stderr


def owner(deps, file):
    return next((a for a in deps if a.split(":")[0] == file), None)


def closure(deps, start):
    seen, todo = set(), [start]
    while todo:
        a = todo.pop()
        if a not in seen:
            seen.add(a)
            todo.extend(deps.get(a, []))
    return {a.split(":")[0] for a in seen}


def tracked(*patterns):
    out = subprocess.run(
        ["git", "ls-files", *patterns], capture_output=True, text=True, cwd=REPO
    )
    if out.returncode != 0:
        sys.exit(f"git ls-files {patterns} failed ({out.returncode}): {out.stderr}")
    return out.stdout.split()


def finder_folder(path):
    return "/".join(path.split("/")[:2])


def named(name, src, py_files):
    """The tracked files a `.py` name in `src` may mean, and whether every one
    must be reached (else any one): see the module docstring."""
    for path in (os.path.normpath(f"{src.rsplit('/', 1)[0]}/{name}"), name):
        if path in py_files:
            return [path], True
    same = [f for f in py_files if f.endswith(f"/{name}")]
    here = [f for f in same if finder_folder(f) == finder_folder(src)]
    return (here, True) if here else (same, False)


def imported(src):
    names = set()
    for node in ast.walk(ast.parse((REPO / src).read_text())):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


@pytest.fixture(scope="module")
def pants():
    """Pants's dependency graph of `finders/` and what it warned of."""
    return graph()


@pytest.fixture(scope="module")
def suite_files():
    listing = subprocess.run(
        ["bash", "tests/all.sh", "--list"], capture_output=True, text=True, cwd=REPO
    ).stdout.splitlines()
    return [w for line in listing for w in line.split() if w.startswith("finders/")]


@pytest.fixture(scope="module")
def py_files():
    return tracked("finders/*.py")


@pytest.fixture(scope="module")
def reached(pants, py_files):
    """Each owned finder source with the files its Pants closure holds."""
    deps = pants[0]
    owned = ((src, owner(deps, src)) for src in py_files)
    return {src: closure(deps, a) - {src} for src, a in owned if a is not None}


def test_every_gate_suite_has_a_pants_target(pants, suite_files):
    deps = pants[0]
    unowned = [f for f in suite_files if owner(deps, f) is None]
    assert suite_files and not unowned, (
        f"every one of the gate's {len(suite_files)} finder suites has a Pants "
        f"target (a folder with no BUILD file has none): {unowned or 'none missing'}"
    )


def test_no_import_is_ambiguous_to_pants(pants):
    ambiguous = [line for line in pants[1].splitlines() if "ambiguous" in line]
    assert not ambiguous, f"no import is ambiguous to Pants: {ambiguous}"


def test_every_first_party_import_is_a_dependency(reached, py_files):
    dropped = []
    for src, reach in reached.items():
        for module in sorted(imported(src)):
            same = [f for f in py_files if f.endswith(f"/{module}.py") and f != src]
            if same and not reach & set(same):
                dropped.append(f"{src}: import {module}")
    assert not dropped, (
        "every first-party module a finder source imports is a dependency of "
        f"it (a source root in pants.toml resolves it): {dropped}"
    )


def test_every_test_beside_a_conftest_reaches_it(reached, py_files):
    unloaded = []
    for src, reach in reached.items():
        conftest = f"{src.rsplit('/', 1)[0]}/conftest.py"
        is_test = src.rsplit("/", 1)[-1].startswith("test_")
        if is_test and conftest in py_files and conftest not in reach:
            unloaded.append(f"{src} -> {conftest}")
    assert not unloaded, (
        "every test beside a conftest.py reaches it (an `edges` entry in its "
        f"BUILD file): {unloaded}"
    )


def test_every_py_file_named_in_a_string_is_a_dependency(reached, py_files):
    missing = []
    for src, reach in reached.items():
        for name in sorted(set(PY_NAME.findall((REPO / src).read_text()))):
            targets, every = named(name, src, py_files)
            targets = [t for t in targets if t != src]
            if every:
                missing += [f"{src} -> {t}" for t in targets if t not in reach]
            elif targets and not reach & set(targets):
                missing.append(f"{src} -> one of {targets}")
    assert not missing, (
        "every .py file a finder source names in a string is a dependency of "
        f"it (an `edges` entry in its BUILD file): {missing}"
    )


@pytest.mark.parametrize(
    "file, why, must, must_not", KNOWN_EDGES, ids=[e[0] for e in KNOWN_EDGES]
)
def test_known_edge(pants, suite_files, file, why, must, must_not):
    deps = pants[0]
    selects = {s for s in suite_files if file in closure(deps, owner(deps, s) or s)}
    lost = [s for s in must if s not in selects]
    extra = [s for s in must_not if s in selects]
    assert not lost and not extra, (
        f"a change to {file} selects {must} and not {must_not} ({why}): "
        f"lost {lost or 'none'}, extra {extra or 'none'}"
    )
