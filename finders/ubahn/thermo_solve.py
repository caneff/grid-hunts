"""Solve a U-Bahn board whose outside numbers carry slow thermometers
(2026-12-16), on clingo (`thermo.lp`), the repo's U-Bahn engine since
Chris's ruling of 2026-12-10. The genre `ubahn-slow-thermo` of the solver
bridge: `finders/penpa_bridge/bridge_server.py` routes a board to it by
`GENRE` and calls the function `ACTIONS` names. Notes and measurements:
`docs/research/2026-12-16-ubahn-slow-thermo/README.md`.

The board comes as Penpa+ draws it: `pu.nx`, `pu.ny`, `pu.nx0` and, from the
question and solution layers, `thermo` (lists of cell indices, bulb first) and
`number` (index -> [text, style, ...]). The layout is `finders/ubahn/penpa.py`'s
with no blank strip: four strips above and left of the grid, from the outside
in cross, branch, straight, turn; index = x + y * nx0 with the table's first
cell at (2, 2).

Rules held: every thermometer is slow (each number equal to or above the one
before it, the bulb lowest); a digit typed in a number cell is a given.
The bridge's own marks come back as truth, as SudokuMaker holds pencil marks
(the notes): `marks` (index -> the values a number cell may still take) and
`mark_lines` (pairs of grid cell indices whose edge is on).

Every clingo run is under the time limit, and each action takes a `stop`
event (the card's Stop): once it is set, the running solve is cancelled and no
later run starts. The answer then holds what was found, as after a time-limit
cut, with `stopped` true.

`find_all` (`solve`) makes three clingo runs;
`check` is its count run alone, up to 2, and `show_one` the same run stopped
at the first network:
- count: networks up to a cap, and why the count stopped (the cap, the time
  limit, or every network found); each answer set is one network, since the
  edge choice is the program's only choice. A unique count's answer
  carries that network as `edges`;
- cautious: what every network shares, the forced numbers and edges;
- ranges: every value any network allows, per number cell, one value at a
  time (`_possible`).
The forced numbers, edges and ranges also draw on the networks the count run
saw, so a run cut short still answers from them.
A board with no network names a set of its thermometers and givens that
clash, unless that run is cut too: each holds only under its own assumption, and clingo reports a core
(a set that clashes, not always the smallest).

    uv run thermo_solve.py BOARD.json        # prints the answer as JSON
"""

import json
import sys
import threading
import time
from itertools import pairwise
from pathlib import Path

import clingo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# isort: split
import network

GENRE = "ubahn-slow-thermo"
PROGRAM = HERE / "thermo.lp"
# The network core, loaded ahead of PROGRAM (#247).
NETWORK_PROGRAM = HERE / "network.lp"
# Every program file the solver loads, watched by the bridge receiver.
PROGRAMS = (NETWORK_PROGRAM, PROGRAM)
# The genre's page module, which the bridge serves to Penpa+.
PAGE_MODULE = HERE / "thermo_page.mjs"
MARGIN = 2
STRIP_KINDS = (network.CROSS, network.BRANCH, network.STRAIGHT, network.TURN)
STRIPS = len(STRIP_KINDS)
COUNT_CAP = 50
TIME_LIMIT = 20.0
# How often, in seconds, a running solve looks for Stop.
STOP_POLL = 0.05
# A count run keeps between this many and twice as many of its networks, spread
# evenly over the run: a large cap counts millions, and they neither fit in
# memory nor can be read through before Stop's answer is due.
KEPT = 500
# What a run that did not finish returns as its status.
CUT = ("timeout", "stopped")
# Threads for the ranges run alone: it is the slow one, and four of the shared
# box's cores for a few seconds took Chris's hardest board under 10 s (notes,
# "Ranges, one value at a time").
RANGE_THREADS = 4


class Board:
    """Penpa+'s cell indices read as number cells and grid cells."""

    def __init__(self, nx, ny, nx0):
        self.nx0 = nx0
        self.rows, self.cols = ny - STRIPS, nx - STRIPS
        self.g = MARGIN + STRIPS

    def number_cell(self, index):
        """('r', row, kind) or ('c', col, kind), or None when the index is no
        number cell."""
        x, y = index % self.nx0, index // self.nx0
        g = self.g
        if MARGIN <= x < g and g <= y < g + self.rows:
            return ("r", y - g, STRIP_KINDS[x - MARGIN])
        if g <= x < g + self.cols and MARGIN <= y < g:
            return ("c", x - g, STRIP_KINDS[y - MARGIN])
        return None

    def grid_cell(self, index):
        """(row, col), or None when the index is no grid cell."""
        x, y = index % self.nx0 - self.g, index // self.nx0 - self.g
        if 0 <= x < self.cols and 0 <= y < self.rows:
            return (y, x)
        return None

    def index(self, cell):
        r, c = cell
        return self.g + c + (self.g + r) * self.nx0

    def number_cells(self):
        g = self.g
        out = []
        for y in range(MARGIN, g + self.rows):
            for x in range(MARGIN, g + self.cols):
                i = x + y * self.nx0
                if self.number_cell(i) is not None:
                    out.append(i)
        return out


