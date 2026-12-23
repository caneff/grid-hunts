"""The Pants lock holds the versions uv.lock holds.

`pants test` runs the suites on `3rdparty/python-default.lock`, which Pants
resolves apart from uv.lock. A package at another version there is a suite run
on code `uv run` does not run, so the two must agree: every package the Pants
lock holds is in uv.lock at the same version, and `sudoku-kit` at the same
commit, and every package uv.lock holds is in the Pants lock, but the dev tools
that `just pants-lock` leaves out.

    uv run pytest tests/test_pants_lock.py
"""

import re
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FIX = "run `just pants-lock`, then commit 3rdparty/"
NOT_IN_PANTS = {"ruff", "ty"}  # `uv export --no-emit-package` in `just pants-lock`


def norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def versions(lock_text):
    """`{package: {(version, git commit or None), ...}}` of a uv-format lock."""
    held = {}
    for package in tomllib.loads(lock_text)["package"]:
        if "virtual" in package["source"]:  # the lock's own root, not a package
            continue
        git = package["source"].get("git", "")
        commit = git.rsplit("#", 1)[-1] if "#" in git else None
        held.setdefault(norm(package["name"]), set()).add((package["version"], commit))
    return held


def disagreements(uv_lock_text, pants_lock_text):
    uv, pants = versions(uv_lock_text), versions(pants_lock_text)
    out = [
        f"{name} is in uv.lock and not in the Pants lock"
        for name in sorted(uv.keys() - pants.keys() - NOT_IN_PANTS)
    ]
    for name, held in sorted(pants.items()):
        if name not in uv:
            out.append(f"{name} is in the Pants lock and not in uv.lock")
        elif held != uv[name]:
            out.append(
                f"{name}: uv.lock holds {sorted(uv[name], key=str)}, "
                f"the Pants lock {sorted(held, key=str)}"
            )
    return out


def test_the_pants_lock_holds_the_versions_uv_lock_holds():
    bad = disagreements(
        (REPO / "uv.lock").read_text(),
        (REPO / "3rdparty/python-default.lock").read_text(),
    )
    assert not bad, (
        "uv.lock and the Pants lock disagree; " + FIX + "\n" + "\n".join(bad)
    )


def lock(numpy, commit=None):
    """A uv-format lock of numpy and, with a commit, of sudoku-kit."""
    text = (
        f'[[package]]\nname = "numpy"\nversion = "{numpy}"\n'
        'source = { registry = "https://pypi.org/simple" }\n'
    )
    if commit:
        text += (
            '[[package]]\nname = "sudoku-kit"\nversion = "0.2.0"\n'
            f'source = {{ git = "https://github.com/x/sudoku-kit?rev={commit}#{commit}" }}\n'
        )
    return text


def test_a_differing_version_or_sudoku_kit_commit_is_named():
    assert disagreements(lock("2.4.6", "aaa"), lock("2.4.6", "aaa")) == []
    (numpy,) = disagreements(lock("2.4.6", "aaa"), lock("2.5.4", "aaa"))
    assert numpy.startswith("numpy:") and "2.4.6" in numpy and "2.5.4" in numpy
    (kit,) = disagreements(lock("2.4.6", "aaa"), lock("2.4.6", "bbb"))
    assert kit.startswith("sudoku-kit:") and "aaa" in kit and "bbb" in kit


def test_a_package_only_uv_lock_holds_is_named():
    (added,) = disagreements(lock("2.4.6", "aaa"), lock("2.4.6"))
    assert added == "sudoku-kit is in uv.lock and not in the Pants lock"
    assert disagreements(lock("2.4.6"), lock("2.4.6", "aaa")) == [
        "sudoku-kit is in the Pants lock and not in uv.lock"
    ]
