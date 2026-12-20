"""The receiver of the solver bridge (spec #253): the Penpa+ page posts a
board here, and the genre it names solves it.

    uv run finders/penpa_bridge/bridge_server.py [--port 8765] [--log DIR]
        [--idle-exit SECONDS]

`GET /ping` answers `{"ok": true}`. The page loads its code from here, read
from disk each time: `GET /modules/NAME.mjs` (the shell's, `MODULES`),
`GET /genres` (the genre names) and `GET /genres/NAME.mjs` (that genre's page
module). A request from a page is answered only for Chris's two Penpa+ hosts
and a local page (`ALLOWED_ORIGIN`), with the CORS and private-network
headers its browser asks for; any other origin gets 403, so no other site can
make this solver run.

`POST /solve` takes a JSON object:

- `genre`: a key of `GENRES`;
- `action`: one of that genre's `ACTIONS`;
- `board`: the board as the card reads it from the page;
- `cap` (a positive integer) and `seconds` (a positive number, the limit of
  each solver run), both optional: the genre's defaults hold without them.

It answers with the genre's result, or `{"error": ...}`: 400 for a request it
refuses, 500 when the solve fails. One solve runs at a time.

`POST /stop` cuts short every solve in hand, running or waiting its turn, and
answers `{"stopping": N}`, their number. Each of those `/solve` requests then
answers what its genre had found.

Each board and its answer are appended to `LOG/boards.jsonl` and the last one
is `LOG/latest.json`, so an agent asked to look reads that file. LOG is the
git-ignored `.scratch/penpa-bridge/` unless `--log` names another: a unique
answer's edges are a solution, and solutions are never published.

`--port 0` takes a free port; the first line printed names it.

`--idle-exit SECONDS` ends the receiver, with status 0, once that long has
passed with no request in hand; without it, it runs until stopped.
`penpa-bridge.service` sets it (AGENTS.md has the install).

Once a Python source it loaded from the repo changes on disk, and no request is
in hand, the receiver restarts itself: the same process, arguments and port,
and the idle time still counted from the last request. While the code on disk
does not load (this script gone, say), it keeps serving and prints why.
"""

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "ubahn"))
# isort: split
import thermo_solve

GENRES = {thermo_solve.GENRE: thermo_solve}
SOLVE_LOCK = threading.Lock()
# How long, in seconds, no connection must arrive before the receiver looks at
# its sources.
TICK = 0.5
# What a restart hands its next self: the listening socket's descriptor and when
# the last request ended (the monotonic clock survives an exec).
CARRIED = "PENPA_BRIDGE_CARRIED"
# Run a script's top level as a start of it would, without its `__main__` part.
LOAD = """import os, runpy, sys
sys.path[0] = os.path.dirname(sys.argv[1])
runpy.run_path(sys.argv[1])"""
MODULES = {
    name: HERE / name
    for name in (
        "main.mjs",
        "view.mjs",
        "card.mjs",
        "marks.mjs",
        "settings.mjs",
        "genre_pick.mjs",
        "tipdrag.mjs",
    )
}
# Penpa+ on the fork and upstream (whose links Chris's browser forwards to the
# fork), and a page served from this box, as the card's test serves one.
ALLOWED_ORIGIN = re.compile(
    r"https://(chinstrap45|swaroopg92)\.github\.io"
    r"|http://(localhost|127\.0\.0\.1)(:\d+)?"
)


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


class Activity:
    """The requests in hand, and when the last one ended."""

    def __init__(self, last=None):
        self.lock = threading.Lock()
        self.in_hand, self.last = 0, time.monotonic() if last is None else last

    def count(self, step):
        with self.lock:
            self.in_hand += step
            self.last = time.monotonic()

    def idle_for(self):
        with self.lock:
            return 0 if self.in_hand else time.monotonic() - self.last


def read_source(path):
    """The file's bytes, or None when it cannot be read."""
    try:
        return path.read_bytes()
    except OSError:
        return None


class Sources:
    """The repo's Python sources this process has loaded, and its genres' ASP
    programs, watched on disk.
    Make one as soon as the imports are done: a file is read as loaded when it
    is first noted."""

    def __init__(self):
        self.loaded, self.seen, self.refused = {}, {}, None
        self.note()

    def note(self):
        """Read the sources imported since the last note."""
        for module in list(sys.modules.values()):
            path = Path(getattr(module, "__file__", None) or "")
            if (
                path.suffix == ".py"
                and path.is_relative_to(REPO)
                and "site-packages" not in path.parts
                and path not in self.loaded
            ):
                self.loaded[path] = read_source(path)
        for genre in GENRES.values():  # the genre's ASP programs
            for path in genre.PROGRAMS:
                if path not in self.loaded:
                    self.loaded[path] = read_source(path)

    def changed(self):
        """Whether to restart: some source differs from what was loaded, has
        stayed so since the last look (not halfway through a merge), and the
        receiver on disk still loads. When it does not, say why, once for each
        state of the files."""
        self.note()
        now = {path: read_source(path) for path in self.loaded}
        before, self.seen = self.seen, now
        if now == self.loaded or now != before or now == self.refused:
            return False
        why = load_failure()
        if why is None:
            return True
        self.refused = now
        print(f"source changed, not restarting: {why}", flush=True)
        return False


def load_failure():
    """None when a fresh interpreter can import this script and all it imports,
    else the last line of its error (a deleted file, a syntax error, a package
    the environment lacks)."""
    probe = subprocess.run(
        [sys.executable, "-B", "-c", LOAD, __file__], capture_output=True, text=True
    )
    if probe.returncode == 0:
        return None
    lines = probe.stderr.strip().splitlines()
    return lines[-1] if lines else f"exit status {probe.returncode}"


