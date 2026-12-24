"""The second proof of `isofill_finder.py verify` (#315): an isofill board
with greatest lines proved unique by clingo, one thread, on the program
`second_proof.lp`. It shares no code with `sat_model.py` (which runs on
CaDiCaL) and takes no domain map. Timings on the 10x10 benchmark boards:
`docs/research/2026-12-23-isofill-greatest-second-proof-timing.md`.
"""

import sys
import time
from pathlib import Path

import clingo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
from model import RuleCheck  # isort: skip

PROGRAM = HERE / "second_proof.lp"


def facts(n, lines):
    """The board as clingo facts: its size, its cells and their neighbours
    (`I = R*n + C`), and each line's cells."""
    out = [f"n({n}).", "#defined line/1.", "#defined on/2."]
    for r in range(n):
        for c in range(n):
            i = r * n + c
            out.append(f"cell({i},{r},{c}).")
            if c + 1 < n:
                out.append(f"adj({i},{i + 1}). adj({i + 1},{i}).")
            if r + 1 < n:
                out.append(f"adj({i},{i + n}). adj({i + n},{i}).")
    for k, line in enumerate(lines):
        out.append(f"line({k}).")
        out += [f"on({k},{r * n + c})." for r, c in line]
    return "\n".join(out)


def grids(n, lines, most, time_limit):
    """Up to `most` grids (0: all) of the n x n board with greatest `lines`,
    as tuples of row tuples, and whether the search finished before
    `time_limit` seconds, grounding included."""
    start = time.monotonic()
    ctl = clingo.Control(
        ["--parallel-mode=1", f"--models={most}"], logger=lambda *_: None
    )
    ctl.load(str(PROGRAM))
    ctl.add("base", [], facts(n, lines))
    ctl.ground([("base", [])])
    found = []

    def on_model(model):
        grid = [[0] * n for _ in range(n)]
        for atom in model.symbols(shown=True):
            i, d = (a.number for a in atom.arguments)
            grid[i // n][i % n] = d
        found.append(tuple(map(tuple, grid)))

    with ctl.solve(on_model=on_model, async_=True) as handle:
        done = handle.wait(max(0.0, time_limit - (time.monotonic() - start)))
        if done:
            # `get` re-raises an error `on_model` hit; `wait` alone does not.
            done = not handle.get().interrupted
        else:
            handle.cancel()
            handle.wait()
    return found, done


def check(n, lines, time_limit):
    """The uniqueness of an n x n board with greatest `lines`, as the
    `RuleCheck` of `model.py`: `infeasible`, `unique` (its grid as `first`),
    `not_unique` (two grids) or `timeout`. A run the limit cut off is
    `timeout`, except one already holding two grids, which is `not_unique`."""
    found, done = grids(n, lines, 2, time_limit)
    if not done and len(found) < 2:
        return RuleCheck("timeout")
    status = ("infeasible", "unique", "not_unique")[len(found)]
    return RuleCheck(status, *found)
