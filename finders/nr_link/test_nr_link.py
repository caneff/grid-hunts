"""The Numbered Rooms link reader and `nr_check.py`'s command line on a link.

The round trip builds a link from `board34.json` and checks `nr_check.py` on it
prints the board of the file and answers as the file does.

    uv run pytest finders/nr_link/test_nr_link.py
"""

import importlib.util
import io
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest
from sudoku_kit.link_codec import decode_puzzle, encode_link

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from nr_link import board_from_document, read_board

RESEARCH = (
    HERE.parents[1] / "docs" / "research" / "2026-11-04-numbered-rooms-pro-battenburg"
)
NR_CHECK = RESEARCH / "nr_check.py"
SIDE = 11
MARK = {"type": "text", "text": "▚", "size": 0.5, "angle": 0, "strokeWidth": 0,
        "stroke": "#ffffff", "fill": "#000000"}  # fmt: skip


def cell_index(name):
    return (int(name[1]) * SIDE) + int(name[3])


def ring_index(name):
    side, i = name[0], int(name[1:])
    return {
        "L": i * SIDE,
        "R": i * SIDE + SIDE - 1,
        "T": i,
        "B": (SIDE - 1) * SIDE + i,
    }[side]


def document(board):
    """The SudokuMaker document that draws `board`, on the real link template."""
    doc = json.loads((RESEARCH / "link_template.json").read_text())
    cells = [{} for _ in range(SIDE * SIDE)]
    for name, v in board.get("digits", {}).items():
        cells[cell_index(name)] = {"value": v}
    for name, v in board.get("outside", {}).items():
        cells[ring_index(name)] = {"value": v}
    for name, text in board.get("pencils", {}).items():
        cells[cell_index(name)] = {"candidates": sum(1 << int(d) for d in text)}
    for names, bit in ((board.get("pink", []), 1), (board.get("green", []), 5)):
        for name in names:
            cells[cell_index(name)]["colors"] = 1 << bit
    doc["puzzle"]["cells"] = cells
    marks = board.get("marks", [])
    doc["puzzle"]["constraints"].append(
        {"name": "Battenburg marks", "type": 2002, "params": [MARK],
         "symbols": [[int(m[3]) + 1, int(m[1]) + 1, 0] for m in marks]}
    )  # fmt: skip
    return doc


def run_check(source):
    return subprocess.Popen(
        [sys.executable, str(NR_CHECK), source],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )  # fmt: skip


BOARD34 = json.loads((RESEARCH / "board34.json").read_text())


def test_link_round_trips_board34_and_answers_as_the_file_does():
    link = encode_link(document(BOARD34))
    from_link = run_check(link)
    from_file = run_check(str(RESEARCH / "board34.json"))
    link_out, link_err = from_link.communicate()
    file_out, file_err = from_file.communicate()
    assert from_link.returncode == 0, link_err
    assert from_file.returncode == 0, file_err
    first, rest = link_out.split("\n", 1)
    assert first.startswith("board read from the link: ")
    printed = json.loads(first.removeprefix("board read from the link: "))
    assert printed == BOARD34
    assert rest == file_out


def test_board_reads_from_a_file_holding_a_link(tmp_path):
    path = tmp_path / "link.txt"
    path.write_text(encode_link(document(BOARD34)) + "\n")
    assert read_board(str(path)) == BOARD34


def test_short_link_is_accepted(monkeypatch):
    full = encode_link(document(BOARD34))
    payload = full.split("puzzle=", 1)[1]
    seen = []

    def urlopen(request, timeout):
        seen.append(request.full_url)
        return io.BytesIO(json.dumps({"puzzle": payload}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert read_board("https://sudokumaker.app/p/abc123") == BOARD34
    assert seen == ["https://sudokumaker.app/api/puzzles/abc123"]


def test_pencils_colours_and_digits_are_held():
    board = {
        "marks": ["r2c3"],
        "pink": ["r1c1"],
        "green": ["r9c9"],
        "digits": {"r5c5": 7},
        "pencils": {"r2c1": "2367"},
        "outside": {"T7": 5, "L9": 2},
    }
    assert board_from_document(decode_puzzle(encode_link(document(board)))) == board


def test_a_colour_index_other_than_pink_or_green_is_refused_naming_it():
    doc = document({})
    doc["puzzle"]["cells"][cell_index("r1c1")] = {"colors": 1 << 3}
    with pytest.raises(ValueError, match=r"r1c1.*index 3.*neither pink"):
        board_from_document(doc)
    assert board_from_document(doc, pink=3) == {"pink": ["r1c1"]}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda p: p["constraints"].append({"type": 301, "name": "Cages"}), "type 301.*Cages"),
        (lambda p: p["constraints"].append({"type": 1000, "definition": {"name": "Odd Cells"}}), "Odd Cells"),
        (lambda p: p["constraints"][-1]["params"].append({"type": "circle"}) or p["constraints"][-1]["symbols"].append([3, 3, 1]), "circle"),
        (lambda p: p["cells"].__setitem__(cell_index("r2c2"), {"cornerPencilMarks": 12}), "r2c2.*corner pencil marks"),
        (lambda p: p["cells"].__setitem__(cell_index("r2c2"), {"note": 1}), "note"),
        (lambda p: p["cells"].__setitem__(ring_index("T3"), {"candidates": 4}), "outside cell"),
        (lambda p: p["constraints"][-1]["symbols"].append([12, 3, 0]), "not on a corner"),
        (lambda p: p.__setitem__("width", 9), "9x11"),
    ],
)  # fmt: skip
def test_what_the_reader_cannot_place_is_refused_naming_it(change, message):
    doc = document({"marks": ["r1c1"]})
    change(doc["puzzle"])
    with pytest.raises(ValueError, match=message):
        board_from_document(doc)


