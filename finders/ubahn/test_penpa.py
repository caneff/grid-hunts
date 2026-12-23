"""The U-Bahn Penpa+ link encoder (#774), checked without a browser.

The decoder, `penpa_decode.py`, is written from the research note's § 1.2 and
shares no code with `penpa.py`: it inflates a link, undoes the abbreviation
table in reverse order and reads the layers. The three U-Bahn links under
`fixtures/` (an 8x8, a blank 6x6, a made-up 10x10) must decode with it, and so must every link the encoder makes,
back to the outside numbers and the answer edges that went in.

    uv run pytest finders/ubahn/test_penpa.py

The note: docs/research/2026-10-10-u-bahn-penpa-link.md
"""

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import network
import penpa
from cli_checks import run_cli
from penpa_decode import Decoded, edges_of, numbers_of, unabbreviate
from ubahn_finder import UbahnFinder

FIXTURES = HERE / "fixtures"
FINDER = HERE / "ubahn_finder.py"


def read(path):
    return Decoded((FIXTURES / path).read_text().strip())


def kind_counts(edges, rows, cols, order):
    deg = {(r, c): 0 for r in range(rows) for c in range(cols)}
    nbrs = {cell: set() for cell in deg}
    for a, b in edges:
        nbrs[a].add((b[0] - a[0], b[1] - a[1]))
        nbrs[b].add((a[0] - b[0], a[1] - b[1]))
        deg[a] += 1
        deg[b] += 1

    def kind(cell):
        d = deg[cell]
        if d == 0:
            return "blank"
        if d == 3:
            return "branch"
        if d == 4:
            return "cross"
        return (
            "straight"
            if sum(abs(s) for s in map(sum, zip(*nbrs[cell], strict=True))) == 0
            else "turn"
        )

    rows_out = [
        [sum(1 for c in range(cols) if kind((r, c)) == k) for k in order]
        for r in range(rows)
    ]
    cols_out = [
        [sum(1 for r in range(rows) if kind((r, c)) == k) for k in order]
        for c in range(cols)
    ]
    return rows_out, cols_out


RULED = ["cross", "branch", "straight", "turn"]

BLOCK = frozenset(
    [((r, c), (r, c + 1)) for r in range(3) for c in range(2)]
    + [((r, c), (r + 1, c)) for r in range(2) for c in range(3)]
)
ROWS, COLS = 4, 4
g = 6

tricky = 'zebra "line" zL null zO "z9"'

# Exact answer text for a 2x2 ring: board 6x6, padded width 10, grid at 6.
ring = frozenset(
    [((0, 0), (0, 1)), ((0, 0), (1, 0)), ((0, 1), (1, 1)), ((1, 0), (1, 1))]
)
S = 12 * 12
want_dividers = {
    f"{S + 5 + (y - 1) * 12},{S + 5 + y * 12}": 2 for y in range(2, 10)
} | {f"{S + (x - 1) + 5 * 12},{S + x + 5 * 12}": 2 for x in range(2, 10)}


def test_the_6x6_8x8_and_10x10_fixture_links_decode_to_a_10_12_and_14_wide_table():
    six = read("ubahn-6x6-blank.txt")
    eight = read("ubahn-8x8-null-bahn.txt")
    ten = read("ubahn-10x10-made-up.txt")
    assert (six.nx, eight.nx, ten.nx) == (10, 12, 14), (
        "the fixture links decode to a 10, 12 and 14 wide table (board plus four number strips)"
    )
    assert (six.center[0], eight.center[0], ten.center[0]) == (286, 375, 476), (
        "the fixture headers' centre points are 286, 375 and 476"
    )
    assert all(
        d.canvas == ((d.nx + 1) * d.size, (d.ny + 1) * d.size)
        for d in (six, eight, ten)
    ), "a fixture canvas is (n + 1) cell sizes square"
    assert len(eight.number) == 19 and len(eight.symbol) == 7, (
        "the 8x8 link holds 19 outside numbers and 7 cross icons"
    )
    assert not eight.answer, "the 8x8 puzzle link carries no answer"
    ten_numbers = numbers_of(ten, 4, 10, 10)
    assert (
        sum(n is not None for part in ten_numbers for row in part for n in row) == 80
    ), "the 10x10 link holds 80 outside numbers"
    assert all(
        got is None or got == want
        for got_rows, want_rows in zip(
            ten_numbers,
            kind_counts(edges_of(ten, 4), 10, 10, RULED),
            strict=True,
        )
        for got_row, want_row in zip(got_rows, want_rows, strict=True)
        for got, want in zip(got_row, want_row, strict=True)
    ), (
        "the 10x10 answer reproduces all 80 of its outside numbers, "
        "cross-branch-straight-turn"
    )


