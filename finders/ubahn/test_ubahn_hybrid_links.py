"""The hybrid finder's `links` command (#795), black-box: a hunt's output
directory in, given circles and given numbers as flags, a Penpa+ link file per
example out, decoded back to its parts with `penpa_decode.py`.

A short 4x4 hunt (one CP-SAT worker, a few seconds) supplies real hybrid
grids. For each link the test reads the board size, the circles and the
printed numbers back, and checks that nothing else is drawn; that the answer
part is the plain link's for the same network; that a circle which is not
valid is refused by name; and that the rules text is the one Chris pasted.
Then Battenberg markings (spec #20, #24) on the one 4x4 grid that has the
checkerboard window r1c3: `--battenberg "CELLS"` puts a checkerboard symbol
on the centre of each named window, a vertex of the table, and on no other.

    uv run pytest finders/ubahn/test_ubahn_hybrid_links.py
"""

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import hybrid
import hybrid_engines
import penpa
from cli_checks import read_jsonl, run_cli
from penpa_decode import Decoded, battenberg_vertices, edges_of, parameter

FINDER = HERE / "hybrid_finder.py"
# What the driver reads of a hunt a test builds by hand.
RUN_JSON = '{"argv": ["--out", "x", "--seeds", "0:1"]}\n'


def network_of(rec):
    finder = hybrid_engines.HybridFinder(hybrid.Conditions(rec["rows"], rec["cols"]))
    return finder.candidate_from_record(rec).network


def table_index(decoded, strips, cell):
    """Index of a cell of the board in the decoded table, worked out here
    from the layout: strip k of a row's number cells is k columns in from the
    grid's left, the first grid cell sits 2 + strips in."""
    r, c = cell
    g = 2 + strips
    return (g + c) + (g + r) * (decoded.nx + 4)


def hunt(tmp, name, *flags):
    out = Path(tmp) / name
    r = run_cli(
        FINDER,
        *("--rows", "4", "--cols", "4", "--timeout", "10", "--engine", "pysat-lazy"),
        *flags,
        *("--out", str(out), "--seeds=0:6", "--workers", "1"),
    )
    assert r.returncode == 0, r.stderr[-300:]
    return out


RULES = (
    "U-Bahn:\n"
    "Draw in the dotted grid a single connected network of lines going "
    "through the centers of some orthogonally adjacent cells, which may "
    "branch or turn, but may not have any dead ends.\n"
    "Cells above and to the left of the grid have a value that indicates "
    "how many times a given tile (i.e. a blank, cross, branch, straight "
    "line, or turn), including its rotations, will appear in that row or "
    "column.\n"
    "Choco-Banana:\n"
    "Assign each grid cell a digit from 0 to 4 as follows: empty cell = 0, "
    "corner = 1, straight line = 2, branch = 3, cross = 4.\n"
    "Among both grid cells and clue cells, every group of orthogonally "
    "connected cells with even values is a rectangle (chocolate), and every "
    "group of orthogonally connected cells with odd values is not a "
    "rectangle (banana). Note: squares are rectangles.\n"
    "A digit in a circle counts the number of cells of the chocolate or "
    "banana region that circle lies in."
)

# Decision log, § Hybrid: Battenberg markings.
MARKING_RULE = (
    "A checkerboard symbol on the corner shared by four cells, grid cells "
    "or clue cells, indicates that those four cells form a checkerboard of "
    "odd and even values: diagonally opposite cells have the same parity, "
    "and cells sharing an edge have different parity."
)
ONLY_RULE = (
    "All possible checkerboard symbols are given: no other 2x2 group of "
    "cells, grid cells or clue cells, forms such a checkerboard."
)


def link_of(out, seed):
    return (out / "links" / f"{seed}.txt").read_text().strip()


def circles_of(decoded):
    return {i: v for i, v in decoded.symbol.items() if v[1] == "circle_L"}


