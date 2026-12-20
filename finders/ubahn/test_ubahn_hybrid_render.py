"""The hybrid grid's picture (#791), read back by pixel.

The grid is the decision log's one 4x4 grid with `c1:turn` and `r2c4`
circled (§ Hybrid), drawn above `GRID` below with its regions worked out by
hand. Then the `render` command, black-box, over a hunt directory written
here by hand. The same grid has three checkerboard windows, so it is also
where the checkerboard symbol is read back (spec #20, #23). A ring is drawn
on a circle that is a condition and on no other valid circle (#31). No solver
runs;
about six seconds, a dozen and a half subprocess starts.

    uv run pytest finders/ubahn/test_ubahn_hybrid_render.py
"""

import json
import sys
import tempfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import hybrid
import hybrid_engines
import hybrid_render
import network
from cli_checks import run_cli

FINDER = HERE / "hybrid_finder.py"


def cell(name):
    return hybrid.parse_cell(name)


def fill(picture, name):
    """The colour a cell is filled with: a pixel just inside its corner,
    clear of its number, a ring and the network through its centre."""
    x0, y0, _, _ = picture.box(cell(name))
    return picture.image.getpixel((x0 + 8, y0 + 8))


def count(picture, name, colour):
    x0, y0, x1, y1 = picture.box(cell(name))
    return sum(
        picture.image.getpixel((x, y)) == colour
        for x in range(x0, x1)
        for y in range(y0, y1)
    )


def centre(picture, name):
    x0, y0, x1, y1 = picture.box(cell(name))
    return (x0 + x1) // 2, (y0 + y1) // 2


VALID = ["c1:turn", "r1:turn", "r2c4", "r3c4"]


def ring(picture, name):
    """The colours where a ring runs through a cell, a set: the four points
    on the ring's line that lie on the cell's diagonals, clear of its number,
    the network through its centre and a symbol on its corner."""
    x, y = centre(picture, name)
    return {
        picture.image.getpixel((x + dx, y + dy)) for dx in (-18, 18) for dy in (-18, 18)
    }


def ringed(picture):
    return sorted(
        hybrid.cell_name(c)
        for c in picture.board
        if count(picture, hybrid.cell_name(c), hybrid_render.GIVEN_RING) > 200
    )


# Checkerboard windows (#23), by hand from the board above: c1:turn is 2 1
# over 1 2, c2:turn is 1 0 over 2 1, both across the turn strip and the
# grid, and r3c1 is 1 4 over 0 3, on the grid. Each has a small checkerboard
# symbol at its centre, the corner its four cells share: the symbol's
# top-left and bottom-right quarters in the symbol's colour, the other two
# white.
WINDOWS = ["c1:turn", "c2:turn", "r3c1"]


def symbol(picture, corner, image=None):
    _, _, x, y = picture.box(corner)
    quarters = [
        (image or picture.image).getpixel((x + dx, y + dy))
        for dx, dy in ((-4, -4), (3, 3), (3, -4), (-4, 3))
    ]
    white = hybrid_render.BACKGROUND
    if quarters[0] == quarters[1] != white and quarters[2:] == [white, white]:
        return quarters[0]
    return None


def weight(picture, name, colour):
    _, _, x, y = picture.box(cell(name))
    return sum(
        picture.image.getpixel((x + dx, y + dy)) == colour
        for dx in range(-16, 16)
        for dy in range(-16, 16)
    )


def symbols(picture, depth=4, image=None):
    return {
        hybrid.cell_name((r, c)) if (r, c) in picture.board else str((r, c)): colour
        for r in range(-depth, 4)
        for c in range(-depth, 4)
        if (colour := symbol(picture, (r, c), image)) is not None
    }


def hunt_dir(parent, name, records):
    out = Path(parent) / name
    out.mkdir()
    (out / "run.json").write_text('{"argv": ["--out", "x", "--seeds", "0:1"]}\n')
    (out / "examples.jsonl").write_text(
        "".join(json.dumps(record) + "\n" for record in records.values())
    )
    events = [{"seed": 0, "outcome": "empty"}]
    events += [{"seed": seed, "outcome": "example"} for seed in records]
    (out / "progress.jsonl").write_text(
        "".join(json.dumps(event) + "\n" for event in events)
    )
    return out


