"""The bridge's receiver over HTTP (#254): the suite starts
`bridge_server.py` as a subprocess on a free port and posts made-up boards,
never one of Chris's drafts.

    uv run finders/penpa_bridge/test_bridge_server.py
"""

import json
import queue
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "hunt"))
sys.path.insert(0, str(HERE.parent / "ubahn"))
# isort: split
import thermo_solve
from cli_checks import check, finish

GENRE = "ubahn-slow-thermo"
# The strips above and left of the grid, from the outside in.
STRIPS = ("cross", "branch", "straight", "turn")
# An 8x8 board in Penpa+'s cell indices: 2 margin cells each side, then the
# four strips, so the first grid cell is at (6, 6) on a 16-wide table.
SIZE, NX0, G = 8, 16, 6


def number(line, at, strip):
    """The index of a number cell: row or column (`line` "r" or "c") `at`."""
    outer, along = 2 + STRIPS.index(strip), G + at
    x, y = (outer, along) if line == "r" else (along, outer)
    return x + y * NX0


def cell(row, col):
    return (G + col) + (G + row) * NX0


def board(*, thermo=(), givens=None, marks=None, mark_lines=()):
    """A board as the card sends it."""
    return {
        "nx": SIZE + 4,
        "ny": SIZE + 4,
        "nx0": NX0,
        "thermo": [list(t) for t in thermo],
        "number": {str(i): [str(v), 1, "1"] for i, v in (givens or {}).items()},
        "marks": {str(i): v for i, v in (marks or {}).items()},
        "mark_lines": [list(pair) for pair in mark_lines],
    }


# Every number of a 2x2 loop in the top-left corner: rows and columns 1 and 2
# hold 2 turns each, every other number is 0.
LOOP_GIVENS = {
    number(line, at, strip): 2 if strip == "turn" and at < 2 else 0
    for line in "rc"
    for at in range(SIZE)
    for strip in STRIPS
}
LOOP_EDGES = sorted(
    [
        [cell(0, 0), cell(0, 1)],
        [cell(0, 0), cell(1, 0)],
        [cell(0, 1), cell(1, 1)],
        [cell(1, 0), cell(1, 1)],
    ]
)
BORDER_CROSSES = {
    str(number(line, at, "cross")): 0 for line in "rc" for at in (0, SIZE - 1)
}


