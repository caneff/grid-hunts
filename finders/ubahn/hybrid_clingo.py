"""The hybrid's rules on clingo, an ASP solver (#220, spec #218): the fourth
engine behind the finder's `--engine` flag.

The rules are `hybrid_clingo.lp`, stated from `hybrid.py`'s reader and the
spec, not carried over from another engine's clauses, on the network core
`network.lp` (#247), loaded ahead of it. Connectivity is native
reachability in that core: every cell with an arm is reached from the first one,
with no cut loop and no propagator. This module gives the board as facts and
reads an answer set's `on/4` atoms back into a network, a frozenset of edges
in the form `network.py` writes them:

- `grid(R,C)`, `cell(R,C)`: each grid cell; each board cell, grid or number.
- `edge(R,C,R2,C2)`: each edge of the board, the earlier cell first.
- `kind_value(K,V)`: what a grid cell of kind K is worth.
- `counts(R,C,K)`, `over(R,C,R2,C2)`: a number cell counts kind K over the
  grid cells of its row or column.
- `circle(R,C)`; `exactly(N,K)` with its `exactly_cell(R,C)`.
- `min_bananas(N)`, `number_circles(N)`: at least N banana regions; at least
  N valid circles on number cells.
- `marked(R,C)`, `battenberg_only`: a Battenberg marking on the window whose
  top-left cell is (R,C); the negative constraint.

It takes circles, `exactly` and `blank_strip` (#220), `min_bananas` and
`number_circles` (#221), and the Battenberg markings and the negative
constraint (#222).
"""

import sys
import time
from pathlib import Path

import clingo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hybrid
import network

PROGRAM = Path(__file__).with_suffix(".lp")
# The network core, loaded ahead of PROGRAM (#247).
NETWORK_PROGRAM = PROGRAM.with_name("network.lp")
TAKES = frozenset(
    {
        "circles",
        "exactly",
        "blank_strip",
        "min_bananas",
        "number_circles",
        "battenberg",
        "battenberg_only",
    }
)
# How often clingo picks a variable at random, out of 1, besides its random
# sign: enough that two seeds give two grids of a small board.
RAND_FREQ = 0.05


def facts(conditions):
    """The board and the conditions as ASP facts. Raises ValueError on a
    field this engine does not take (`TAKES`), on a circle that is off the
    board, and on a Battenberg marking whose window is not wholly on it."""
    missing = conditions.not_taken(TAKES)
    if missing:
        raise ValueError(
            f"the clingo engine does not take {', '.join(missing)}: "
            "its program has no rule of it yet"
        )
    rows, cols, strip = conditions.rows, conditions.cols, conditions.blank_strip
    hybrid.check_circles(conditions.circles, rows, cols, strip)
    board = hybrid.board_cells(rows, cols, strip)
    for window in sorted(conditions.battenberg):
        off = hybrid.marking_off_board(window, board)
        if off is not None:
            raise ValueError(off)
    lines = [f"grid({r},{c}). cell({r},{c})." for r in range(rows) for c in range(cols)]
    lines += [
        f"edge({r},{c},{r2},{c2})."
        for (r, c), (r2, c2) in network.all_edges(rows, cols)
    ]
    lines += [f"kind_value({k},{v})." for k, v in hybrid.KIND_VALUE.items()]
    for (r, c), (k, over) in hybrid.number_cells(rows, cols, strip).items():
        lines.append(f"cell({r},{c}). counts({r},{c},{k}).")
        lines += [f"over({r},{c},{r2},{c2})." for r2, c2 in over]
    lines += [f"circle({r},{c})." for r, c in sorted(conditions.circles)]
    exactly = conditions.exactly
    if exactly is not None:
        lines.append(f"exactly({exactly.count},{exactly.kind}).")
        lines += [f"exactly_cell({r},{c})." for r, c in exactly.cells(rows, cols)]
    if conditions.min_bananas:
        lines.append(f"min_bananas({conditions.min_bananas}).")
    if conditions.number_circles:
        lines.append(f"number_circles({conditions.number_circles}).")
    lines += [f"marked({r},{c})." for r, c in sorted(conditions.battenberg)]
    if conditions.battenberg_only:
        lines.append("battenberg_only.")
    return "\n".join(lines)


def _network(model):
    return frozenset(
        ((a.number, b.number), (c.number, d.number))
        for a, b, c, d in (atom.arguments for atom in model.symbols(shown=True))
    )


def solve(conditions, arguments, cap, time_limit):
    """Up to `cap` networks that meet the conditions, and whether the search
    ended short of an answer: the time limit reached, or clingo stopping with
    fewer than `cap` models and the search not exhausted. The deadline starts
    before grounding, which clingo cannot interrupt, so a ground that runs
    past it is reported as the limit reached once it ends; the solve is
    cancelled at the deadline."""
    deadline = time.monotonic() + time_limit
    control = clingo.Control([*arguments, f"--models={cap}"], logger=lambda *_: None)
    control.load(str(NETWORK_PROGRAM))
    control.load(str(PROGRAM))
    control.add("base", [], facts(conditions))
    control.ground([("base", [])])
    found = []
    left = deadline - time.monotonic()
    if left <= 0:
        return found, True
    with control.solve(
        on_model=lambda model: found.append(_network(model)), async_=True
    ) as handle:
        if not handle.wait(left):
            handle.cancel()
            return found, True
        result = handle.get()
    return found, len(found) < cap and not result.exhausted


def grid(conditions, rng, *, time_limit):
    """One grid that meets the conditions, as a `hybrid.Sampled`, steered by
    `rng`: one thread, a seed from `rng` and a random sign heuristic, so a
    seed gives the same grid on every run."""
    seed = rng.randrange(2**31)
    arguments = [f"--seed={seed}", "--sign-def=rnd", f"--rand-freq={RAND_FREQ}"]
    found, timed_out = solve(conditions, arguments, 1, time_limit)
    if found:
        return hybrid.Sampled("found", found[0])
    return hybrid.Sampled("timeout" if timed_out else "infeasible", None)


def classify(conditions, *, time_limit, workers):
    """Whether the conditions have no grid, exactly one, or more than one, as
    a `hybrid.Classified`. A time limit reached before the answer is
    "timeout", never one of the other three, and one limit covers the whole
    call. `workers` is clingo's thread count."""
    found, timed_out = solve(conditions, [f"--parallel-mode={workers}"], 2, time_limit)
    if len(found) < 2 and timed_out:
        return hybrid.Classified("timeout", None)
    status = ("infeasible", "unique", "not_unique")[len(found)]
    return hybrid.Classified(status, next(iter(found), None))


class Engine:
    """The clingo engine as `hybrid_engines.ENGINES` holds it: an object and
    not this module, since `hybrid_searches.fewest_markings` sends its engine
    to a worker process by pickle, and a module does not pickle."""

    TAKES = TAKES
    grid = staticmethod(grid)
    classify = staticmethod(classify)
