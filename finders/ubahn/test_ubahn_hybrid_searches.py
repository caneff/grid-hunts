"""The hybrid finder's two searches (`climb`, `fewest_markings`) called with a
fake engine (spec #117, #133), and the split of `hybrid_finder.py` into
engines, searches and a command line that nothing else imports.

The fake engine answers from one grid held in hand, so no solver runs behind
a search under test: `grid` hands it back while it meets the asked number of
circles, `classify` calls a set of markings unique when it is exactly the
grid's checkerboard windows.

    uv run pytest finders/ubahn/test_ubahn_hybrid_searches.py
"""

import contextlib
import functools
import io
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import hybrid
import hybrid_engines
import hybrid_searches
import network
import pytest

ROWS, COLS = 3, 4  # not square, so no mirror pair is solved once for two


# Seed 1 of the real engine: a 3x4 grid with 2 valid circles on number cells
# and 2 checkerboard windows.
@functools.cache
def held():
    """The grid the fake engine holds, its count of valid circles on number
    cells and its checkerboard windows. Solved on first use, not at
    collection."""
    _, grid = hybrid_engines.ENGINES["pysat-lazy"].grid(
        hybrid.Conditions(ROWS, COLS), random.Random(1), time_limit=30
    )
    board = hybrid.values(grid, ROWS, COLS, False)
    return (
        grid,
        len(hybrid.number_cell_circles(board)),
        frozenset(hybrid.checkerboard_windows(board)),
    )


class Fake:
    """An engine with one grid in hand, as `hybrid_engines.ENGINES` holds one."""

    def __init__(self):
        self.asked = []

    def grid(self, conditions, rng, *, time_limit):
        self.asked.append(conditions)
        if conditions.number_circles > held()[1]:
            return hybrid.Sampled("infeasible", None)
        return hybrid.Sampled("found", held()[0])

    def classify(self, conditions, *, time_limit, workers):
        # A worker process, so a refusal here is the worker dying.
        if not conditions.battenberg_only:
            raise AssertionError("fewest_markings left the negative constraint off")
        if conditions.battenberg == held()[2]:
            return hybrid.Classified("unique", held()[0])
        return hybrid.Classified("not_unique", held()[0])


