"""The card in real Penpa+ under Playwright (#255): serves the `docs/` of the
two pinned penpa-edit commits from `node_modules` (with the desk's `addCard`
and, `-floating`, without), starts the receiver and runs `card.browser.mjs`. A
worktree with no `node_modules` uses the primary checkout's. It downloads
nothing; a missing or stale install fails, naming the one-time command.

    uv run pytest finders/penpa_bridge/test_card.py
"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "hunt"))
# isort: split
from test_bridge_server import start


def install_folder():
    """The folder whose install the test uses: this checkout's, else the primary's."""
    if (HERE / "node_modules").exists():
        return HERE
    git_dir = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=HERE,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return Path(git_dir).parent / "finders/penpa_bridge"


FOLDER = install_folder()
MODULES = FOLDER / "node_modules"
INSTALL = f"npm ci --prefix {FOLDER} && {MODULES}/.bin/playwright install chromium"


PINS = ("penpa-edit", "penpa-edit-floating")


def installed():
    """Whether node_modules holds what package.json pins."""
    wanted = json.loads((HERE / "package.json").read_text())["devDependencies"]
    try:
        have = json.loads((MODULES / ".package-lock.json").read_text())["packages"]
        return have["node_modules/playwright"]["version"] == wanted[
            "playwright"
        ] and all(
            have[f"node_modules/{pin}"]["resolved"] == wanted[pin] for pin in PINS
        )
    except (OSError, KeyError):
        return False


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(pin):
    """A server of one pinned commit's page."""
    docs = MODULES / pin / "docs"
    pages = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=docs))
    threading.Thread(target=pages.serve_forever, daemon=True).start()
    return pages


def url_of(pages):
    return f"http://127.0.0.1:{pages.server_address[1]}/"


def free_port():
    """A port with nothing on it, for the receiver the test starts later."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_the_card_test_s_tools_are_installed():
    if not installed():
        raise AssertionError(
            f"the card test's tools are not installed in {FOLDER}; run once: "
            f"{INSTALL} (a branch that changes package-lock.json installs its own)"
        )


def test_the_card_works_in_the_pinned_fork_s_pages():
    test_the_card_test_s_tools_are_installed()
    pages, floating = map(serve, PINS)
    with tempfile.TemporaryDirectory() as tmp:
        receiver, url = start(Path(tmp) / "log")
        try:
            run = subprocess.run(
                ["node", "--test", "--test-reporter=spec", HERE / "card.browser.mjs"],
                env={
                    **os.environ,
                    "PAGE_URL": url_of(pages),
                    "FLOATING_URL": url_of(floating),
                    "BRIDGE_URL": url,
                    "INSTALL": INSTALL,
                    "MODULES": str(MODULES),
                    "DOWN_PORT": str(free_port()),
                    "PYTHON": sys.executable,
                    "SERVER_LOG": str(Path(tmp) / "down-log"),
                },
                capture_output=True,
                text=True,
                timeout=240,
            )
        finally:
            receiver.kill()
            receiver.wait()
            pages.shutdown()
            floating.shutdown()
    print(run.stdout + run.stderr)
    assert run.returncode == 0, "the card works in the pinned fork's pages"
