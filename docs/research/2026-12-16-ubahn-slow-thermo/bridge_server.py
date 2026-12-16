"""The local end of the Penpa+ bridge (2026-12-16). It serves
`ubahn-bridge.js` at `/ubahn-bridge.js`, read from disk on each request,
which the loader userscript `ubahn-bridge.user.js` runs on every page load;
that code posts the board it reads from Penpa+'s `pu` to `/board`, and this
server solves it with `thermo_solve.solve` and answers with the result.

Each board and its answer are appended to `LOG/boards.jsonl` and the last one
is `LOG/latest.json`, so an agent asked to look reads that file. LOG is the
git-ignored `.scratch/ubahn-thermo/` unless `--log` names another: a unique
answer's edges are a solution, and solutions are never published.

    uv run bridge_server.py [--port 8765] [--log DIR]
"""

import argparse
import json
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# isort: split
import thermo_solve

SOLVE_LOCK = threading.Lock()


def make_handler(log_dir):
    class Handler(BaseHTTPRequestHandler):
        def _reply(self, code, payload):
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/ping":
                self._reply(200, {"ok": True})
            elif self.path == "/ubahn-bridge.js":
                # Read from disk on every request: the loader userscript runs
                # whatever is here, so an edit reaches the page on a reload.
                body = (HERE / "ubahn-bridge.js").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self._reply(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/board":
                self._reply(404, {"error": "not found"})
                return
            try:
                board = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                with SOLVE_LOCK:
                    limits = {}
                    if isinstance(board.get("cap"), int) and board["cap"] > 0:
                        limits["cap"] = board["cap"]
                    if (
                        isinstance(board.get("seconds"), (int, float))
                        and board["seconds"] > 0
                    ):
                        limits["time_limit"] = float(board["seconds"])
                    result = thermo_solve.solve(board, **limits)
            except Exception as error:  # the page shows the error; the server stays up
                traceback.print_exc()
                self._reply(500, {"error": f"{type(error).__name__}: {error}"})
                return
            entry = {
                "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "board": board,
                "result": result,
            }
            with (log_dir / "boards.jsonl").open("a") as log:
                log.write(json.dumps(entry) + "\n")
            (log_dir / "latest.json").write_text(json.dumps(entry, indent=1))
            print(
                f"{entry['at']} thermos={result['thermos']} givens={result['givens']} "
                f"count={result.get('count')} ({result.get('count_status', result['status'])}) "
                f"{result['seconds']}s",
                flush=True,
            )
            self._reply(200, result)

        def log_message(self, *args):
            pass

    return Handler


def main(argv):
    parser = argparse.ArgumentParser(prog="bridge_server")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--log", type=Path, default=HERE.parents[2] / ".scratch" / "ubahn-thermo"
    )
    args = parser.parse_args(argv)
    args.log.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(args.log))
    print(f"listening on http://localhost:{args.port}, log {args.log}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main(sys.argv[1:])