def said(call, *args, **kwargs):
    """What `call` printed."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        call(*args, **kwargs)
    return out.getvalue()


@pytest.fixture(autouse=True)
def idle_load(monkeypatch):
    """The searches start real hunts, which the driver refuses on a busy box."""
    monkeypatch.setenv("HUNT_FAKE_LOAD1", "0")


def test_climb_finds_and_proves_the_maximum():
    fake = Fake()
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "climb"
        text = said(
            hybrid_searches.climb,
            hybrid.Conditions(ROWS, COLS),
            "fake",
            5,
            out,
            engines={"fake": fake},
        )
        assert f"maximum {held()[1]}: proven on fake" in text, (
            f"climb: the maximum is the fake's {held()[1]}, proven on 'fake'"
        )
        assert [c.number_circles for c in fake.asked] == [0, held()[1] + 1], (
            "climb: it asked for no circles, then for one more than the grid holds"
        )
        steps = [
            json.loads(line)
            for line in (out / "climb.jsonl").read_text().split("\n")
            if line
        ][1:]  # the run log's heading is the first line
        assert [s["status"] for s in steps] == ["found", "infeasible"], (
            "climb: the log holds the found step, then the infeasible one"
        )


@pytest.mark.parametrize(
    "search, rest",
    [(hybrid_searches.climb, ()), (hybrid_searches.fewest_markings, (1, 1))],
)
def test_a_stopped_search_is_refused_for_its_directory_s_preflight(search, rest):
    # A search that was stopped marks its own directory, not a step's (#224):
    # the rerun is refused, before any solve, until the preflight is there.
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "stopped"
        out.mkdir()
        (out / "preflight.needed").touch()
        fake = Fake()
        try:
            search(
                hybrid.Conditions(ROWS, COLS), "fake", 5, out, *rest,
                engines={"fake": fake},
            )  # fmt: skip
            message = ""
        except ValueError as e:
            message = str(e)
        assert str(out.resolve() / "preflight.md") in message and not fake.asked, (
            f"{search.__name__}: refused for its directory's preflight ({message!r})"
        )


def test_a_search_s_preflight_covers_every_step():
    # Its steps share that preflight: one written in the search's directory
    # covers a step whose own directory is marked.
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "climb"
        (out / "at-least-0").mkdir(parents=True)
        (out / "at-least-0" / "preflight.needed").touch()
        (out / "preflight.md").write_text("answered\n")
        text = said(
            hybrid_searches.climb,
            hybrid.Conditions(ROWS, COLS), "fake", 5, out, engines={"fake": Fake()},
        )  # fmt: skip
        assert "maximum" in text, "climb: its preflight covers every step"


def test_a_log_from_before_the_run_log_is_refused():
    # A climb log from before the run log (#134) has no heading: its first
    # line is a step. A rerun refuses it for that cause and leaves it as it is.
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "old"
        out.mkdir()
        old_log = json.dumps(
            {"at_least": 0, "status": "found", "count": 1, "seconds": 0.1,
             "dir": "at-least-0", "config": {"rows": ROWS}}
        ) + "\n"  # fmt: skip
        (out / "climb.jsonl").write_text(old_log)
        try:
            hybrid_searches.climb(
                hybrid.Conditions(ROWS, COLS), "fake", 5, out, engines={"fake": Fake()}
            )
            message = None
        except ValueError as e:
            message = str(e)
        assert (
            message is not None
            and "predates the run log" in message
            and "new --out" in message
            and (out / "climb.jsonl").read_text() == old_log
        ), (
            f"climb: a log from before the run log is refused, naming the cause "
            f"({message!r})"
        )


def test_fewest_markings_finds_and_proves_the_minimum():
    fake = Fake()
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "fewest"
        size = len(held()[2])
        text = said(
            hybrid_searches.fewest_markings,
            hybrid.Conditions(ROWS, COLS),
            "fake",
            5,
            out,
            size,
            2,
            engines={"fake": fake},
        )
        assert (
            f"minimum {size}: proven on fake, 1 unique set of {size} markings" in text
        ), f"fewest_markings: the minimum is the grid's {size} windows, proven"
        assert any(
            (p / "examples.jsonl").is_file() for p in out.iterdir() if p.is_dir()
        ), "fewest_markings: the unique set's example directory was written"


def test_conditions_asking_changes_only_the_fields_named():
    base = hybrid.Conditions(ROWS, COLS, circles=frozenset({(0, 0)}))
    assert (
        base.asking(number_circles=3) == base._replace(number_circles=3)
        and base.asking(battenberg=[(0, 1)]).battenberg == frozenset({(0, 1)})
        and base.asking(battenberg_only=True).circles == base.circles
    ), "Conditions.asking changes only the fields named"


def test_nothing_imports_hybrid_finder_the_command_line():
    imports_cli = [
        p.name
        for p in sorted(HERE.glob("*.py"))
        if p.name != "hybrid_finder.py"
        and any(
            line.split()[:2] in (["import", "hybrid_finder"], ["from", "hybrid_finder"])
            for line in p.read_text().splitlines()
        )
    ]
    assert not imports_cli, (
        f"nothing imports hybrid_finder, the command line ({imports_cli})"
    )


def test_mirror_line_copies_a_solved_line_to_its_mirror():
    """`_mirror_line` copies a solved set's line to its mirror's: the same
    answer, the windows swapped, and a unique set's grid reflected with it."""
    asked = hybrid.Conditions(4, 4)
    grid = network.from_drawing(["┌┐┌┐", "└┼┤│", "┌┼┤│", "└┘└┘"])
    # Not a diagonal pair of windows: (0, 1) and its image (1, 0) are two sets.
    windows, image = [(0, 1)], [(1, 0)]
    solved_conditions = asked.asking(battenberg=map(tuple, windows))
    finder = hybrid_engines.HybridFinder(solved_conditions)
    solved = {
        "size": 1,
        "windows": [hybrid.cell_name(w) for w in windows],
        "status": "unique",
        "how": "solved",
        "mirror": [hybrid.cell_name(w) for w in image],
        "seconds": 1.5,
        "record": finder.record(hybrid_engines.Candidate(solved_conditions, grid)),
    }
    line = hybrid_searches._mirror_line(asked, "pysat-lazy", 10.0, solved, {})
    reflected = frozenset(hybrid_engines.mirror(edge) for edge in grid)
    assert (
        (line["windows"], line["how"], line["mirror"], line["seconds"])
        == (solved["mirror"], "mirror", solved["windows"], None)
        and line["status"] == "unique"
        and line["size"] == 1
    ), (
        "_mirror_line: the mirror's line names the image's windows, says it was "
        "copied, and points back at the solved set"
    )
    mirrored = finder.candidate_from_record(line["record"])
    assert (
        mirrored.network == reflected
        and mirrored.network != grid
        and line["record"]["battenberg"] == solved["mirror"]
    ), (
        "_mirror_line: a unique set's record holds the grid reflected, asked "
        "under the image's windows"
    )
    assert solved["how"] == "solved" and solved["seconds"] == 1.5, (
        "_mirror_line: the solved line is left as it was"
    )
    other = {**solved, "status": "not_unique"}
    del other["record"]
    line = hybrid_searches._mirror_line(asked, "pysat-lazy", 10.0, other, {})
    assert (
        line["status"] == "not_unique"
        and "record" not in line
        and line["windows"] == solved["mirror"]
    ), "_mirror_line: a set with no unique grid copies its answer and no record"


def test_the_searches_pass_on_a_busy_box():
    r = subprocess.run(
        [sys.executable, "-m", "pytest", __file__, "-q", "-k", "climb or fewest"],
        capture_output=True,
        text=True,
        env={**os.environ, "HUNT_FAKE_LOAD1": "30"},
    )
    assert r.returncode == 0, r.stdout