def name(board, i):
    """A number cell as Chris reads it: r3 turn, c5 cross (1-based)."""
    line, at, kind = board.number_cell(i)
    return f"{line}{at + 1} {network.KIND_NAMES[kind]}"


def _atom(board, i):
    line, at, kind = board.number_cell(i)
    return f"cell({line},{at},{kind})"


def _facts(board, thermos, givens, marks=(), mark_lines=()):
    out = [f"grid({r},{c})." for r in range(board.rows) for c in range(board.cols)]
    for r in range(board.rows):
        for c in range(board.cols):
            if c + 1 < board.cols:
                out.append(f"edge({r},{c},{r},{c + 1}).")
            if r + 1 < board.rows:
                out.append(f"edge({r},{c},{r + 1},{c}).")
    out += [f"line(r,{r})." for r in range(board.rows)]
    out += [f"line(c,{c})." for c in range(board.cols)]
    out += [f"strip({k})." for k in STRIP_KINDS]
    for t, cells in enumerate(thermos):
        out.append(f"switch(t({t})).")
        for a, b in pairwise(cells):
            out.append(f"step({t},{_atom(board, a)},{_atom(board, b)}).")
    for g, (i, v) in enumerate(givens.items()):
        out.append(f"switch(g({g})).")
        out.append(f"given({g},{_atom(board, i)},{v}).")
    for m, (i, values) in enumerate(marks):
        out.append(f"switch(m({m})).")
        out += [f"mark({m},{_atom(board, i)},{v})." for v in values]
    for k, ((r, c), (r2, c2)) in enumerate(mark_lines):
        out.append(f"switch(l({k})).")
        out.append(f"mark_line({k},{r},{c},{r2},{c2}).")
    return "\n".join(out)


def _control(args, facts, switches):
    """The grounded program and the assumptions that switch every thermometer,
    given and mark on."""
    ctl = clingo.Control(args)
    ctl.load(str(NETWORK_PROGRAM))
    ctl.load(str(PROGRAM))
    ctl.add("base", [], facts)
    ctl.ground([("base", [])])
    return ctl, [(clingo.Function("use", [s]), True) for s in switches]


def _wait(handle, deadline, stop):
    """None when the solve finishes; else cancels it and says which cut it,
    "stopped" or "timeout"."""
    while True:
        left = deadline - time.monotonic()
        if stop.is_set() or left <= 0:
            handle.cancel()
            return "stopped" if stop.is_set() else "timeout"
        if handle.wait(min(left, STOP_POLL)):
            return None


def _run(facts, switches, *, mode, models, time_limit, stop, on_core=None):
    """One clingo run. Returns (status, models as symbol lists, how many models,
    exhausted): status "sat", "unsat", "timeout" or "stopped". A count run's
    list is a sample past `KEPT` models; the other modes keep every model. With
    `on_core`, the run names a core of a board a count run already proved
    unsatisfiable."""
    args = [f"--models={models}", f"--enum-mode={mode}"]
    ctl, assumptions = _control(args, facts, switches)
    deadline = time.monotonic() + time_limit
    seen, found, stride = [], 0, 1

    def keep(model):
        nonlocal found, stride
        if found % stride == 0:
            seen.append(model.symbols(shown=True))
            if mode == "auto" and len(seen) == 2 * KEPT:
                del seen[1::2]
                stride *= 2
        found += 1

    if on_core is not None:
        # An async solve takes no `on_core`, but a yielding one holds its core.
        with ctl.solve(assumptions=assumptions, yield_=True, async_=True) as handle:
            handle.resume()
            cut = _wait(handle, deadline, stop)
            if cut:
                return cut, seen, found, False
            on_core(ctl, handle.core())
        return "unsat", seen, found, True
    with ctl.solve(assumptions=assumptions, on_model=keep, async_=True) as handle:
        cut = _wait(handle, deadline, stop)
        if cut:
            return cut, seen, found, False
        result = handle.get()
    status = "sat" if result.satisfiable else "unsat"
    return status, seen, found, result.exhausted


