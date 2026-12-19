"""The receiver of the solver bridge (spec #253): the Penpa+ page posts a
board here, and the genre it names solves it.

    uv run finders/penpa_bridge/bridge_server.py [--port 8765] [--log DIR]

`GET /ping` answers `{"ok": true}`. `POST /solve` takes a JSON object:

- `genre`: a key of `GENRES`;
- `action`: one of that genre's `ACTIONS`;
- `board`: the board as the card reads it from the page;
- `cap` (a positive integer) and `seconds` (a positive number, the limit of
  each solver run), both optional: the genre's defaults hold without them.

It answers with the genre's result, or `{"error": ...}`: 400 for a request it
refuses, 500 when the solve fails. One solve runs at a time.

Each board and its answer are appended to `LOG/boards.jsonl` and the last one
is `LOG/latest.json`, so an agent asked to look reads that file. LOG is the
git-ignored `.scratch/penpa-bridge/` unless `--log` names another: a unique
answer's edges are a solution, and solutions are never published.

`--port 0` takes a free port; the first line printed names it.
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
sys.path.insert(0, str(HERE.parent / "ubahn"))
# isort: split
import thermo_solve

GENRES = {thermo_solve.GENRE: thermo_solve}
SOLVE_LOCK = threading.Lock()


class Refused(Exception):
    """A request the receiver does not take; the message says why."""


def read_request(body):
    """(genre, action, board, the solve's limits) of a `/solve` body."""
    try:
        request = json.loads(body)
    except ValueError as error:
        raise Refused(f"the body is not JSON: {error}") from error
    if not isinstance(request, dict):
        raise Refused("the body is not a JSON object")
    genre, action = request.get("genre"), request.get("action")
    if not isinstance(genre, str) or genre not in GENRES:
        raise Refused(f"unknown genre {genre!r}; known: {', '.join(GENRES)}")
    actions = GENRES[genre].ACTIONS
    if not isinstance(action, str) or action not in actions:
        raise Refused(f"unknown action {action!r}; known: {', '.join(actions)}")
    board = request.get("board")
    if not isinstance(board, dict):
        raise Refused("`board` is not a JSON object")
    limits = {}
    if "cap" in request:
        cap = request["cap"]
        if type(cap) is not int or cap <= 0:
            raise Refused(f"`cap` is not a positive integer: {cap!r}")
        limits["cap"] = cap
    if "seconds" in request:
        seconds = request["seconds"]
        if type(seconds) not in (int, float) or not seconds > 0:
            raise Refused(f"`seconds` is not a positive number: {seconds!r}")
        limits["time_limit"] = float(seconds)
    return genre, action, board, limits


def write_log(log_dir, entry):
    with (log_dir / "boards.jsonl").open("a") as log:
        log.write(json.dumps(entry) + "\n")
    (log_dir / "latest.json").write_text(json.dumps(entry, indent=1))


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
            else:
                self._reply(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/solve":
                self._reply(404, {"error": "not found"})
                return
            try:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                genre, action, board, limits = read_request(body)
                with SOLVE_LOCK:
                    result = GENRES[genre].ACTIONS[action](board, **limits)
                    entry = {
                        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                        "genre": genre,
                        "action": action,
                        "board": board,
                        "result": result,
                    }
                    write_log(log_dir, entry)
            except Refused as refusal:
                self._reply(400, {"error": str(refusal)})
                return
            except Exception as error:  # the page shows the error; the server stays up
                traceback.print_exc()
                self._reply(500, {"error": f"{type(error).__name__}: {error}"})
                return
            print(
                f"{entry['at']} {genre} {action} {result.get('status')} "
                f"count={result.get('count')} {result.get('seconds')}s",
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
        "--log", type=Path, default=HERE.parents[1] / ".scratch" / "penpa-bridge"
    )
    args = parser.parse_args(argv)
    args.log.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(args.log))
    print(
        f"listening on http://localhost:{server.server_address[1]}, log {args.log}",
        flush=True,
    )
    server.serve_forever()


if __name__ == "__main__":
    main(sys.argv[1:])
