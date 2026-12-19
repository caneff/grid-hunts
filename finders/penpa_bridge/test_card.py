"""The card in real Penpa+ under Playwright (#255): serves the pinned
penpa-edit commit's `docs/` from `node_modules`, starts the receiver and runs
`card.browser.mjs`. It downloads nothing; a missing or stale install fails,
naming the one-time command.

    uv run finders/penpa_bridge/test_card.py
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
from cli_checks import check, finish

MODULES = HERE / "node_modules"
INSTALL = (
    "npm ci --prefix finders/penpa_bridge && "
    "finders/penpa_bridge/node_modules/.bin/playwright install chromium"
)


def installed():
    """Whether node_modules holds what package.json pins."""
    wanted = json.loads((HERE / "package.json").read_text())["devDependencies"]
    try:
        have = json.loads((MODULES / ".package-lock.json").read_text())["packages"]
        return (
            have["node_modules/playwright"]["version"] == wanted["playwright"]
            and have["node_modules/penpa-edit"]["resolved"] == wanted["penpa-edit"]
        )
    except (OSError, KeyError):
        return False


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def free_port():
    """A port with nothing on it, for the receiver the test starts later."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def main():
    if not installed():
        check(f"the card test's tools are installed; run once: {INSTALL}", False)
        finish()
    docs = MODULES / "penpa-edit" / "docs"
    pages = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=docs))
    threading.Thread(target=pages.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        receiver = subprocess.Popen(
            [
                sys.executable,
                str(HERE / "bridge_server.py"),
                *("--port", "0", "--log", str(Path(tmp) / "log")),
            ],
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            line = receiver.stdout.readline()
            run = subprocess.run(
                ["node", "--test", "--test-reporter=spec", HERE / "card.browser.mjs"],
                env={
                    **os.environ,
                    "PAGE_URL": f"http://127.0.0.1:{pages.server_address[1]}/",
                    "BRIDGE_URL": line.split("listening on ")[1].split(",")[0],
                    "INSTALL": INSTALL,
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
    print(run.stdout + run.stderr)
    check("the card works in the pinned fork's page", run.returncode == 0)
    finish()


if __name__ == "__main__":
    main()