def _possible(facts, switches, time_limit, stop, networks):
    """Every `n(A,V)` some network holds, and what cut the search short (None
    when every value was settled). It starts from the `networks` already seen;
    one grounded control is then asked for one value at a time, as an
    assumption, skipping those a network already showed: far faster than
    clingo's brave mode here (notes, "Ranges, one value at a time")."""
    deadline = time.monotonic() + time_limit
    # frumpy and highest values first: the fastest of the settings measured.
    args = ["--models=1", "--configuration=frumpy", f"--parallel-mode={RANGE_THREADS}"]
    ctl, assumptions = _control(args, facts, switches)
    atoms = sorted(
        ctl.symbolic_atoms.by_signature("n", 2),
        key=lambda a: (-a.symbol.arguments[1].number, str(a.symbol)),
    )
    seen = set()

    def keep(symbols):
        seen.update(s for s in symbols if s.name == "n")

    for network_seen in networks:
        keep(network_seen)

    for atom in atoms:
        if atom.symbol in seen:
            continue
        with ctl.solve(
            assumptions=[*assumptions, atom.literal],
            on_model=lambda m: keep(m.symbols(shown=True)),
            async_=True,
        ) as handle:
            cut = _wait(handle, deadline, stop)
            if cut:
                return cut, seen
    return None, seen


def _read(board_json):
    """The board as clingo takes it: (the `Board`, its program facts, the
    assumptions' atoms, what each assumption is called, the answer's fields
    about the board)."""
    board = Board(board_json["nx"], board_json["ny"], board_json["nx0"])
    cells = board.number_cells()
    warnings = []

    givens = {}
    for key, value in board_json.get("number", {}).items():
        i = int(key)
        text = str(value[0]).strip()
        if board.number_cell(i) is not None and text.isdigit():
            givens[i] = int(text)

    thermos = []
    for thermo in board_json.get("thermo", []):
        path = [int(i) for i in thermo]
        if any(board.number_cell(i) is None for i in path):
            warnings.append("a thermometer on grid cells was skipped")
            continue
        if len(path) > 1:
            thermos.append(path)

    marks = []
    for key, values in board_json.get("marks", {}).items():
        i = int(key)
        if board.number_cell(i) is not None and i not in givens and values:
            marks.append((i, sorted({int(v) for v in values})))
    mark_lines = []
    for a, b in board_json.get("mark_lines", []):
        ends = sorted([board.grid_cell(int(a)), board.grid_cell(int(b))], key=str)
        if None in ends:
            continue
        (r, c), (r2, c2) = sorted(ends)
        if (r2 - r, c2 - c) in ((0, 1), (1, 0)):
            mark_lines.append(((r, c), (r2, c2)))

    covered = {i for t in thermos for i in t} | set(givens)
    uncovered = [
        i for i in cells if board.number_cell(i)[2] == network.TURN and i not in covered
    ]
    if uncovered:
        warnings.append(f"{len(uncovered)} turn number cells are on no thermometer")

    labels = {}
    for t, path in enumerate(thermos):
        labels[f"t({t})"] = (
            f"thermometer {t + 1} ({name(board, path[0])} to {name(board, path[-1])})"
        )
    for g, (i, v) in enumerate(givens.items()):
        labels[f"g({g})"] = f"given {name(board, i)} = {v}"
    for m, (i, values) in enumerate(marks):
        shown = "".join(map(str, values))
        labels[f"m({m})"] = f"marks {name(board, i)} = {shown}"
    for k, ((r, c), (r2, c2)) in enumerate(mark_lines):
        labels[f"l({k})"] = f"line mark r{r + 1}c{c + 1}-r{r2 + 1}c{c2 + 1}"
    switches = [clingo.parse_term(s) for s in labels]
    facts = _facts(board, thermos, givens, marks, mark_lines)

    about = {
        "rows": board.rows,
        "cols": board.cols,
        "thermos": len(thermos),
        "givens": len(givens),
        "marks": len(marks),
        "mark_lines": len(mark_lines),
        "warnings": warnings,
    }
    return board, facts, switches, labels, about


