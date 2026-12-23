"""The browser check's Playwright lookup (#189), offline: it reaches its usage
message with no install, and with none reachable it exits 3 naming the install
command. A stand-in `playwright` module proves where it looks; the live page is
never opened. Every run is in a throwaway checkout, so what the box has
installed changes nothing.

    uv run pytest finders/ubahn/test_penpa_browser_check.py
"""

import base64
import json
import shutil
import subprocess
import tempfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "penpa-browser-check.mjs"


def node(script, *args):
    return subprocess.run(
        ["node", str(script), *args], capture_output=True, text=True, timeout=60
    )


def checkout(root):
    """A throwaway git checkout holding only the script and a link file."""
    (root / "finders/ubahn").mkdir(parents=True)
    (root / "finders/penpa_bridge").mkdir(parents=True)
    (root / "finders/penpa_bridge/package.json").write_text(
        "{}"
    )  # so a worktree has the folder
    shutil.copy(SCRIPT, root / "finders/ubahn" / SCRIPT.name)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    packed = zlib.compressobj(wbits=-15)
    raw = packed.compress(json.dumps([0, ["1,2"]]).encode()) + packed.flush()
    link = root / "link.txt"
    link.write_text(f"https://example.invalid/#a={base64.b64encode(raw).decode()}")
    return root / "finders/ubahn" / SCRIPT.name, link


def fake_playwright(folder, message="STAND-IN LAUNCH"):
    module = folder / "node_modules/playwright"
    module.mkdir(parents=True)
    (module / "index.js").write_text(
        f"exports.chromium = {{ launch() {{ throw new Error('{message}') }} }}"
    )


def primary_and_worktree(tmp):
    """A primary checkout with one commit, and a linked worktree of it."""
    primary = Path(tmp).resolve() / "primary"
    _script, link = checkout(primary)
    git = ["git", "-C", str(primary), "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", "x"], check=True)
    tree = Path(tmp).resolve() / "tree"
    subprocess.run([*git, "worktree", "add", "-q", str(tree)], check=True)
    return primary, tree, link


def test_no_arguments_reaches_the_usage_message():
    with tempfile.TemporaryDirectory() as tmp:
        script, _link = checkout(Path(tmp).resolve())
        r = node(script)
        assert r.returncode == 2 and "usage:" in r.stderr, r.stderr
        assert "Cannot find" not in r.stderr, r.stderr


def test_no_install_reachable_names_the_install_command():
    with tempfile.TemporaryDirectory() as tmp:
        script, link = checkout(Path(tmp).resolve())
        r = node(script, str(link))
        assert r.returncode == 3, r.stderr
        assert f"npm ci --prefix {Path(tmp).resolve()}/finders/penpa_bridge" in r.stderr
        assert "playwright install chromium" in r.stderr
        assert not (Path(tmp) / "finders/penpa_bridge/node_modules").exists()


def test_outside_a_git_checkout_it_still_names_the_install_command():
    with tempfile.TemporaryDirectory() as tmp:
        script, link = checkout(Path(tmp).resolve())
        shutil.rmtree(Path(tmp) / ".git")
        r = node(script, str(link))
        assert r.returncode == 3 and "npm ci --prefix" in r.stderr, r.stderr


def test_a_broken_install_reports_its_own_error():
    with tempfile.TemporaryDirectory() as tmp:
        script, link = checkout(Path(tmp).resolve())
        module = Path(tmp) / "finders/penpa_bridge/node_modules/playwright"
        module.mkdir(parents=True)
        (module / "index.js").write_text("throw new Error('BROKEN INSTALL')")
        r = node(script, str(link))
        assert r.returncode == 3 and "BROKEN INSTALL" in r.stderr, r.stderr


def test_this_checkouts_install_is_used():
    with tempfile.TemporaryDirectory() as tmp:
        script, link = checkout(Path(tmp).resolve())
        fake_playwright(Path(tmp).resolve() / "finders/penpa_bridge")
        r = node(script, str(link))
        assert r.returncode != 0 and "STAND-IN LAUNCH" in r.stderr, r.stderr


def test_a_worktree_falls_back_to_the_primary_checkouts_install():
    with tempfile.TemporaryDirectory() as tmp:
        primary, tree, link = primary_and_worktree(tmp)
        # After the commit, so the worktree does not check the stand-in out.
        fake_playwright(primary / "finders/penpa_bridge")
        assert not (tree / "finders/penpa_bridge/node_modules").exists()
        r = node(tree / "finders/ubahn" / SCRIPT.name, str(link))
        assert r.returncode != 0 and "STAND-IN LAUNCH" in r.stderr, r.stderr


def test_a_worktrees_own_install_beats_the_primary_checkouts():
    with tempfile.TemporaryDirectory() as tmp:
        primary, tree, link = primary_and_worktree(tmp)
        fake_playwright(primary / "finders/penpa_bridge")
        fake_playwright(tree / "finders/penpa_bridge", "OWN LAUNCH")
        r = node(tree / "finders/ubahn" / SCRIPT.name, str(link))
        assert r.returncode != 0 and "OWN LAUNCH" in r.stderr, r.stderr