class Server(ThreadingHTTPServer):
    """One that can take over a listening socket, and notes a quiet tick."""

    timeout = TICK
    quiet = False

    def __init__(self, port, handler, listening=None):
        super().__init__(
            ("127.0.0.1", port), handler, bind_and_activate=listening is None
        )
        if listening is not None:
            self.socket.close()
            self.socket = socket.socket(fileno=listening)
            self.socket.set_inheritable(False)
            self.server_address = self.socket.getsockname()

    def handle_timeout(self):
        self.quiet = True


def restart(server, activity):
    """Replace this process by a fresh one of itself, on the same socket. A
    connection that arrives meanwhile waits in the socket's queue."""
    print("source changed, restarting", flush=True)
    server.socket.set_inheritable(True)
    carried = f"{server.socket.fileno()} {activity.last}"
    os.execve(
        sys.executable,
        [sys.executable, *sys.orig_argv[1:]],
        {**os.environ, CARRIED: carried},
    )


def serve(server, activity, idle_limit, sources):
    """Answer requests until `idle_limit` seconds (None: never) pass with none;
    restart when the sources change with none in hand. Connections are accepted
    on this thread, so none can arrive between that check and the restart."""
    while True:
        server.quiet = False
        server.handle_request()
        idle = activity.idle_for()  # 0 while a request is in hand
        if idle_limit and idle >= idle_limit:
            return
        if server.quiet and idle and sources.changed():
            restart(server, activity)


def make_handler(log_dir, activity):
    # The Stop event of each solve in hand.
    stops, stops_lock = set(), threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        # A request is one once its first line has arrived: a connection that
        # sends nothing does not keep an idle receiver up.
        def handle_one_request(self):
            self.counted = False
            try:
                super().handle_one_request()
            finally:
                if self.counted:
                    activity.count(-1)

        def parse_request(self):
            self.counted = True
            activity.count(1)
            return super().parse_request()

        def _send(self, code, body=b"", content_type=None, headers=()):
            self.send_response(code)
            origin = self.headers["Origin"]
            if origin and ALLOWED_ORIGIN.fullmatch(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            if content_type:
                self.send_header("Content-Type", content_type)
            for name, value in headers:
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _reply(self, code, payload):
            self._send(code, json.dumps(payload).encode(), "application/json")

        def _refused_origin(self):
            """Answer 403 to a page of another site; True when it did."""
            origin = self.headers["Origin"]
            if origin is None or ALLOWED_ORIGIN.fullmatch(origin):
                return False
            self._reply(403, {"error": f"not answered for {origin}"})
            return True

        def do_OPTIONS(self):
            if self._refused_origin():
                return
            self._send(
                204,
                headers=(
                    ("Access-Control-Allow-Methods", "GET, POST"),
                    ("Access-Control-Allow-Headers", "Content-Type"),
                    ("Access-Control-Allow-Private-Network", "true"),
                ),
            )

        def do_GET(self):
            if self._refused_origin():
                return
            folder, _, name = self.path.lstrip("/").partition("/")
            module = None
            if folder == "modules":
                module = MODULES.get(name)
            elif folder == "genres" and name.endswith(".mjs"):
                genre = GENRES.get(name.removesuffix(".mjs"))
                module = genre and genre.PAGE_MODULE
            if module:
                self._send(
                    200,
                    module.read_bytes(),
                    "text/javascript; charset=utf-8",
                    (("Cache-Control", "no-store"),),
                )
            elif self.path == "/ping":
                self._reply(200, {"ok": True})
            elif self.path == "/genres":
                self._reply(200, {"genres": list(GENRES)})
            else:
                self._reply(404, {"error": "not found"})

        def do_POST(self):
            if self._refused_origin():
                return
            if self.path == "/stop":
                with stops_lock:
                    for stop in stops:
                        stop.set()
                    stopping = len(stops)
                self._reply(200, {"stopping": stopping})
                return
            if self.path != "/solve":
                self._reply(404, {"error": "not found"})
                return
            try:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                genre, action, board, limits = read_request(body)
                stop = threading.Event()
                with stops_lock:
                    stops.add(stop)
                try:
                    with SOLVE_LOCK:
                        solve = GENRES[genre].ACTIONS[action]
                        result = solve(board, stop=stop, **limits)
                        entry = {
                            "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                            "genre": genre,
                            "action": action,
                            "board": board,
                            "result": result,
                        }
                        write_log(log_dir, entry)
                finally:
                    with stops_lock:
                        stops.discard(stop)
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
    parser.add_argument("--log", type=Path, default=REPO / ".scratch" / "penpa-bridge")
    parser.add_argument("--idle-exit", type=float, metavar="SECONDS")
    args = parser.parse_args(argv)
    args.log.mkdir(parents=True, exist_ok=True)
    carried = os.environ.pop(CARRIED, None)
    listening, last = None, None
    if carried:
        fd, ended = carried.split()
        listening, last = int(fd), float(ended)
    sources = Sources()
    activity = Activity(last)
    handler = make_handler(args.log, activity)
    server = Server(args.port, handler, listening)
    print(
        f"listening on http://localhost:{server.server_address[1]}, log {args.log}",
        flush=True,
    )
    serve(server, activity, args.idle_exit, sources)


if __name__ == "__main__":
    main(sys.argv[1:])
