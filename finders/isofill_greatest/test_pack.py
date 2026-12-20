"""Stage 2 of the two-stage hunt (`pack.py`) on fixed 5x5 targets: the
saturation check, and the legal line set that makes a target unique. Each hit
is proved again on CP-SAT (`model.py`), which shares no code with the SAT
engine the cut loop runs on."""

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from board import ends
from joint import Joint, build_pool
from line_pool import crossed_twice
from model import IsofillModel
from pack import pack, read_target, saturation
from rules import violations

N = 5


def grid(*rows):
    return tuple(tuple(map(int, row)) for row in rows)


# Unique under every line of the pool that holds on it.
UNIQUE = grid("44442", "14222", "11233", "10003", "10033")
# Not unique even under every line that holds on it.
SEVERAL = grid("23311", "23311", "22310", "24000", "44440")
POOL, DIAG = build_pool(N, [], {3}, {3}, ())


def check_saturation():
    assert saturation(N, [], POOL, UNIQUE, cap=3, time_limit=60) == ("unique", 1)
    assert saturation(N, [], POOL, SEVERAL, cap=3, time_limit=60) == ("several", 3)
    status, _ = saturation(N, [], POOL, UNIQUE, cap=3, time_limit=0)
    assert status == "timeout", status
    # A domain map that rules the target out leaves no grid at all.
    shut = {(0, 0): set()}
    assert saturation(N, [], POOL, UNIQUE, cap=3, time_limit=60, domains=shut) == (
        "infeasible",
        0,
    )
    # One grid counted cannot tell unique from several.
    for cap in (0, 1):
        try:
            saturation(N, [], POOL, SEVERAL, cap=cap, time_limit=60)
        except ValueError as error:
            assert "takes 2 grids" in str(error), error
        else:
            raise AssertionError(f"cap {cap} was accepted")


def check_legal_sharing(lines):
    """Overlap `ends`: a shared cell is an end of both lines. Diagonal lines
    end at their path's two ends."""
    seen = {}
    for line in lines:
        line_ends = {line[0], line[-1]} if line in DIAG else ends(line)
        for cell in line:
            if cell in seen:
                assert cell in line_ends and cell in seen[cell], (cell, lines)
            seen[cell] = line_ends


def check_hit(overlap):
    """Under `any` the draw takes many more lines than the target needs, so
    the minimality check below has lines to find dropped."""
    out = pack(N, [], POOL, DIAG, UNIQUE, overlap=overlap, time_limit=60)
    assert out.status == "hit", out
    assert out.grid == UNIQUE
    assert not violations([list(r) for r in UNIQUE], out.lines)
    if overlap == "ends":
        check_legal_sharing(out.lines)
    proof = IsofillModel(N, out.lines).check(60)
    assert (proof.status, proof.first) == ("unique", UNIQUE), proof
    for k in range(len(out.lines)):
        fewer = out.lines[:k] + out.lines[k + 1 :]
        status = IsofillModel(N, fewer).check(60).status
        assert status == "not_unique", (out.lines[k], status)


def check_fixed_target():
    """`Joint.fix` holds the draw at the target against phases that prefer
    another grid."""
    joint = Joint(N, [], [], {})
    joint.fix(UNIQUE)
    joint.draw.solver.set_phases(
        [
            joint.draw.x[(r, c), v]
            for r, row in enumerate(SEVERAL)
            for c, v in enumerate(row)
        ]
    )
    drawn_grid, _ = joint.draw_pair(time.monotonic() + 60)
    assert drawn_grid == UNIQUE, drawn_grid


def check_no_legal_set():
    out = pack(N, [], POOL, DIAG, SEVERAL, overlap="any", time_limit=60)
    assert out.status == "none", out
    # The target passes the saturation check (above): here the drawing rules
    # alone block every set, shared cells under `none` and the three-cell cap.
    out = pack(N, [], POOL, DIAG, UNIQUE, overlap="none", time_limit=60)
    assert out.status == "none", out
    out = pack(N, [], POOL, DIAG, UNIQUE, max_short=0, time_limit=60)
    assert out.status == "none", out


def check_target_is_the_last_grid():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.jsonl"
        records = [{"grid": ["01", "01"]}, {"grid": ["10", "10"]}, {"round": 3}]
        path.write_text("".join(json.dumps(r) + "\n" for r in records))
        assert read_target(path) == ((1, 0), (1, 0))


def check_crossed_twice():
    long = ((0, 0), (1, 1), (2, 2))
    first, second = ((0, 1), (1, 0), (2, 0)), ((1, 2), (2, 1), (3, 1))
    assert crossed_twice([long, first]) is None
    assert crossed_twice([long, first, second]) == long


def check_refuses_a_bad_target():
    broken = grid("44442", "14222", "11233", "10003", "10034")
    for call in (
        lambda: saturation(N, [], POOL, broken, cap=3, time_limit=60),
        lambda: pack(N, [], POOL, DIAG, broken, time_limit=60),
    ):
        try:
            call()
        except ValueError as error:
            assert "not a grid of the board" in str(error), error
        else:
            raise AssertionError("a broken target was accepted")


def check_two_stages():
    """Stage 1 (`joint.py --overlap any`) writes the target stage 2 reads."""
    with tempfile.TemporaryDirectory() as tmp:
        board, first, second = (Path(tmp) / n for n in ("b.json", "1.jsonl", "2.jsonl"))
        board.write_text(json.dumps({"size": N, "lines": []}))
        for command in (
            ["joint.py", board, first, "--overlap", "any"],
            ["pack.py", board, first, second, "--overlap", "any"],
        ):
            run = subprocess.run(
                [sys.executable, str(HERE / command[0]), *map(str, command[1:])],
                capture_output=True,
                text=True,
                timeout=600,
            )
            assert run.returncode == 0, run.stderr
            # Each stage starts with the board's domain map.
            assert "domains: ruled out " in run.stderr, (command[0], run.stderr)
            # and says how far it is while the map runs.
            assert "domains: 1/125 " in run.stderr, (
                command[0],
                run.stderr,
            )
        target = json.loads(first.read_text().splitlines()[-1])
        assert target["hit"], target
        assert (target["size"], target["opener"]) == (N, []), target
        records = [json.loads(s) for s in second.read_text().splitlines()]
        assert records[0]["saturation"] == "unique", records[0]
        end = records[-1]
        assert (end["size"], end["opener"]) == (N, []), end
        # Stage 1's own lines are a legal set under `any`, so stage 2 finds one.
        assert (end["status"], end["grid"]) == ("hit", target["grid"]), end


def main():
    check_two_stages()
    check_saturation()
    check_hit("ends")
    check_hit("any")
    check_fixed_target()
    check_no_legal_set()
    check_refuses_a_bad_target()
    check_target_is_the_last_grid()
    check_crossed_twice()
    print("ok: two stages, saturation, a minimal legal set or none, bad target refused")


if __name__ == "__main__":
    main()