def _count(facts, switches, labels, cap, time_limit, stop):
    """Count networks up to `cap`: the answer's verdict fields, with the clash
    of a board that has none (no `clash` when the run naming it was cut), and
    the networks seen (`KEPT`)."""

    def run(models, on_core=None):
        return _run(
            facts,
            switches,
            mode="auto",
            models=models,
            time_limit=time_limit,
            stop=stop,
            on_core=on_core,
        )

    status, seen, networks, exhausted = run(cap)
    if status in CUT:
        count_status = status
    elif exhausted:
        count_status = "exact"
    else:
        count_status = "capped"
    result = {
        "cap": cap,
        "count": networks,
        "count_status": count_status,
        "stopped": status == "stopped",
    }

    if networks == 0:
        result["status"] = "timeout" if status in CUT else "infeasible"
        if status == "unsat":
            core = []

            def keep(ctl, lits):
                wanted = set(lits)
                core.extend(
                    labels[str(atom.symbol.arguments[0])]
                    for atom in ctl.symbolic_atoms.by_signature("use", 1)
                    if atom.literal in wanted
                )

            cut, *_ = run(1, on_core=keep)
            if cut in CUT:
                result["stopped"] = cut == "stopped"
            else:
                result["clash"] = core
    else:
        result["status"] = "found"
    return result, seen


def _edges(board, symbols):
    """The `on/4` atoms of one network as pairs of grid cell indices."""
    edges = []
    for sym in symbols:
        if sym.name == "on":
            r, c, r2, c2 = (a.number for a in sym.arguments)
            edges.append(sorted((board.index((r, c)), board.index((r2, c2)))))
    return edges


def _carry_unique_network(verdict, board, seen):
    """Adds `edges`, the network, to a unique answer's verdict."""
    if (verdict["count"], verdict["count_status"]) == (1, "exact"):
        verdict["edges"] = _edges(board, seen[0])


def check(board_json, *, cap=None, time_limit=TIME_LIMIT, stop=None):
    """Unique or not: count up to 2, whatever the cap the card sends."""
    start = time.monotonic()
    board, facts, switches, labels, about = _read(board_json)
    verdict, seen = _count(
        facts, switches, labels, 2, time_limit, stop or threading.Event()
    )
    _carry_unique_network(verdict, board, seen)
    return about | verdict | {"seconds": round(time.monotonic() - start, 2)}


def show_one(board_json, *, cap=None, time_limit=TIME_LIMIT, stop=None):
    """One network's edges, to look at: not a deduction."""
    start = time.monotonic()
    board, facts, switches, labels, about = _read(board_json)
    verdict, seen = _count(
        facts, switches, labels, 1, time_limit, stop or threading.Event()
    )
    if seen:
        verdict["edges"] = _edges(board, seen[0])
    return about | verdict | {"seconds": round(time.monotonic() - start, 2)}


def solve(board_json, *, cap=COUNT_CAP, time_limit=TIME_LIMIT, stop=None):
    start = time.monotonic()
    stop = stop or threading.Event()
    board, facts, switches, labels, about = _read(board_json)
    by_atom = {_atom(board, i): i for i in board.number_cells()}
    verdict, seen = _count(facts, switches, labels, cap, time_limit, stop)
    _carry_unique_network(verdict, board, seen)
    result = {"engine": "clingo"} | about | verdict
    if result["status"] != "found":
        result["seconds"] = round(time.monotonic() - start, 2)
        return result

    forced_numbers, possible = {}, {}
    st, cautious, *_ = _run(
        facts,
        switches,
        mode="cautious",
        models=0,
        time_limit=time_limit,
        stop=stop,
    )
    # A cautious run cut short over-claims (it holds what every network seen
    # so far shares) and cut-short ranges under-claim; both are kept, flagged, as
    # SudokuMaker writes what its cut-short count found (notes), so the
    # bridge holds them as truth until Chris clears its marks.
    result["forced_complete"] = st not in CUT
    shared = set(seen[0]).intersection(*seen[1:], *cautious[-1:])
    for sym in shared:
        if sym.name == "n":
            i = by_atom[str(sym.arguments[0])]
            forced_numbers[str(i)] = sym.arguments[1].number
    cut, values = _possible(facts, switches, time_limit, stop, seen)
    result["possible_complete"] = cut is None
    result["stopped"] = result["stopped"] or "stopped" in (st, cut)
    for sym in values:
        i = str(by_atom[str(sym.arguments[0])])
        possible.setdefault(i, []).append(sym.arguments[1].number)
    result.update(
        forced_numbers=forced_numbers,
        forced_edges=sorted(_edges(board, shared)),
        possible={i: sorted(v) for i, v in possible.items()},
        seconds=round(time.monotonic() - start, 2),
    )
    return result


# The actions of the genre: each takes the board as the card sends it, with
# `cap`, `time_limit` and `stop`, and returns the answer.
ACTIONS = {"find_all": solve, "check": check, "show_one": show_one}


def main(argv):
    board = json.loads(Path(argv[1]).read_text())
    print(json.dumps(solve(board), indent=1))


if __name__ == "__main__":
    main(sys.argv)