def post(url, body, path="solve"):
    """(HTTP status, decoded answer) of a POST."""
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    request = urllib.request.Request(
        f"{url}/{path}", data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


FORK = "https://chinstrap45.github.io"


def fetch(url, method="GET", headers=None, data=None):
    """(HTTP status, headers, body) of a request as a page sends it."""
    request = urllib.request.Request(
        url, data=data, headers=headers or {}, method=method
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def page_side(url):
    """What the page needs of the receiver: its modules, CORS and the
    private-network preflight."""
    status, headers, body = fetch(f"{url}/genres", headers={"Origin": FORK})
    check(
        f"the genres are listed to the fork's page (got {status} {body!r})",
        status == 200
        and json.loads(body) == {"genres": [GENRE]}
        and headers["Access-Control-Allow-Origin"] == FORK,
    )
    for path, source in (
        ("modules/main.mjs", HERE / "main.mjs"),
        ("modules/card.mjs", HERE / "card.mjs"),
        ("modules/marks.mjs", HERE / "marks.mjs"),
        ("modules/view.mjs", HERE / "view.mjs"),
        ("modules/settings.mjs", HERE / "settings.mjs"),
        ("modules/genre_pick.mjs", HERE / "genre_pick.mjs"),
        ("modules/tipdrag.mjs", HERE / "tipdrag.mjs"),
        (f"genres/{GENRE}.mjs", HERE.parent / "ubahn" / "thermo_page.mjs"),
    ):
        status, headers, body = fetch(f"{url}/{path}", headers={"Origin": FORK})
        check(
            f"{path} is served from disk as a module, never cached (got {status})",
            status == 200
            and body == source.read_bytes()
            and headers["Content-Type"].startswith("text/javascript")
            and headers["Cache-Control"] == "no-store"
            and headers["Access-Control-Allow-Origin"] == FORK,
        )
    for path in (
        "modules/card.test.mjs",
        "modules/bridge_server.py",
        "modules/../bridge_server.py",
        "genres/sudoku.mjs",
    ):
        status, _, _ = fetch(f"{url}/{path}")
        check(f"{path} is not served (got {status})", status == 404)
    preflight = {
        "Origin": FORK,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Private-Network": "true",
    }
    status, headers, _ = fetch(f"{url}/solve", "OPTIONS", preflight)
    check(
        f"the preflight lets the fork post to the local solver (got {status})",
        status == 204
        and headers["Access-Control-Allow-Origin"] == FORK
        and headers["Access-Control-Allow-Private-Network"] == "true"
        and "POST" in headers["Access-Control-Allow-Methods"]
        and "Content-Type" in headers["Access-Control-Allow-Headers"],
    )
    for origin in (
        "https://swaroopg92.github.io",
        "http://127.0.0.1:5000",
        "http://localhost:8000",
    ):
        status, headers, _ = fetch(f"{url}/ping", headers={"Origin": origin})
        check(
            f"{origin} is answered (got {status})",
            status == 200 and headers["Access-Control-Allow-Origin"] == origin,
        )
    for origin in (
        "https://example.com",
        "null",
        "https://chinstrap45.github.io.example.com",
    ):
        for method, path in (
            ("OPTIONS", "solve"),
            ("POST", "solve"),
            ("POST", "stop"),
            ("GET", "ping"),
        ):
            status, headers, _ = fetch(
                f"{url}/{path}",
                method,
                {"Origin": origin},
                b"{}" if method == "POST" else None,
            )
            check(
                f"{method} from {origin} is refused (got {status})",
                status == 403 and headers["Access-Control-Allow-Origin"] is None,
            )


def solve(url, sent, action="find_all", **limits):
    status, answer = post(
        url, {"genre": GENRE, "action": action, "board": sent, **limits}
    )
    check(f"{action} answers 200 (got {status}: {answer.get('error')})", status == 200)
    return answer


def is_one_network(edges):
    """Whether the edges join into one piece where no cell has one arm."""
    arms = {}
    for a, b in edges:
        arms.setdefault(a, []).append(b)
        arms.setdefault(b, []).append(a)
    if not arms or any(len(ends) < 2 for ends in arms.values()):
        return False
    reached, todo = set(), [next(iter(arms))]
    while todo:
        at = todo.pop()
        if at not in reached:
            reached.add(at)
            todo += arms[at]
    return reached == set(arms)


def check_and_show_one(url):
    """The `check` and `show_one` actions (#257)."""
    got = solve(url, board(givens=LOOP_GIVENS), "check", cap=1)
    check(
        f"check: the 2x2 loop is unique, whatever the cap (got {got})",
        (got.get("count"), got.get("count_status")) == (1, "exact")
        and "forced_numbers" not in got,
    )
    check(
        f"check: a unique answer carries its network (got {got.get('edges')})",
        sorted(got.get("edges", [])) == LOOP_EDGES,
    )
    got = solve(url, board(), "check")
    check(
        f"check: the empty 8x8 is not unique (got {got.get('count')})",
        (got.get("status"), got.get("count"), got.get("cap")) == ("found", 2, 2)
        and "edges" not in got,
    )
    clashing = board(marks={number("r", 0, "cross"): [1]})
    for action in ("check", "show_one"):
        got = solve(url, clashing, action)
        check(
            f"{action}: a clash has no network and is named (got {got})",
            got.get("status") == "infeasible"
            and got.get("clash") == ["marks r1 cross = 1"]
            and "edges" not in got,
        )
    got = solve(url, board(givens=LOOP_GIVENS), "show_one")
    check(
        f"show_one: the 2x2 loop's edges (got {got.get('edges')})",
        sorted(got.get("edges", [])) == LOOP_EDGES,
    )
    edge = [cell(3, 3), cell(3, 4)]
    got = solve(url, board(mark_lines=[edge]), "show_one")
    check(
        f"show_one: one network, holding the marked line (got {got.get('edges')})",
        is_one_network(got.get("edges", [])) and edge in got["edges"],
    )


def stop_a_run(url):
    """`POST /stop` cuts a running solve short (#258)."""
    status, answer = post(url, {}, "stop")
    check(
        f"stop with nothing running stops nothing (got {status} {answer})",
        (status, answer) == (200, {"stopping": 0}),
    )
    got = solve(url, board(givens=LOOP_GIVENS))
    check(
        f"an earlier stop leaves the next run alone (got {got})",
        got.get("stopped") is False and got.get("count_status") == "exact",
    )
    answers = []
    running = threading.Thread(
        target=lambda: answers.append(solve(url, board(), cap=10**7, seconds=60))
    )
    running.start()
    time.sleep(1)
    began = time.monotonic()
    status, answer = post(url, {}, "stop")
    check(
        f"stop reaches the run in hand (got {status} {answer})",
        (status, answer) == (200, {"stopping": 1}),
    )
    running.join(timeout=30)
    took = time.monotonic() - began
    check(f"the stopped run answers within a second (took {took:.2f}s)", took < 1)
    running.join()
    got = answers[0] if answers else {}
    check(
        f"it answers what was found, cut short (got {got.get('count')} "
        f"{got.get('count_status')})",
        got.get("stopped") is True
        and got.get("count_status") == "stopped"
        and got.get("count", 0) > 0
        and got.get("forced_complete") is False
        and got.get("possible_complete") is False
        and got.get("possible", {}).get(str(number("r", 0, "turn"))),
    )


def cut_after_the_count(sent, **cut):
    """`find_all` of a board in this process, every run after the first one cut:
    `stop=True` presses Stop then, `limit=True` leaves them no time."""
    stop, real, runs = threading.Event(), thermo_solve._run, []

    def run(*args, **kwargs):
        if runs:
            if cut.get("stop"):
                stop.set()
            if cut.get("limit"):
                kwargs["time_limit"] = 0.0
        runs.append(kwargs["mode"])
        return real(*args, **kwargs)

    thermo_solve._run = run
    try:
        return thermo_solve.solve(sent, stop=stop)
    finally:
        thermo_solve._run = real


def cuts():
    """The runs after the count, cut short: each by the time limit or Stop."""
    clashing = board(marks={number("r", 0, "cross"): [1]})
    for how in ("stop", "limit"):
        got = cut_after_the_count(clashing, **{how: True})
        check(
            f"{how}: the run naming a clash is cut, the verdict stands (got {got})",
            got["status"] == "infeasible"
            and "clash" not in got
            and got["stopped"] is (how == "stop"),
        )
    got = cut_after_the_count(board(), stop=True)
    crosses = {key: got["forced_numbers"].get(key) for key in BORDER_CROSSES}
    check(
        f"stop after the count: its networks still answer (got {got['count']})",
        got["stopped"] is True
        and got["count_status"] == "capped"
        and (got["forced_complete"], got["possible_complete"]) == (False, False)
        and crosses == BORDER_CROSSES
        and len(got["possible"]) == 64,
    )


def start(log, *args, script=HERE / "bridge_server.py"):
    """A receiver on a free port and its address."""
    server = subprocess.Popen(
        [
            sys.executable,
            str(script),
            *("--port", "0", "--log", str(log), *args),
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    line = server.stdout.readline()
    check(f"the receiver says where it listens ({line!r})", "http://" in line)
    return server, line.split("listening on ")[-1].split(",")[0]


def exit_code(server, seconds):
    """The receiver's exit status, or None if it is still up after `seconds`."""
    try:
        return server.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        return None


def idle_exit(log):
    """`--idle-exit`: up while requests come, gone after that long without."""
    limit = 2
    server, url = start(log, "--idle-exit", str(limit))
    try:
        for _ in range(8):  # twice the limit, a request every quarter of it
            time.sleep(limit / 4)
            fetch(f"{url}/ping")
        check("requests in time keep the receiver up", server.poll() is None)
        got = solve(url, board(), cap=10_000_000, seconds=limit + 1)
        check(
            f"a solve longer than the limit is answered (got {got.get('status')})",
            got.get("status") == "found" and got.get("seconds") > limit,
        )
        check(
            "the limit counts from the end of that solve",
            exit_code(server, limit / 2) is None,
        )
        # A connection that sends nothing is no request.
        with socket.create_connection(("127.0.0.1", int(url.rsplit(":", 1)[1]))):
            code = exit_code(server, limit * 4)
        check(f"the idle receiver exits cleanly (got {code})", code == 0)
    finally:
        server.kill()
        server.wait()


def copy_sources(root):
    """A copy of what the receiver loads, for a test to change on disk."""
    for name in (
        "penpa_bridge/bridge_server.py",
        "ubahn/thermo_solve.py",
        "ubahn/network.py",
        "ubahn/thermo.lp",
    ):
        (root / "finders" / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(HERE.parent / name, root / "finders" / name)
    return root / "finders"


def edit(path, old, new):
    """`old` becomes `new` in the file, by rename, as git writes one."""
    text = path.read_text()
    assert old in text, f"{old!r} is not in {path}"
    fresh = path.with_suffix(".new")
    fresh.write_text(text.replace(old, new, 1))
    fresh.replace(path)


def printed(server):
    """A queue of the lines the receiver prints from now on."""
    lines = queue.Queue()

    def read():
        for line in server.stdout:
            lines.put((time.monotonic(), line))

    threading.Thread(target=read, daemon=True).start()
    return lines


def next_line(lines, part, seconds=15):
    """(when, line) of the next line holding `part`, or (None, "") after
    `seconds`."""
    end = time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        try:
            when, line = lines.get(timeout=left)
        except queue.Empty:
            break
        if part in line:
            return when, line
    return None, ""


def restarted(lines, url):
    """Whether the receiver says it restarts, and then that it listens at
    `url` again."""
    _, line = next_line(lines, "restarting")
    return bool(line) and url in next_line(lines, "listening on")[1]


def cap_of(url):
    """The count cap the receiver's solver holds by default."""
    return solve(url, board()).get("cap")


def restart_on_new_code(root):
    """The receiver restarts itself, same pid and port, once a source it loaded
    changes on disk and nothing is in hand (#273)."""
    finders = copy_sources(root)
    script = finders / "penpa_bridge" / "bridge_server.py"
    genre = finders / "ubahn" / "thermo_solve.py"
    # A module a later "merge" deletes, along with its import.
    extra = finders / "ubahn" / "extra.py"
    extra.write_text("")
    edit(genre, "import network\n", "import extra\nimport network\n")
    server, url = start(root / "log", script=script)
    lines = printed(server)
    try:
        check("before any change, the cap is 50", cap_of(url) == 50)
        check(
            "an unchanged receiver does not restart",
            not next_line(lines, "restarting", 2)[1],
        )

        edit(genre, "COUNT_CAP = 50", "COUNT_CAP = 7")
        check("a changed genre module restarts it", restarted(lines, url))
        check("the new code solves, on the same port", cap_of(url) == 7)
        check("the same process serves it", server.poll() is None)

        for source in (finders / "ubahn" / "network.py", script):
            source.write_text(source.read_text() + "\n# merged\n")
            check(f"a changed {source.name} restarts it", restarted(lines, url))

        answers = []
        asks = [
            threading.Thread(
                target=lambda: answers.append(solve(url, board(), cap=10**7, seconds=2))
            )
            for _ in range(2)  # one running, one queued behind it
        ]
        for ask in asks:
            ask.start()
        time.sleep(1)
        edit(genre, "COUNT_CAP = 7", "COUNT_CAP = 9")
        for ask in asks:
            ask.join(timeout=60)
        answered = time.monotonic()
        check(
            f"a running and a queued solve are both answered, uncut (got {answers})",
            len(answers) == 2
            and all(
                a.get("cap") == 10**7
                and a.get("count", 0) > 0
                and a.get("stopped") is False
                for a in answers
            ),
        )
        when, _ = next_line(lines, "restarting")
        check(
            "it restarts only after both",
            when is not None and when > answered - 0.5,
        )
        next_line(lines, "listening on")
        check("then the newer code solves", cap_of(url) == 9)

        edit(genre, "COUNT_CAP = 9", "COUNT_CAP = (")
        check(
            "a source that does not compile is named and left alone",
            "SyntaxError" in next_line(lines, "not restarting")[1] and cap_of(url) == 9,
        )
        edit(genre, "COUNT_CAP = (", "COUNT_CAP = 11")
        check("once it compiles it restarts", restarted(lines, url))

        network = finders / "ubahn" / "network.py"
        kept = network.read_bytes()
        network.unlink()
        check(
            "with a module it imports gone it keeps serving, and says why",
            "network" in next_line(lines, "not restarting")[1] and cap_of(url) == 11,
        )
        check("it says so once", not next_line(lines, "not restarting", 2)[1])
        network.write_bytes(kept)

        edit(genre, "import extra\n", "")
        extra.unlink()
        check("a module gone along with its import restarts it", restarted(lines, url))

        until = time.monotonic() + 3
        while time.monotonic() < until:
            genre.write_text(genre.read_text() + "#")
            time.sleep(0.2)
        check(
            "it does not restart while a source is still changing",
            not next_line(lines, "restarting", 0.1)[1],
        )
        check("and restarts once it has settled", restarted(lines, url))

        genre.write_text(genre.read_text() + "\n# merged\n")
        until, pings = time.monotonic() + 3, set()
        while time.monotonic() < until:
            pings.add(fetch(f"{url}/ping")[0])
            time.sleep(0.1)
        check(
            f"nor while connections keep arriving (got {pings})",
            pings == {200} and not next_line(lines, "restarting", 0.1)[1],
        )
        check("and restarts once they stop", restarted(lines, url))

        script.unlink()
        check(
            "with its own script gone it keeps serving",
            "not restarting" in next_line(lines, "restarting")[1] and cap_of(url) == 11,
        )
    finally:
        server.kill()
        server.wait()


def restart_keeps_the_idle_clock(root):
    """A restart is no request: `--idle-exit` still counts from the last one."""
    limit = 6
    finders = copy_sources(root)
    script = finders / "penpa_bridge" / "bridge_server.py"
    server, url = start(root / "log", "--idle-exit", str(limit), script=script)
    lines = printed(server)
    try:
        fetch(f"{url}/ping")
        asked = time.monotonic()
        time.sleep(limit / 2)
        script.write_text(script.read_text() + "\n# merged\n")
        check("it restarts while idle", restarted(lines, url))
        code = exit_code(server, limit * 3)
        took = time.monotonic() - asked
        check(
            f"then exits {limit}s after the last request (got {code} after "
            f"{took:.1f}s)",
            code == 0 and took < limit * 1.4,
        )
    finally:
        server.kill()
        server.wait()


def install_files():
    """The systemd unit and the Windows link that starts it."""
    unit = (HERE / "penpa-bridge.service").read_text().splitlines()
    for line in ("MemoryMax=512M", "Restart=on-failure"):
        check(f"the unit has {line}", line in unit)
    command = shlex.split(
        next((u for u in unit if u.startswith("ExecStart=")), "ExecStart=")[10:]
    )
    after = command[
        next((i + 1 for i, w in enumerate(command) if "bridge_server" in w), 0) :
    ]
    check(
        f"the unit sets 30 idle minutes (got {after})", after == ["--idle-exit", "1800"]
    )
    link = (HERE / "penpa-bridge-protocol.reg").read_bytes()
    check(
        "the registry file maps penpa-bridge:// to the unit's start",
        link.startswith(b"Windows Registry Editor Version 5.00\r\n")
        and b"[HKEY_CURRENT_USER\\Software\\Classes\\penpa-bridge]" in link
        and b'"URL Protocol"=""' in link
        and b'@="wsl.exe systemctl --user start penpa-bridge"' in link,
    )


def run(url, log):
    with urllib.request.urlopen(f"{url}/ping", timeout=60) as response:
        check("ping answers", json.load(response) == {"ok": True})

    page_side(url)

    got = solve(url, board(givens=LOOP_GIVENS))
    check(
        f"2x2 loop: 1 network, exact (got {got.get('count')} {got.get('count_status')})",
        (got.get("count"), got.get("count_status")) == (1, "exact"),
    )
    check(
        f"2x2 loop: 4 forced edges (got {got.get('forced_edges')})",
        sorted(got.get("forced_edges", [])) == LOOP_EDGES,
    )
    check(
        "2x2 loop: find all carries the unique network",
        sorted(got.get("edges", [])) == LOOP_EDGES,
    )
    check(
        "2x2 loop: forced numbers and ranges are complete",
        got.get("forced_complete") is True and got.get("possible_complete") is True,
    )
    entry = json.loads((log / "latest.json").read_text())
    check(
        "the board and its answer are logged",
        (entry["genre"], entry["action"], entry["result"]) == (GENRE, "find_all", got)
        and entry["board"] == board(givens=LOOP_GIVENS),
    )
    check("the log keeps a line per board", (log / "boards.jsonl").is_file())

    # A thermometer whose bulb is 2 and next number 0, with an unrelated given.
    bulb, tip = number("r", 0, "turn"), number("r", 1, "turn")
    got = solve(
        url,
        board(
            thermo=[[bulb, tip]],
            givens={bulb: 2, tip: 0, number("r", 4, "straight"): 0},
        ),
    )
    check(f"clash: infeasible (got {got.get('status')})", got["status"] == "infeasible")
    check(
        f"clash names the thermometer and the two givens (got {got.get('clash')})",
        sorted(got.get("clash", []))
        == [
            "given r1 turn = 2",
            "given r2 turn = 0",
            "thermometer 1 (r1 turn to r2 turn)",
        ],
    )

    got = solve(url, board())
    check(
        f"empty 8x8: 50+ (got {got.get('count')} {got.get('count_status')})",
        (got.get("count"), got.get("count_status"), got.get("cap"))
        == (50, "capped", 50),
    )
    check(
        f"empty 8x8: the 4 border crosses forced (got {got.get('forced_numbers')})",
        got.get("forced_numbers") == BORDER_CROSSES and got.get("forced_edges") == [],
    )
    turns = str(number("r", 0, "turn"))
    check(
        "empty 8x8: the top row's turns have several values",
        len(got["possible"][turns]) > 1,
    )

    edge = [cell(3, 3), cell(3, 4)]
    got = solve(url, board(marks={number("r", 0, "turn"): [4]}, mark_lines=[edge]))
    check(
        f"a marked number narrows its cell (got {got['possible'].get(turns)})",
        got["possible"].get(turns) == [4] and got["forced_numbers"].get(turns) == 4,
    )
    check("a marked line is held", edge in got.get("forced_edges", []))

    got = solve(url, board(marks={number("r", 0, "cross"): [1]}))
    check(
        f"a clashing number mark is named (got {got.get('clash')})",
        got["status"] == "infeasible" and got.get("clash") == ["marks r1 cross = 1"],
    )
    check_and_show_one(url)
    stop_a_run(url)

    got = solve(url, board(givens=LOOP_GIVENS, mark_lines=[edge]))
    check(
        f"a clashing line mark is named (got {got.get('clash')})",
        "line mark r4c4-r4c5" in got.get("clash", []),
    )

    got = solve(url, board(), cap=3)
    check(
        f"cap 3 is honoured (got {got.get('count')} {got.get('count_status')})",
        (got.get("count"), got.get("count_status"), got.get("cap")) == (3, "capped", 3),
    )
    got = solve(url, board(), seconds=1e-6)
    check(
        f"a microsecond per run is honoured (got {got.get('count_status')})",
        got.get("count_status") == "timeout",
    )

    ask = {"genre": GENRE, "action": "find_all", "board": board()}
    for name, body, reason in (
        ("an unknown genre", {**ask, "genre": "sudoku"}, "unknown genre 'sudoku'"),
        ("an unknown action", {**ask, "action": "guess"}, "unknown action 'guess'"),
        ("a missing board", {**ask, "board": None}, "board"),
        ("a cap of 0", {**ask, "cap": 0}, "cap"),
        ("seconds as text", {**ask, "seconds": "20"}, "seconds"),
        ("a body that is no JSON", b"{", "JSON"),
        ("a body that is no object", [1], "JSON object"),
    ):
        status, answer = post(url, body)
        check(
            f"{name} is refused (got {status}: {answer.get('error')!r})",
            status == 400 and reason in answer.get("error", ""),
        )


def main():
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "log"
        server, url = start(log)
        try:
            if "http://" in url:
                run(url, log)
        finally:
            server.kill()
            server.wait()
        idle_exit(log)
        restart_on_new_code(Path(tmp) / "restart")
        restart_keeps_the_idle_clock(Path(tmp) / "idle")
    install_files()
    cuts()
    finish()


if __name__ == "__main__":
    main()