def decoded(path):
    if not Path(path).is_file():
        return None, None
    with Image.open(path) as image:
        image.load()
        return image.format, image.convert("RGB")


def same(image, picture):
    return (
        image is not None
        and image.size == picture.image.size
        and image.tobytes() == picture.image.tobytes()
    )


def names(directory):
    return sorted(p.name for p in directory.iterdir())


def test_a_chocolate_cell_is_filled_with_the_chocolate_colour():

    # The board, number cells and all (cross, branch, straight, turn from the
    # outside in):
    #
    #              0  1  0  0
    #              1  1  4  0
    #              0  1  0  2
    #              2  1  0  2
    #  0  1  1  2  ┌─────┬──┐
    #  0  3  1  0  ├──┬──┤  │
    #  1  1  1  1  └──┼──┤  │
    #  0  1  0  2     └──┴──┘
    #
    # Its two bananas: column 2's four number cells with c1:branch (5 cells), and
    # the 20 cells around r1c1. r1c2, a straight on its own, is a chocolate of 1.
    GRID = network.from_drawing(["┌─┬┐", "├┬┤│", "└┼┤│", " └┴┘"])
    GIVEN = [hybrid.parse_cell(name) for name in ("c1:turn", "r2c4")]

    picture = hybrid_render.Picture(GRID, 4, 4, GIVEN)

    assert (
        fill(picture, "r1c2") == hybrid_render.CHOCOLATE
        and fill(picture, "c3:branch") == hybrid_render.CHOCOLATE
    ), (
        "a chocolate cell is filled with the chocolate colour, grid cell and "
        "number cell alike"
    )
    assert (
        fill(picture, "r1c1") != hybrid_render.CHOCOLATE
        and fill(picture, "c2:turn") != hybrid_render.CHOCOLATE
    ), "a banana cell's fill is not the chocolate's"
    assert fill(picture, "r1c1") == fill(picture, "r3:turn") and fill(
        picture, "c2:turn"
    ) == fill(picture, "c1:branch"), (
        "two cells of one banana share a tint, grid cell and number cell alike"
    )
    assert fill(picture, "r1c1") != fill(picture, "c2:turn"), (
        "two separate bananas have different tints"
    )
    assert (
        picture.image.getpixel((hybrid_render.MARGIN + 8, hybrid_render.MARGIN + 8))
        == hybrid_render.BACKGROUND
    ), "the corner above and left of the strips is off the board: background"
    assert (
        sorted(map(hybrid.cell_name, hybrid.valid_circles(picture.board))) == VALID
    ), "the rule reader's valid circles are the four worked out by hand"

    assert all(
        ring(picture, name) == {hybrid_render.GIVEN_RING}
        and count(picture, name, hybrid_render.GIVEN_RING) > 600
        for name in ("c1:turn", "r2c4")
    ), (
        "a circle that is a condition has a whole ring in the given colour, "
        "heavier than a symbol's outline"
    )
    assert ringed(picture) == ["c1:turn", "r2c4"], (
        f"a ring is drawn on those two cells and on no other ({ringed(picture)})"
    )
    assert all(
        ring(picture, name) == {fill(picture, name)}
        and not count(picture, name, hybrid_render.GIVEN_RING)
        for name in ("r1:turn", "r3c4")
    ), (
        "a valid circle that is no condition has no ring: where one would run, "
        "the cell's own fill"
    )
    bare = hybrid_render.Picture(GRID, 4, 4)
    assert ringed(bare) == [] and all(
        ring(bare, name) == {fill(bare, name)} for name in VALID
    ), "with no condition no cell has a ring, the four valid circles included"
    assert [
        hybrid.cell_name(w) for w in hybrid.checkerboard_windows(picture.board)
    ] == WINDOWS, (
        "the rule reader's checkerboard windows are the three worked out by hand"
    )

    assert symbols(picture) == dict.fromkeys(WINDOWS, hybrid_render.WINDOW), (
        f"a symbol sits at the centre of each checkerboard window and nowhere "
        f"else, plain when no window is a condition ({symbols(picture)})"
    )
    marked = hybrid_render.Picture(GRID, 4, 4, GIVEN, battenberg=[cell("c1:turn")])
    assert symbols(marked) == {
        "c1:turn": hybrid_render.GIVEN_RING,
        "c2:turn": hybrid_render.WINDOW,
        "r3c1": hybrid_render.WINDOW,
    }, (
        "a window that is a condition has its symbol in the given colour, the "
        f"others stay plain ({symbols(marked)})"
    )
    plain_weight = weight(marked, "c2:turn", hybrid_render.WINDOW)
    assert (
        plain_weight > 50
        and weight(marked, "c1:turn", hybrid_render.GIVEN_RING) > 1.5 * plain_weight
    ), (
        f"and it is the heavier of the two ({plain_weight} pixels plain, "
        f"{weight(marked, 'c1:turn', hybrid_render.GIVEN_RING)} as a condition)"
    )
    assert all(
        ring(marked, name) == {hybrid_render.GIVEN_RING} for name in ("c1:turn", "r2c4")
    ) and all(
        ring(marked, name) == {fill(marked, name)} for name in ("r1:turn", "r3c4")
    ), (
        "the rings are the same with a marking: the two conditions ringed in the "
        "given colour, the other two valid circles bare"
    )
    try:
        hybrid_render.Picture(GRID, 4, 4, battenberg=[cell("r1c1")])
        raise AssertionError("a marking on a window that is no checkerboard is refused")
    except ValueError as e:
        assert "Battenberg marking at r1c1" in str(e), (
            f"a marking on a window that is no checkerboard is refused ({e})"
        )

    x, y = centre(picture, "r1c1")
    assert picture.image.getpixel((x - 3, y - 3)) == hybrid_render.NETWORK, (
        "a pixel at the outer corner of a turn is the network's colour"
    )
    x2, _ = centre(picture, "r1c2")
    assert picture.image.getpixel(((x + x2) // 2, y)) == hybrid_render.NETWORK, (
        "the network runs along an edge that is on, r1c1 to r1c2"
    )
    _, y2 = centre(picture, "r2c2")
    assert picture.image.getpixel((x2, (y + y2) // 2)) != hybrid_render.NETWORK, (
        "and not along one that is off, r1c2 to r2c2"
    )
    assert not count(picture, "r4c1", hybrid_render.NETWORK), (
        "a blank cell, r4c1, has no network in it"
    )

    # FULL, every edge on, is a hybrid grid with four strips and with five.
    FULL = network.from_drawing(["┌┬┬┐", "├┼┼┤", "├┼┼┤", "└┴┴┘"])
    FINDER_READER = hybrid_engines.HybridFinder(hybrid.Conditions(4, 4))

    def record_of(net, circles=()):
        conditions = hybrid.Conditions(
            4, 4, frozenset(hybrid.parse_cell(c) for c in circles)
        )
        return FINDER_READER.record(hybrid_engines.Candidate(conditions, net))

    GRID_RECORD = record_of(GRID, ("c1:turn", "r2c4"))
    FULL_RECORD = record_of(FULL)

    four = hybrid_render.Picture(FULL, 4, 4)
    five = hybrid_render.Picture(FULL, 4, 4, blank_strip=True)
    assert five.image.size == tuple(
        side + hybrid_render.CELL for side in four.image.size
    ), "the blank strip adds one strip to each side of the picture"
    assert fill(five, "c1:blank") == hybrid_render.CHOCOLATE, (
        "the fifth strip's number cells are drawn: c1:blank is filled"
    )

    with tempfile.TemporaryDirectory() as d:
        out = hunt_dir(d, "hunt", {3: GRID_RECORD, 7: FULL_RECORD})
        (out / "renders").mkdir()
        (out / "renders" / "99.png").write_text("left by an earlier example list")
        r = run_cli(FINDER, "render", str(out))
        assert r.returncode == 0, f"`render DIR` exits 0 (stderr: {r.stderr[-500:]})"
        assert names(out / "renders") == ["3.png", "7.png"], (
            "one PNG per example, named by seed, and nothing else: no temporary "
            f"file, no picture of an earlier list ({names(out / 'renders')})"
        )
        pictures = {seed: decoded(out / "renders" / f"{seed}.png") for seed in (3, 7)}
        assert all(kind == "PNG" for kind, _ in pictures.values()), (
            "each file decodes as a PNG"
        )
        assert same(pictures[3][1], picture), (
            "seed 3's picture is the grid's, its two conditions ringed as given"
        )
        assert same(pictures[7][1], four), "seed 7's picture is the other grid's"
        assert pictures[3][1] is not None and set(
            symbols(picture, image=pictures[3][1]).values()
        ) == {hybrid_render.WINDOW}, (
            "a record older than the condition is drawn with plain symbols only"
        )
        assert (
            "2 pictures" in r.stdout
            and str(out / "renders") in r.stdout
            and len(r.stdout) + len(r.stderr) < 500
            and "http" not in r.stdout + r.stderr
        ), "`render` says how many it wrote and where, and prints no link"

        one = Path(d) / "one.png"
        r = run_cli(FINDER, "render", str(out), "--seed", "7", "--png", str(one))
        assert (
            r.returncode == 0
            and same(decoded(one)[1], four)
            and names(Path(d)) == ["hunt", "one.png"]
        ), (
            f"`render DIR --seed 7 --png FILE` writes that one grid to FILE "
            f"(stderr: {r.stderr[-300:]})"
        )
        assert (
            len(r.stdout) + len(r.stderr) < 500 and "http" not in r.stdout + r.stderr
        ), "and prints no link"

        r = run_cli(
            FINDER,
            "render",
            str(out),
            "--seed",
            "7",
            "--png",
            str(one),
            "--blank-strip",
        )
        assert r.returncode == 0 and same(decoded(one)[1], five), (
            f"`--blank-strip` draws five strips (stderr: {r.stderr[-300:]})"
        )
        with_blank = hunt_dir(d, "blank", {7: {**FULL_RECORD, "blank_strip": True}})
        r = run_cli(FINDER, "render", str(with_blank))
        assert r.returncode == 0 and same(
            decoded(with_blank / "renders" / "7.png")[1], five
        ), "a record of a hunt with the blank strip on is drawn with five strips"

        with_markings = hunt_dir(
            d,
            "markings",
            {3: {**GRID_RECORD, "battenberg": ["c1:turn"], "battenberg_only": False}},
        )
        r = run_cli(FINDER, "render", str(with_markings))
        assert (
            r.returncode == 0
            and same(decoded(with_markings / "renders" / "3.png")[1], marked)
            and not same(decoded(with_markings / "renders" / "3.png")[1], picture)
        ), (
            f"`render` over a hunt with markings draws the marked window as a "
            f"condition (stderr: {r.stderr[-300:]})"
        )

        before = {p.name: p.read_bytes() for p in (out / "renders").iterdir()}
        r = run_cli(FINDER, "render", str(out), "--blank-strip")
        assert (
            r.returncode == 2
            and "seed 3" in r.stderr
            and "c1:blank" in r.stderr
            and not r.stdout
        ), (
            f"`render DIR --blank-strip` refuses seed 3, exit 2, naming the seed "
            f"and the broken rule ({r.stderr.strip()!r})"
        )
        assert {
            p.name: p.read_bytes() for p in (out / "renders").iterdir()
        } == before, "and leaves renders/ as it was"

        dead_end = hunt_dir(
            d,
            "dead-end",
            {1: FULL_RECORD, 2: {**FULL_RECORD, "h": ["011", "111", "111", "111"]}},
        )
        plain = hunt_dir(
            d,
            "plain",
            {1: {k: v for k, v in FULL_RECORD.items() if k != "circles"}},
        )
        for name, args, reason in (
            ("a directory that is no hunt's", [d], "examples.jsonl"),
            (
                "a seed with no example",
                [str(out), "--seed", "0", "--png", str(one)],
                "seed 0",
            ),
            ("--seed with no --png", [str(out), "--seed", "7"], "--png"),
            ("--png with no --seed", [str(out), "--png", str(one)], "--seed"),
            ("a network with a dead end", [str(dead_end)], "dead end"),
            ("a record with no circles, a plain hunt's", [str(plain)], "'circles'"),
        ):
            r = run_cli(FINDER, "render", *args)
            assert r.returncode == 2 and reason in r.stderr and not r.stdout, (
                f"render refuses {name}, exit 2, naming {reason!r} ({r.stderr.strip()[-200:]!r})"
            )
        assert not (dead_end / "renders").exists(), (
            "a grid refused after a good one leaves no renders/ behind"
        )


def test_help_names_the_render_command_and_its_flags():

    r = run_cli(FINDER, "--help")
    assert r.returncode == 0 and all(
        word in r.stdout for word in ("render", "--seed", "--png")
    ), "--help names the render command and its flags"
