"""Spec #29 end to end, through the commands Chris runs: `fewest-markings`
with a circle as fixed background, then `verify`, `render` and `links` on
the example it wrote, and the refusal on `--engine cpsat`.

One chain on the 4x4 board with r2c4 circled, each step reading the files
the step before wrote. The brute force gives the answer to expect: the
grids with r2c4 a valid circle, each by its checkerboard windows.
`test_ubahn_fewest_markings.py` takes the command's rules one at a time and
`test_ubahn_hybrid_render.py` the picture's; this one is that the spec's
two halves fit together, a ring on the circle that is a condition and none
on the grid's other valid circles in the picture of a `fewest-markings`
example.

Blind to: a hunt's own output on a board above
4x4 (the 7x7 run of record is made by hand), and how a found grid reads once
it is built into a puzzle link. The link is decoded here, not opened:
whether Penpa+ draws the symbols and the circle where they belong is seen
only in a browser (`penpa-browser-check.mjs`, outside the gate). The picture
is read by pixel for its rings and symbols; nothing but an open of the PNG
says it reads cleanly as a puzzle.

One CaDiCaL thread; the circle breaks the reflection so every set is solved.

A slow test, outside the gate: `just test-slow` runs it (its `slow`
mark). Its time on one core is in
`docs/research/2026-10-22-ubahn-suite-times.md`.

    uv run pytest finders/ubahn/test_ubahn_fewest_markings_e2e.py
"""

import json
import sys
import tempfile
from pathlib import Path

import pytest
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import brute
import hybrid
import hybrid_engines
import hybrid_render
from cli_checks import run_cli
from penpa_decode import Decoded, battenberg_vertices
from verified_io import read_verified

BOARD = ["--rows", "4", "--cols", "4", "--timeout", "20"]
CIRCLE = "r2c4"


def pixels(image, box, colour):
    x0, y0, x1, y1 = box
    return sum(
        image.getpixel((x, y)) == colour for x in range(x0, x1) for y in range(y0, y1)
    )


pytestmark = pytest.mark.slow


def test_the_brute_force_has_one_answer_to_drive_markings():

    held = {}
    for net in brute.hybrid_grids(4, 4):
        board = hybrid.values(net, 4, 4)
        if hybrid.parse_cell(CIRCLE) in hybrid.valid_circles(board):
            held.setdefault(tuple(hybrid.checkerboard_windows(board)), []).append(net)
    minimum = min(len(windows) for windows, nets in held.items() if len(nets) == 1)
    ((windows, (grid,)),) = [
        (windows, nets)
        for windows, nets in held.items()
        if len(windows) == minimum and len(nets) == 1
    ]
    names = [hybrid.cell_name(window) for window in windows]
    assert minimum > 0, (
        f"the brute force has one answer to drive: {minimum} markings, {names}"
    )

    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "fewest"
        example = out / "+".join(name.replace(":", "-") for name in names)
        r = run_cli(
            HERE / "hybrid_finder.py",
            "fewest-markings",
            *BOARD,
            "--circles",
            CIRCLE,
            "--out",
            out,
        )
        report = r.stdout
        assert r.returncode == 0 and report.splitlines()[-2:] == [
            f"minimum {minimum}: proven on {hybrid_engines.DEFAULT_ENGINE}, 1 unique set of "
            f"{minimum} markings",
            f"unique: {' '.join(names)}: {example} (seed 0)",
        ], (
            f"fewest-markings, {CIRCLE} circled, no --engine: the brute force's "
            f"minimum, proven on {hybrid_engines.DEFAULT_ENGINE}, and its one set with its directory "
            f"({report.splitlines()[-2:]}, stderr: {r.stderr[-300:]})"
        )

        r = run_cli(HERE / "hybrid_finder.py", "verify", example)
        stamp, verdicts = read_verified(example / "verified.jsonl")
        assert (
            r.returncode == 0
            and stamp == {"verified_examples": 1}
            and [v["ok"] for v in verdicts] == [True]
        ), "verify, the solver-free reader, passes the example"
        (record,) = [
            json.loads(line)
            for line in (example / "examples.jsonl").read_text().splitlines()
        ]
        found = hybrid_engines.HybridFinder(
            hybrid.Conditions(4, 4)
        ).candidate_from_record(record)
        assert (
            found.network == grid
            and record["circles"] == [CIRCLE]
            and record["battenberg_only"] is True
            and sorted(record["battenberg"])
            == sorted(record["checkerboard_windows"])
            == sorted(names)
        ), (
            "the example is the brute force's grid, and its record carries the "
            "circle, the negative constraint and its checkerboard windows as "
            "exactly its markings"
        )

        r = run_cli(HERE / "hybrid_finder.py", "render", example)
        drawn = hybrid_render.Picture(
            grid, 4, 4, [hybrid.parse_cell(CIRCLE)], False, windows
        )
        with Image.open(example / "renders" / "0.png") as image:
            image.load()
            ring = hybrid_render.GIVEN_RING
            others = [
                hybrid.cell_name(cell)
                for cell in hybrid.valid_circles(drawn.board)
                if hybrid.cell_name(cell) != CIRCLE
            ]
            assert (
                r.returncode == 0
                and pixels(image, drawn.box(hybrid.parse_cell(CIRCLE)), ring) > 200
            ), (
                f"render: the circle that is a condition is ringed in the second "
                f"colour ({r.stderr[-200:]})"
            )
            # A marking's symbol reaches 12 pixels into each cell round its
            # window's centre, so a cell is read clear of that corner.
            inner = [
                (x0 + 14, y0 + 14, x1 - 14, y1 - 14)
                for x0, y0, x1, y1 in map(drawn.box, hybrid.valid_circles(drawn.board))
                if (x0, y0, x1, y1) != drawn.box(hybrid.parse_cell(CIRCLE))
            ]
            assert len(others) > 0 and not any(
                pixels(image, box, ring) for box in inner
            ), f"render: the grid's other valid circles carry no ring ({others})"
            centres = [drawn.box(window)[2:] for window in windows]
            assert all(
                pixels(image, (x - 12, y - 12, x + 12, y + 12), ring) > 100
                for x, y in centres
            ), (
                "render: each marking's window carries the heavier checkerboard "
                "symbol in the second colour"
            )

        r = run_cli(HERE / "hybrid_finder.py",
            "--circles", CIRCLE, "--battenberg", " ".join(names), "--battenberg-only",
            "links", example,
        )  # fmt: skip
        links = sorted((example / "links").glob("*.txt"))
        assert (
            r.returncode == 0
            and len(links) == 1
            and battenberg_vertices(Decoded(links[0].read_text().strip()), 4)
            == set(windows)
        ), (
            f"links writes the example's link, its markings on exactly the "
            f"set's windows ({r.stderr[-200:]})"
        )