def test_centre_point_of_12x12_10x10_14x14_and_9x9_boards():
    assert [penpa.center_point(n, n) for n in (12, 10, 14, 9)] == [375, 286, 476, 84], (
        "centre point of 12x12, 10x10, 14x14 and 9x9 boards"
    )


def test_the_hand_built_network_is_a_network():
    assert not network.why_not_network(BLOCK, 4, 4), (
        "the hand-built network is a network"
    )


def test_the_link_is_on_the_penpa_page_in_solve_mode():
    url = penpa.link(ROWS, COLS, BLOCK)
    d = Decoded(url)
    assert url.startswith(penpa.PAGE + "#m=solve&p="), (
        "the link is on the Penpa+ page in solve mode"
    )
    assert d.header[0] == "square" and (d.nx, d.ny) == (8, 8), (
        "the header reads a square board of cells plus four strips of numbers"
    )
    assert d.space == [0, 0, 0, 0], "the board has no hidden margin"
    assert d.canvas == ((8 + 1) * d.size, (8 + 1) * d.size), (
        "the canvas is the board plus one cell on each axis"
    )
    assert d.center == (penpa.center_point(8, 8),) * 2, (
        "centre point from the header formula"
    )
    assert len(d.lines) == 19, "there are 19 payload lines"

    numbers_in = network.outside_numbers(BLOCK, ROWS, COLS)
    by_row, by_col = numbers_of(d, 4, ROWS, COLS)
    order = [network.KIND_NAMES.index(k) for k in RULED]
    assert by_row == [
        [numbers_in[0][r][k] for k in order] for r in range(ROWS)
    ] and by_col == [[numbers_in[1][c][k] for k in order] for c in range(COLS)], (
        "the number cells carry the outside numbers, cross-branch-straight-turn, "
        "from the outside in"
    )
    assert (by_row, by_col) == kind_counts(edges_of(d, 4), ROWS, COLS, RULED), (
        "recounting the answer by degree through the layout gives the same numbers"
    )
    assert edges_of(d, 4) == BLOCK, "the answer decodes to the finder's edges"
    assert (
        len(d.answer) == 6
        and d.answer[1]
        and all(not d.answer[i] for i in (0, 2, 3, 4, 5))
    ), "the answer text is lines only: six arrays, only the second filled"
    assert d.answer[1] == sorted(d.answer[1]), "the answer strings are sorted"
    assert "78,79,1" in d.answer[1], (
        "the answer names edge (0,0)-(0,1) at padded (6,6)-(7,6) of a 12-wide "
        "table as 78,79"
    )
    assert [k for k, v in d.flags.items() if v] == ["sol_loopline"], (
        "only the lines-only check flag is on"
    )
    assert len(d.number) == 32 and all(
        v[0].isdigit() and v[1:] == [1, "1"] for v in d.number.values()
    ), "32 outside numbers, zero shown as 0"
    assert len(d.symbol) == 7 and all(v[1] == "cross" for v in d.symbol.values()), (
        "seven cross icons"
    )
    sym = {d.xy(i): v[0] for i, v in d.symbol.items()}
    assert (
        sym[(5, 2)] == [1, 1, 1, 1]
        and sym[(5, 3)] == [1, 1, 1, 0]
        and sym[(5, 4)] == [1, 0, 1, 0]
        and sym[(2, 5)] == [1, 1, 1, 1]
        and sym[(3, 5)] == [1, 1, 0, 1]
        and sym[(4, 5)] == [0, 1, 0, 1]
        and sym[(5, 5)] == [0, 0, 1, 1]
    ), (
        "icons sit at the ends of the number strips: cross, T, straight, then the "
        "shared turn"
    )

    cells = set(d.centerlist)
    assert cells == {
        x + y * d.nx0
        for y in range(2, 10)
        for x in range(2, 10)
        if not (x < 5 and y < 5)
    }, "the centerlist is the L-shaped table without the notch"
    assert set(d.number) <= cells and set(d.symbol) <= cells, (
        "every number and icon sits in a listed cell"
    )
    grid_cells = {x + y * d.nx0 for y in range(g, g + ROWS) for x in range(g, g + COLS)}
    assert all(int(i) in grid_cells for e in d.answer[1] for i in e.split(",")[:2]), (
        "every answer endpoint is a grid cell"
    )
    packed = penpa.abbreviate(tricky)
    assert packed != tricky and unabbreviate(packed) == tricky, (
        "a z and a token-shaped text survive abbreviation"
    )
    ring_link = Decoded(penpa.link(2, 2, ring))
    assert ring_link.answer == [
        [],
        ["66,67,1", "66,76,1", "67,77,1", "76,77,1"],
        [],
        [],
        [],
        [],
    ], "a 2x2 ring's answer is exactly its four sorted index pairs"

    five = Decoded(penpa.link(ROWS, COLS, BLOCK, blank_number=True))
    assert (five.nx, five.ny) == (9, 9), (
        "the blank option adds a fifth strip: board 9x9"
    )
    order5 = [network.KIND_NAMES.index(k) for k in ["blank", *RULED]]
    b_rows, b_cols = numbers_of(five, 5, ROWS, COLS)
    assert b_rows == [
        [numbers_in[0][r][k] for k in order5] for r in range(ROWS)
    ] and b_cols == [[numbers_in[1][c][k] for k in order5] for c in range(COLS)], (
        "five outside numbers each way, blank outermost, counts right"
    )
    assert (b_rows, b_cols) == kind_counts(
        edges_of(five, 5), ROWS, COLS, ["blank", *RULED]
    ), "blank counts re-derived by degree through the five-strip layout"
    assert len(five.number) == 5 * 8 + 2 and len(five.symbol) == 7, (
        "the fifth strip has a blank icon and the turn icon is shared"
    )
    assert edges_of(five, 5) == BLOCK, "the answer edges are unchanged by the option"

    wide = Decoded(penpa.link(3, 5, BLOCK))
    assert (wide.nx, wide.ny) == (9, 7), "a 3x5 board has a 9 by 7 table"
    w_rows, w_cols = numbers_of(wide, 4, 3, 5)
    w_in = network.outside_numbers(BLOCK, 3, 5)
    assert (
        w_rows == [[w_in[0][r][k] for k in order] for r in range(3)]
        and w_cols == [[w_in[1][c][k] for k in order] for c in range(5)]
        and edges_of(wide, 4) == BLOCK
    ), "a 3x5 board's outside numbers and answer round-trip"

    # The centre points of the mixed and even-even tables are the values Penpa+'s
    # own search_center gave for these links in the browser check (2026-10-10),
    # which the five square published headers cannot cover.
    assert [penpa.center_point(*nxy) for nxy in ((9, 8), (8, 9), (8, 8))] == [
        383,
        545,
        209,
    ], "centre points of 9x8, 8x9 and 8x8 tables match Penpa+'s own"
    assert Decoded(penpa.link(4, 5, BLOCK)).center == (383, 383), (
        "a 4x5 board's header holds the 9x8 centre point"
    )

    assert d.lines[2] == '["1","2","1"]~"line"~["1",3]', (
        "line 2 opens the Line tool, normal, green"
    )
    assert (
        json.loads(d.lines[11])["pu_a"]["edit_mode"] == "line"
        and json.loads(d.lines[11])["qa"] == "pu_a"
    ), "the mode object opens the solver's layer in the line tool"
    assert d.layer["lineE"] == want_dividers, (
        "the dividers are 16 style-2 edges at the strips' inner side"
    )

    assert penpa.link(ROWS, COLS, BLOCK) == url, "encoding is deterministic"

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hunt"
        r = run_cli(
            FINDER,
            "--rows",
            "4",
            "--cols",
            "4",
            "--exactly",
            "2:cross:r2",
            "--timeout",
            "10",
            "--out",
            str(out),
            "--seeds=0:8",
            "--workers",
            "1",
        )
        assert r.returncode == 0, f"a short hunt exits 0 ({r.stderr[-300:]})"
        records = [
            json.loads(line)
            for line in (out / "examples.jsonl").read_text().splitlines()
            if line
        ]
        seeds = [
            e["seed"]
            for e in (
                json.loads(line)
                for line in (out / "progress.jsonl").read_text().splitlines()
                if line
            )
            if e.get("outcome") == "example"
        ]
        assert len(records) >= 2, f"the hunt found examples ({len(records)})"

        r = run_cli(FINDER, "links", str(out))
        assert r.returncode == 0, f"`links` exits 0 ({r.stderr[-300:]})"
        assert (
            len(r.stdout) + len(r.stderr) < 500
            and "penpa-edit" not in r.stdout + r.stderr
        ), "`links` prints no link: under 500 characters on stdout and stderr"
        names = sorted(p.name for p in (out / "links").glob("*.txt"))
        assert names == sorted(f"{s}.txt" for s in seeds), (
            "one link file per example, named by seed"
        )
        good = True
        for seed, rec in zip(seeds, records, strict=True):
            got = Decoded((out / "links" / f"{seed}.txt").read_text().strip())
            net = UbahnFinder(4, 4).candidate_from_record(rec).network
            rows_, cols_ = numbers_of(got, 4, 4, 4)
            want = network.outside_numbers(net, 4, 4)
            good &= edges_of(got, 4) == net
            good &= rows_ == [[want[0][r_][k] for k in order] for r_ in range(4)]
            good &= cols_ == [[want[1][c][k] for k in order] for c in range(4)]
        assert good, "every hunt link decodes to its record's numbers and edges"

        r = run_cli(FINDER, "links", str(out), "--blank-number")
        assert r.returncode == 0, "`links --blank-number` exits 0"
        first = Decoded((out / "links" / f"{seeds[0]}.txt").read_text().strip())
        assert (first.nx, first.ny) == (9, 9), (
            "`--blank-number` writes the five-strip board"
        )

        (out / "links" / "999.txt").write_text("stale\n")
        r = run_cli(FINDER, "links", str(out))
        assert (
            r.returncode == 0
            and not (out / "links" / "999.txt").exists()
            and f"wrote {len(seeds)} links" in r.stdout
        ), "a rerun replaces the link set: a stale file goes, the count is said"

        r = run_cli(FINDER, "links", str(Path(tmp) / "nowhere"))
        assert (
            r.returncode == 2
            and "not an existing directory" in r.stderr
            and not (Path(tmp) / "nowhere").exists()
        ), (
            "`links` on a missing directory exits 2 and says it is not an existing directory"
        )

        # A progress log with one example event too many is a kill between the
        # event and its example line: the resume reruns that seed, so `links`
        # writes the links of the examples that are there, as the resume reads them.
        ahead = Path(tmp) / "ahead"
        ahead.mkdir()
        (ahead / "run.json").write_text((out / "run.json").read_text())
        (ahead / "examples.jsonl").write_text((out / "examples.jsonl").read_text())
        (ahead / "progress.jsonl").write_text(
            (out / "progress.jsonl").read_text()
            + json.dumps({"seed": 99, "outcome": "example"})
            + "\n"
        )
        r = run_cli(FINDER, "links", str(ahead))
        assert r.returncode == 0 and sorted(
            p.name for p in (ahead / "links").iterdir()
        ) == sorted(p.name for p in (out / "links").iterdir()), (
            "`links` reads an event with no example line as a resume does: "
            "the links of the examples there"
        )