def test_the_hunt_found_examples():
    with tempfile.TemporaryDirectory() as tmp:
        out = hunt(tmp, "plain")
        records = read_jsonl(out / "examples.jsonl")
        seeds = [
            e["seed"]
            for e in read_jsonl(out / "progress.jsonl")
            if e.get("outcome") == "example"
        ]
        assert len(records) >= 2, f"the hunt found examples ({len(records)})"
        for rec, seed in zip(records, seeds, strict=True):  # noqa: B007
            net = network_of(rec)
            board = hybrid.values(net, 4, 4)
            valid = hybrid.valid_circles(board)
            grid_valid = [c for c in valid if min(c) >= 0]
            number_valid = [c for c in valid if min(c) < 0]
            if grid_valid and number_valid:
                break
        assert grid_valid and number_valid, (
            f"an example has a valid circle on a grid cell and on a number "
            f"cell ({len(grid_valid)}, {len(number_valid)})"
        )
        circle_grid, circle_number = grid_valid[0], number_valid[0]
        circled = [circle_grid, circle_number]
        given = [c for c in board if min(c) < 0 and c not in circled][:3]
        wanted_circles = [hybrid.cell_name(c) for c in circled]
        wanted_numbers = [hybrid.cell_name(c) for c in given]

        # One flag set names the same cells for every example, so the circles
        # are checked on a hunt directory holding the one example they are valid on.
        r = run_cli(FINDER, "links", str(out))
        names = sorted(p.name for p in (out / "links").glob("*.txt"))
        assert (
            r.returncode == 0
            and names == sorted(f"{s}.txt" for s in seeds)
            and len(r.stdout) + len(r.stderr) < 500
            and "penpa-edit" not in r.stdout + r.stderr
        ), "with no flags, one link file per example, named by seed, no link printed"
        out = Path(tmp) / "one"
        out.mkdir()
        (out / "run.json").write_text(RUN_JSON)
        (out / "examples.jsonl").write_text(json.dumps(rec) + "\n")
        (out / "progress.jsonl").write_text(
            json.dumps({"seed": seed, "outcome": "example"}) + "\n"
        )
        r = run_cli(
            FINDER,
            "--circles",
            " ".join(wanted_circles),
            "--numbers",
            " ".join(wanted_numbers),
            "links",
            str(out),
        )
        assert r.returncode == 0, f"`links` exits 0 ({r.stderr[-300:]})"
        assert (
            len(r.stdout) + len(r.stderr) < 500
            and "penpa-edit" not in r.stdout + r.stderr
        ), "`links` prints no link"
        text = (out / "links" / f"{seed}.txt").read_text().strip()
        d = Decoded(text)
        assert (d.nx, d.ny) == (8, 8), "the board is 4x4 plus four strips each way"
        got_circles = {i for i, v in d.symbol.items() if v[1] == "circle_L"}
        assert got_circles == {table_index(d, 4, c) for c in circled}, (
            "the circles sit on exactly the asked cells"
        )
        assert all(d.symbol[i] == [1, "circle_L", 1] for i in got_circles), (
            "a circle is the plain white one in the first layer"
        )
        digits = {i: v[0] for i, v in d.number.items() if v[0].isdigit()}
        assert digits == {table_index(d, 4, c): str(board[c]) for c in given}, (
            "the printed numbers are exactly the given ones, with their values"
        )
        assert len(d.number) == len(given), "no other number cell holds any text"
        hidden = [c for c in circled if min(c) < 0]
        assert hidden and all(
            table_index(d, 4, c) in got_circles and table_index(d, 4, c) not in d.number
            for c in hidden
        ), "a circled number cell that is not given has a circle and no digit"
        assert edges_of(d, 4) == net, "the answer decodes to the record's edges"
        assert d.rules == RULES, "the rules text is the pasted one"
        assert d.grid_style[0] == "2" and d.mode["grid"][0] == "2", (
            "the grid is drawn dotted, in the payload and in the mode object"
        )
        assert [k for k, v in d.flags.items() if v] == ["sol_loopline"], (
            "the answer check is lines only"
        )
        plain = penpa.link(4, 4, net)
        assert (
            parameter(text, "a") == parameter(plain, "a")
            and Decoded(plain).flags == d.flags
        ), "the answer part is the plain link's for the same network"

        both = circle_number
        r = run_cli(
            FINDER,
            "--circles",
            hybrid.cell_name(both),
            "--numbers",
            hybrid.cell_name(both),
            "links",
            str(out),
        )
        d = Decoded((out / "links" / f"{seed}.txt").read_text().strip())
        i = table_index(d, 4, both)
        assert (
            r.returncode == 0
            and i in d.symbol
            and d.number.get(i, [None])[0] == str(board[both])
        ), "a circled given number shows the circle and its number"

        r = run_cli(FINDER, "links", str(out))
        d = Decoded((out / "links" / f"{seed}.txt").read_text().strip())
        assert (
            r.returncode == 0
            and not [v for v in d.symbol.values() if v[1] == "circle_L"]
            and not d.number
        ), "with no flags no circle and no number is drawn"

        invalid = next(c for c in board if c not in valid)
        before = (out / "links" / f"{seed}.txt").read_text()
        (out / "links" / "999.txt").write_text("stale\n")
        r = run_cli(FINDER, "--circles", hybrid.cell_name(invalid), "links", str(out))
        assert (
            r.returncode == 2
            and hybrid.cell_name(invalid) in r.stderr
            and f"value {board[invalid]}" in r.stderr
        ), "an invalid circle exits 2 and names the cell and its value"
        assert (out / "links" / "999.txt").exists() and (
            out / "links" / f"{seed}.txt"
        ).read_text() == before, (
            "a refused run leaves the link set as it was: the stale file stays "
            "and the seed's link is unchanged"
        )
        r = run_cli(FINDER, "links", str(out))
        assert r.returncode == 0 and not (out / "links" / "999.txt").exists(), (
            "a rerun replaces the link set"
        )

        r = run_cli(FINDER, "--circles", "r9c9", "links", str(out))
        assert r.returncode == 2 and "circle r9c9 is off the 4x4 board" in r.stderr, (
            "a circle off the board is refused by name"
        )
        r = run_cli(
            FINDER, "--numbers", "r1:turn", "classify", "--rows", "4", "--cols", "4"
        )
        assert r.returncode == 2 and "--numbers is for `links` only" in r.stderr, (
            "--numbers outside `links` is refused, not ignored"
        )
        r = run_cli(FINDER, "--numbers", "r1c1", "links", str(out))
        assert r.returncode == 2 and "r1c1" in r.stderr, (
            "a grid cell as a given number is refused by name"
        )
        r = run_cli(FINDER, "--numbers", "r1:blank", "links", str(out))
        assert r.returncode == 2 and "r1:blank" in r.stderr, (
            "a blank number cell on a four-strip board is refused"
        )
        r = run_cli(FINDER, "links", str(Path(tmp) / "nowhere"))
        assert r.returncode == 2 and "not an existing directory" in r.stderr, (
            "a missing directory exits 2, saying it is not an existing directory"
        )

        outcomes = set()
        for k, (rec_k, seed_k) in enumerate(zip(records, seeds, strict=True)):
            one_k = Path(tmp) / f"strip-{k}"
            one_k.mkdir()
            (one_k / "run.json").write_text(RUN_JSON)
            (one_k / "examples.jsonl").write_text(json.dumps(rec_k) + "\n")
            (one_k / "progress.jsonl").write_text(
                json.dumps({"seed": seed_k, "outcome": "example"}) + "\n"
            )
            net_k = network_of(rec_k)
            why = hybrid.why_not_hybrid(
                net_k, hybrid.Conditions(4, 4, circles=frozenset(()), blank_strip=True)
            )
            r = run_cli(FINDER, "--blank-strip", "links", str(one_k))
            outcomes.add("refused" if why else "drawn")
            if why:
                good = r.returncode == 2 and why in r.stderr
                good = good and not (one_k / "links").exists()
            else:
                d_k = Decoded((one_k / "links" / f"{seed_k}.txt").read_text().strip())
                good = r.returncode == 0 and (d_k.nx, d_k.ny) == (9, 9)
            assert good, f"--blank-strip on a four-strip record {k}: {why or 'drawn'}"
        assert outcomes == {"refused", "drawn"}, (
            "the records reach both ways, one refused and one drawn"
        )

        five = hunt(tmp, "five", "--blank-strip")
        r = run_cli(FINDER, "--numbers", "r1:blank", "links", str(five))
        seed5 = next(
            e["seed"]
            for e in read_jsonl(five / "progress.jsonl")
            if e.get("outcome") == "example"
        )
        d5 = Decoded((five / "links" / f"{seed5}.txt").read_text().strip())
        rec5 = read_jsonl(five / "examples.jsonl")[
            [
                e["seed"]
                for e in read_jsonl(five / "progress.jsonl")
                if e.get("outcome") == "example"
            ].index(seed5)
        ]
        value5 = hybrid.values(network_of(rec5), 4, 4, True)[0, -5]
        assert (
            r.returncode == 0
            and (d5.nx, d5.ny) == (9, 9)
            and {i: v[0] for i, v in d5.number.items() if v[0].isdigit()}
            == {table_index(d5, 5, (0, -5)): str(value5)}
        ), (
            "a hunt with the blank strip links a nine-wide board with the blank "
            "number printed, and it is the grid's blank count"
        )