def test_a_link_with_no_numbered_rooms_rule_is_refused():
    doc = document({})
    doc["puzzle"]["constraints"] = [{"type": 0}]
    with pytest.raises(ValueError, match="no Numbered Rooms rule"):
        board_from_document(doc)


def test_command_line_refuses_an_unknown_constraint_naming_it():
    doc = document({})
    doc["puzzle"]["constraints"].append({"type": 301, "name": "Cages"})
    done = subprocess.run(
        [sys.executable, str(NR_CHECK), encode_link(doc)],
        capture_output=True, text=True,
    )  # fmt: skip
    assert done.returncode != 0
    assert "type 301" in done.stderr


def _set(index, cell):
    return lambda p: p["cells"].__setitem__(index, cell)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (_set(0, {"value": 1}), "frame corner"),
        (_set(cell_index("r3c3"), {"colors": 0b110}), "more than one colour"),
        (_set(cell_index("r3c3"), {"value": 12}), "not a digit"),
        (_set(ring_index("T3"), {"value": 0}), "not a digit"),
        (_set(cell_index("r3c3"), {"value": 4, "candidates": 0b101000}), "r3c3.*4.*pencil"),
        (_set(cell_index("r3c3"), {"candidates": 1 << 10}), "outside 1-9"),
        (lambda p: p["constraints"][-1]["symbols"].append([10, 3, 0]), "not on a corner"),
        (lambda p: p["constraints"][-1]["symbols"].append([3, 10, 0]), "not on a corner"),
    ],
)  # fmt: skip
def test_more_refusals(change, message):
    doc = document({"marks": ["r1c1"]})
    change(doc["puzzle"])
    with pytest.raises(ValueError, match=message):
        board_from_document(doc)


def test_marks_on_the_last_corner_are_read():
    doc = document({"marks": ["r8c8"]})
    assert board_from_document(doc) == {"marks": ["r8c8"]}


def test_colour_index_zero_is_no_colour_and_pink_may_not_be_green():
    doc = document({})
    doc["puzzle"]["cells"][cell_index("r1c1")] = {"colors": 1}
    assert board_from_document(doc) == {}
    with pytest.raises(ValueError, match="both palette index"):
        board_from_document(doc, pink=2, green=2)


def nr_check_module():
    spec = importlib.util.spec_from_file_location("nr_check_under_test", NR_CHECK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_load_reads_a_file_holding_a_link_and_says_which_colours_it_read(
    tmp_path, capsys
):
    doc = document({"digits": {"r2c2": 5}})
    doc["puzzle"]["cells"][cell_index("r3c3")] = {"colors": 1 << 3}
    path = tmp_path / "link.txt"
    path.write_text(encode_link(doc) + "\n")
    load = nr_check_module().load
    data = load(str(path), ("pink=3", "green=4"))
    assert data == {"pink": ["r3c3"], "digits": {"r2c2": 5}}
    out = capsys.readouterr().out
    assert "board read from the link" in out
    assert "index 3 read as pink, 4 as green" in out
    with pytest.raises(ValueError, match="neither pink"):
        load(str(path), ())
    with pytest.raises(ValueError, match="wants a palette index"):
        load(str(path), ("pink=x",))


def test_load_reads_a_json_file_and_a_long_link_that_is_no_file():
    load = nr_check_module().load
    assert load(str(RESEARCH / "board34.json"), ()) == BOARD34
    long_link = encode_link(document(BOARD34))
    assert len(long_link) > 4096
    assert load(long_link, ()) == BOARD34
