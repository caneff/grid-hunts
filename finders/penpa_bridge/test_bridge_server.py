"""The bridge's receiver over HTTP (#254): the suite starts
`bridge_server.py` as a subprocess on a free port and posts made-up boards,
never one of Chris's drafts.

    uv run pytest finders/penpa_bridge/test_bridge_server.py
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
    assert (
        status == 200
        and json.loads(body) == {"genres": [GENRE]}
        and headers["Access-Control-Allow-Origin"] == FORK
    ), f"the genres are listed to the fork's page (got {status} {body!r})"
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
        assert (
            status == 200
            and body == source.read_bytes()
            and headers["Content-Type"].startswith("text/javascript")
            and headers["Cache-Control"] == "no-store"
            and headers["Access-Control-Allow-Origin"] == FORK
        ), f"{path} is served from disk as a module, never cached (got {status})"
    for path in (
        "modules/card.test.mjs",
        "modules/bridge_server.py",
        "modules/../bridge_server.py",
        "genres/sudoku.mjs",
    ):
        status, _, _ = fetch(f"{url}/{path}")
        assert status == 404, f"{path} is not served (got {status})"
    preflight = {
        "Origin": FORK,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Private-Network": "true",
    }
    status, headers, _ = fetch(f"{url}/solve", "OPTIONS", preflight)
    assert (
        status == 204
        and headers["Access-Control-Allow-Origin"] == FORK
        and headers["Access-Control-Allow-Private-Network"] == "true"
        and "POST" in headers["Access-Control-Allow-Methods"]
        and "Content-Type" in headers["Access-Control-Allow-Headers"]
    ), f"the preflight lets the fork post to the local solver (got {status})"
    for origin in (
        "https://swaroopg92.github.io",
        "http://127.0.0.1:5000",
        "http://localhost:8000",
    ):
        status, headers, _ = fetch(f"{url}/ping", headers={"Origin": origin})
        assert status == 200 and headers["Access-Control-Allow-Origin"] == origin, (
            f"{origin} is answered (got {status})"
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
            assert status == 403 and headers["Access-Control-Allow-Origin"] is None, (
                f"{method} from {origin} is refused (got {status})"
            )


def solve(url, sent, action="find_all", **limits):
    status, answer = post(
        url, {"genre": GENRE, "action": action, "board": sent, **limits}
    )
    assert status == 200, f"{action} answers 200 (got {status}: {answer.get('error')})"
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
    assert "http://" in line, f"the receiver says where it listens ({line!r})"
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
        assert server.poll() is None, "requests in time keep the receiver up"
        got = solve(url, board(), cap=10_000_000, seconds=limit + 1)
        assert got.get("status") == "found" and got.get("seconds") > limit, (
            f"a solve longer than the limit is answered (got {got.get('status')})"
        )
        assert exit_code(server, limit / 2) is None, (
            "the limit counts from the end of that solve"
        )
        # A connection that sends nothing is no request.
        with socket.create_connection(("127.0.0.1", int(url.rsplit(":", 1)[1]))):
            code = exit_code(server, limit * 4)
        assert code == 0, f"the idle receiver exits cleanly (got {code})"
    finally:
        server.kill()
        server.wait()


def copy_sources(root):
    """A copy of what the receiver loads, for a test to change on disk."""
    for name in (
        "penpa_bridge/bridge_server.py",
        "ubahn/thermo_solve.py",
        "ubahn/network.py",
        "ubahn/network.lp",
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
        assert cap_of(url) == 50, "before any change, the cap is 50"
        assert not next_line(lines, "restarting", 2)[1], (
            "an unchanged receiver does not restart"
        )

        edit(genre, "COUNT_CAP = 50", "COUNT_CAP = 7")
        assert restarted(lines, url), "a changed genre module restarts it"
        assert cap_of(url) == 7, "the new code solves, on the same port"
        assert server.poll() is None, "the same process serves it"

        for source in (
            finders / "ubahn" / "network.py",
            finders / "ubahn" / "network.lp",
            finders / "ubahn" / "thermo.lp",
            script,
        ):
            mark = "%" if source.suffix == ".lp" else "#"
            source.write_text(source.read_text() + f"\n{mark} merged\n")
            assert restarted(lines, url), f"a changed {source.name} restarts it"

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
        assert len(answers) == 2 and all(
            a.get("cap") == 10**7
            and a.get("count", 0) > 0
            and a.get("stopped") is False
            for a in answers
        ), f"a running and a queued solve are both answered, uncut (got {answers})"
        when, _ = next_line(lines, "restarting")
        assert when is not None and when > answered - 0.5, "it restarts only after both"
        next_line(lines, "listening on")
        assert cap_of(url) == 9, "then the newer code solves"

        edit(genre, "COUNT_CAP = 9", "COUNT_CAP = (")
        assert (
            "SyntaxError" in next_line(lines, "not restarting")[1] and cap_of(url) == 9
        ), "a source that does not compile is named and left alone"
        edit(genre, "COUNT_CAP = (", "COUNT_CAP = 11")
        assert restarted(lines, url), "once it compiles it restarts"

        network = finders / "ubahn" / "network.py"
        kept = network.read_bytes()
        network.unlink()
        assert (
            "network" in next_line(lines, "not restarting")[1] and cap_of(url) == 11
        ), "with a module it imports gone it keeps serving, and says why"
        assert not next_line(lines, "not restarting", 2)[1], "it says so once"
        network.write_bytes(kept)

        edit(genre, "import extra\n", "")
        extra.unlink()
        assert restarted(lines, url), "a module gone along with its import restarts it"

        until = time.monotonic() + 3
        while time.monotonic() < until:
            genre.write_text(genre.read_text() + "#")
            time.sleep(0.2)
        assert not next_line(lines, "restarting", 0.1)[1], (
            "it does not restart while a source is still changing"
        )
        assert restarted(lines, url), "and restarts once it has settled"

        genre.write_text(genre.read_text() + "\n# merged\n")
        until, pings = time.monotonic() + 3, set()
        while time.monotonic() < until:
            pings.add(fetch(f"{url}/ping")[0])
            time.sleep(0.1)
        assert pings == {200} and not next_line(lines, "restarting", 0.1)[1], (
            f"nor while connections keep arriving (got {pings})"
        )
        assert restarted(lines, url), "and restarts once they stop"

        script.unlink()
        assert (
            "not restarting" in next_line(lines, "restarting")[1] and cap_of(url) == 11
        ), "with its own script gone it keeps serving"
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
        assert restarted(lines, url), "it restarts while idle"
        code = exit_code(server, limit * 3)
        took = time.monotonic() - asked
        assert code == 0 and took < limit * 1.4, (
            f"then exits {limit}s after the last request (got {code} after {took:.1f}s)"
        )
    finally:
        server.kill()
        server.wait()


def install_files():
    """The systemd unit and the Windows link that starts it."""
    unit = (HERE / "penpa-bridge.service").read_text().splitlines()
    for line in ("MemoryMax=512M", "Restart=on-failure"):
        assert line in unit, f"the unit has {line}"
    command = shlex.split(
        next((u for u in unit if u.startswith("ExecStart=")), "ExecStart=")[10:]
    )
    after = command[
        next((i + 1 for i, w in enumerate(command) if "bridge_server" in w), 0) :
    ]
    assert after == ["--idle-exit", "1800"], (
        f"the unit sets 30 idle minutes (got {after})"
    )
    link = (HERE / "penpa-bridge-protocol.reg").read_bytes()
    assert (
        link.startswith(b"Windows Registry Editor Version 5.00\r\n")
        and b"[HKEY_CURRENT_USER\\Software\\Classes\\penpa-bridge]" in link
        and b'"URL Protocol"=""' in link
        and b'@="wsl.exe systemctl --user start penpa-bridge"' in link
    ), "the registry file maps penpa-bridge:// to the unit's start"


def test_the_receiver_answers_over_http():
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

    def check_and_show_one(url):
        """The `check` and `show_one` actions (#257)."""
        got = solve(url, board(givens=LOOP_GIVENS), "check", cap=1)
        assert (got.get("count"), got.get("count_status")) == (
            1,
            "exact",
        ) and "forced_numbers" not in got, (
            f"check: the 2x2 loop is unique, whatever the cap (got {got})"
        )
        assert sorted(got.get("edges", [])) == LOOP_EDGES, (
            f"check: a unique answer carries its network (got {got.get('edges')})"
        )
        got = solve(url, board(), "check")
        assert (got.get("status"), got.get("count"), got.get("cap")) == (
            "found",
            2,
            2,
        ) and "edges" not in got, (
            f"check: the empty 8x8 is not unique (got {got.get('count')})"
        )
        clashing = board(marks={number("r", 0, "cross"): [1]})
        for action in ("check", "show_one"):
            got = solve(url, clashing, action)
            assert (
                got.get("status") == "infeasible"
                and got.get("clash") == ["marks r1 cross = 1"]
                and "edges" not in got
            ), f"{action}: a clash has no network and is named (got {got})"
        got = solve(url, board(givens=LOOP_GIVENS), "show_one")
        assert sorted(got.get("edges", [])) == LOOP_EDGES, (
            f"show_one: the 2x2 loop's edges (got {got.get('edges')})"
        )
        edge = [cell(3, 3), cell(3, 4)]
        got = solve(url, board(mark_lines=[edge]), "show_one")
        assert is_one_network(got.get("edges", [])) and edge in got["edges"], (
            f"show_one: one network, holding the marked line (got {got.get('edges')})"
        )

    def stop_a_run(url):
        """`POST /stop` cuts a running solve short (#258)."""
        status, answer = post(url, {}, "stop")
        assert (status, answer) == (200, {"stopping": 0}), (
            f"stop with nothing running stops nothing (got {status} {answer})"
        )
        got = solve(url, board(givens=LOOP_GIVENS))
        assert got.get("stopped") is False and got.get("count_status") == "exact", (
            f"an earlier stop leaves the next run alone (got {got})"
        )
        answers = []
        running = threading.Thread(
            target=lambda: answers.append(solve(url, board(), cap=10**7, seconds=60))
        )
        running.start()
        time.sleep(1)
        began = time.monotonic()
        status, answer = post(url, {}, "stop")
        assert (status, answer) == (200, {"stopping": 1}), (
            f"stop reaches the run in hand (got {status} {answer})"
        )
        running.join(timeout=30)
        took = time.monotonic() - began
        assert took < 1, f"the stopped run answers within a second (took {took:.2f}s)"
        running.join()
        got = answers[0] if answers else {}
        assert (
            got.get("stopped") is True
            and got.get("count_status") == "stopped"
            and got.get("count", 0) > 0
            and got.get("forced_complete") is False
            and got.get("possible_complete") is False
            and got.get("possible", {}).get(str(number("r", 0, "turn")))
        ), (
            f"it answers what was found, cut short (got {got.get('count')} "
            f"{got.get('count_status')})"
        )

    def cuts():
        """The runs after the count, cut short: each by the time limit or Stop."""
        clashing = board(marks={number("r", 0, "cross"): [1]})
        for how in ("stop", "limit"):
            got = cut_after_the_count(clashing, **{how: True})
            assert (
                got["status"] == "infeasible"
                and "clash" not in got
                and got["stopped"] is (how == "stop")
            ), f"{how}: the run naming a clash is cut, the verdict stands (got {got})"
        got = cut_after_the_count(board(), stop=True)
        crosses = {key: got["forced_numbers"].get(key) for key in BORDER_CROSSES}
        assert (
            got["stopped"] is True
            and got["count_status"] == "capped"
            and (got["forced_complete"], got["possible_complete"]) == (False, False)
            and crosses == BORDER_CROSSES
            and len(got["possible"]) == 64
        ), f"stop after the count: its networks still answer (got {got['count']})"

    def run(url, log):
        with urllib.request.urlopen(f"{url}/ping", timeout=60) as response:
            assert json.load(response) == {"ok": True}, "ping answers"

        page_side(url)

        got = solve(url, board(givens=LOOP_GIVENS))
        assert (got.get("count"), got.get("count_status")) == (1, "exact"), (
            f"2x2 loop: 1 network, exact (got {got.get('count')} {got.get('count_status')})"
        )
        assert sorted(got.get("forced_edges", [])) == LOOP_EDGES, (
            f"2x2 loop: 4 forced edges (got {got.get('forced_edges')})"
        )
        assert sorted(got.get("edges", [])) == LOOP_EDGES, (
            "2x2 loop: find all carries the unique network"
        )
        assert (
            got.get("forced_complete") is True and got.get("possible_complete") is True
        ), "2x2 loop: forced numbers and ranges are complete"
        entry = json.loads((log / "latest.json").read_text())
        assert (entry["genre"], entry["action"], entry["result"]) == (
            GENRE,
            "find_all",
            got,
        ) and entry["board"] == board(givens=LOOP_GIVENS), (
            "the board and its answer are logged"
        )
        assert (log / "boards.jsonl").is_file(), "the log keeps a line per board"

        # A thermometer whose bulb is 2 and next number 0, with an unrelated given.
        bulb, tip = number("r", 0, "turn"), number("r", 1, "turn")
        got = solve(
            url,
            board(
                thermo=[[bulb, tip]],
                givens={bulb: 2, tip: 0, number("r", 4, "straight"): 0},
            ),
        )
        assert got["status"] == "infeasible", (
            f"clash: infeasible (got {got.get('status')})"
        )
        assert sorted(got.get("clash", [])) == [
            "given r1 turn = 2",
            "given r2 turn = 0",
            "thermometer 1 (r1 turn to r2 turn)",
        ], f"clash names the thermometer and the two givens (got {got.get('clash')})"

        got = solve(url, board())
        assert (got.get("count"), got.get("count_status"), got.get("cap")) == (
            50,
            "capped",
            50,
        ), f"empty 8x8: 50+ (got {got.get('count')} {got.get('count_status')})"
        assert (
            got.get("forced_numbers") == BORDER_CROSSES
            and got.get("forced_edges") == []
        ), f"empty 8x8: the 4 border crosses forced (got {got.get('forced_numbers')})"
        turns = str(number("r", 0, "turn"))
        assert len(got["possible"][turns]) > 1, (
            "empty 8x8: the top row's turns have several values"
        )

        edge = [cell(3, 3), cell(3, 4)]
        got = solve(url, board(marks={number("r", 0, "turn"): [4]}, mark_lines=[edge]))
        assert (
            got["possible"].get(turns) == [4] and got["forced_numbers"].get(turns) == 4
        ), f"a marked number narrows its cell (got {got['possible'].get(turns)})"
        assert edge in got.get("forced_edges", []), "a marked line is held"

        got = solve(url, board(marks={number("r", 0, "cross"): [1]}))
        assert got["status"] == "infeasible" and got.get("clash") == [
            "marks r1 cross = 1"
        ], f"a clashing number mark is named (got {got.get('clash')})"
        check_and_show_one(url)
        stop_a_run(url)

        got = solve(url, board(givens=LOOP_GIVENS, mark_lines=[edge]))
        assert "line mark r4c4-r4c5" in got.get("clash", []), (
            f"a clashing line mark is named (got {got.get('clash')})"
        )

        got = solve(url, board(), cap=3)
        assert (got.get("count"), got.get("count_status"), got.get("cap")) == (
            3,
            "capped",
            3,
        ), f"cap 3 is honoured (got {got.get('count')} {got.get('count_status')})"
        got = solve(url, board(), seconds=1e-6)
        assert got.get("count_status") == "timeout", (
            f"a microsecond per run is honoured (got {got.get('count_status')})"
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
            assert status == 400 and reason in answer.get("error", ""), (
                f"{name} is refused (got {status}: {answer.get('error')!r})"
            )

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