def test_the_hunt_s_one_grid_has_the_checkerboard_windows_r1():
    with tempfile.TemporaryDirectory() as tmp:
        out = hunt(tmp, "marked", "--engine", "pysat-lazy", "--battenberg", "r1c3")
        (seed,) = [
            e["seed"]
            for e in read_jsonl(out / "progress.jsonl")
            if e.get("outcome") == "example"
        ]
        (rec,) = read_jsonl(out / "examples.jsonl")
        assert rec["checkerboard_windows"] == ["r1:turn", "r1c3", "r2:turn"], (
            "the hunt's one grid has the checkerboard windows r1:turn, r1c3, r2:turn"
        )
        shown = ["--circles", "c1:turn", "--numbers", "c1:turn r2:cross"]
        r = run_cli(FINDER, *shown, "links", str(out))
        without = link_of(out, seed)
        d0 = Decoded(without)
        assert r.stdout.strip().endswith("\n1 circles and 2 numbers given"), (
            "with no --battenberg `links` counts circles and numbers only, as "
            f"before the condition ({r.stdout.strip()!r})"
        )
        assert (
            r.returncode == 0
            and not [v for v in d0.symbol.values() if v[1] == "sudokuetc"]
            and d0.rules == RULES
        ), (
            "with no --battenberg the link carries no checkerboard symbol and "
            "the pasted rules"
        )

        r = run_cli(FINDER, *shown, "--battenberg", "r1c3 r1:turn", "links", str(out))
        assert r.returncode == 0, f"`links --battenberg` exits 0 ({r.stderr[-300:]})"
        text = link_of(out, seed)
        d = Decoded(text)
        marked = {i: v for i, v in d.symbol.items() if v[1] == "sudokuetc"}
        assert battenberg_vertices(d, 4) == {(0, 2), (0, -1)} and len(marked) == 2, (
            "the link decodes back to exactly the named markings, each on the "
            f"vertex at its window's centre ({battenberg_vertices(d, 4)})"
        )
        assert all(v == [1, "sudokuetc", 2] for v in marked.values()), (
            "a marking is Penpa+'s checkerboard symbol, drawn over the grid lines"
        )
        assert (
            circles_of(d) == circles_of(d0)
            and len(circles_of(d)) == 1
            and d.number == d0.number
            and {i: v for i, v in d.symbol.items() if i not in marked} == d0.symbol
        ), "the circles, the given numbers and every other symbol are unchanged"
        assert (
            parameter(text, "a") == parameter(without, "a")
            and edges_of(d, 4) == network_of(rec)
            and [k for k, v in d.flags.items() if v] == ["sol_loopline"]
        ), "the answer part is unchanged, and the check is lines only"
        assert d.rules == RULES + "\n" + MARKING_RULE, (
            "the rules text gains the marking's sentence and no other"
        )
        assert (
            "2 Battenberg markings" in r.stdout
            and "penpa-edit" not in r.stdout + r.stderr
        ), "`links` says how many markings it gave and prints no link"

        every = "r1:turn r1c3 r2:turn"
        r = run_cli(
            FINDER, "--battenberg", every, "--battenberg-only", "links", str(out)
        )
        d = Decoded(link_of(out, seed))
        assert (
            r.returncode == 0
            and battenberg_vertices(d, 4) == {(0, -1), (0, 2), (1, -1)}
            and d.rules == RULES + "\n" + MARKING_RULE + "\n" + ONLY_RULE
        ), (
            f"`links --battenberg-only` with every checkerboard window marked "
            f"shows the three and adds the second sentence ({r.stderr[-200:]})"
        )

        before = link_of(out, seed)
        for name, flags, reason in (
            (
                "a window that is no checkerboard window in the example",
                ["--battenberg", "r1c3 r1c1"],
                "Battenberg marking at r1c1: not a checkerboard window",
            ),
            (
                "a checkerboard window left unmarked under --battenberg-only",
                ["--battenberg", "r1c3", "--battenberg-only"],
                "checkerboard window at r1:turn has no Battenberg marking",
            ),
            (
                "a window that is not wholly on the board",
                ["--battenberg", "r4c4"],
                "Battenberg marking at r4c4: r4c5 is off the board",
            ),
            (
                "a name that is no cell",
                ["--battenberg", "r1"],
                "--battenberg: a cell is",
            ),
        ):
            r = run_cli(FINDER, *flags, "links", str(out))
            assert (
                r.returncode == 2
                and reason in r.stderr
                and link_of(out, seed) == before
            ), f"links refuses {name}, exit 2, naming it ({r.stderr.strip()[-160:]!r})"

    try:
        penpa.link(
            4,
            4,
            network_of(rec),
            hybrid=penpa.Hybrid(frozenset(), frozenset(), {(3, 3)}),
        )
        refused = "no error"
    except ValueError as e:
        refused = str(e)
    assert refused == "Battenberg marking at r4c4: r4c5 is off the board", (
        f"`penpa.link` refuses a marked window off the board with `hybrid.py`'s "
        f"one message ({refused!r})"
    )


def test_help_names_battenberg_and_battenberg_only():
    r = run_cli(FINDER, "--help")
    assert (
        r.returncode == 0
        and "--battenberg " in r.stdout
        and "--battenberg-only" in r.stdout
    ), "--help names `--battenberg` and `--battenberg-only`"
