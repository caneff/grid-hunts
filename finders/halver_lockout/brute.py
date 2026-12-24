"""The independent check of a halver + lockout-line board: the C search
(`finders/halver/halver_brute_c.py`, #59) with the lockout line's narrowing
step. It shares no code with the CP-SAT model in `rules.py`, so a modelling
bug in one shows up as a disagreement with the other; `GAP` is defined here
and in `rules.py` for that reason.

`solutions(lines, n, box, limit, deadline, gap, search)` is
`halver_brute.solutions` for lockout lines, each a (diamond a, body cells,
diamond b) triple. The C search reads the clock every 256 nodes, at each end
it probes and before it returns, and raises `OutOfTime`, never a short count.
`gap` is the least difference between the diamonds' values, 4 unless given.
`search` is the C search unless given; `halver_brute.solutions` returns the
same solutions.

A pair of diamond values at least 2 * gap apart (doubled) needs every body
cell a doubled value outside the closed range between the two, and room: for
every house, as many distinct digits outside the range as the body has cells
in that house, at most one of them halved.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "halver"))

# isort: split
import halver_brute_c
from halver_brute import OutOfTime, bits

__all__ = ["OutOfTime", "lockout_narrowing", "solutions"]

GAP = 4


def solutions(
    lines, n, box, limit, deadline=None, gap=GAP, search=halver_brute_c.solutions
):
    """Up to `limit` solutions of the lockout board, each (digits, halver cells), via `search`.

    Raises OutOfTime past `deadline`; `gap` is the least difference between a line's diamonds.
    """

    def narrowing(body, houses, n):
        return lockout_narrowing(body, houses, n, gap)

    return search(narrowing, lines, n, box, limit, deadline, probe_ends=True)


def lockout_narrowing(body, houses, n, gap=GAP):
    crowd = max(sum(1 for p in body if p in house) for house in houses)
    every = (1 << (2 * n + 1)) - 2
    # outside[lo, hi]: the doubled values strictly below lo or above hi, for
    # each pair of diamonds that leaves room: `crowd` distinct digits with a
    # value there, at most one of them halved.
    outside = {}
    for lo in range(1, 2 * n + 1):
        for hi in range(lo + 2 * gap, 2 * n + 1):
            plain = {d for d in range(1, n + 1) if not lo <= 2 * d <= hi}
            halved = {d for d in range(1, n + 1) if not lo <= d <= hi}
            if len(plain) >= crowd or (
                halved and len(plain) >= crowd - 1 and len(plain | halved) >= crowd
            ):
                outside[lo, hi] = every & ~(((1 << (hi + 1)) - 1) & ~((1 << lo) - 1))

    def narrow(end_a, end_b, bodies):
        keep_a = keep_b = kept = 0
        for x in bits(end_a):
            for y in bits(end_b):
                span = outside.get((x, y) if x < y else (y, x))
                if span is not None and all(v & span for v in bodies):
                    keep_a |= 1 << x
                    keep_b |= 1 << y
                    kept |= span
        if not keep_a:
            return None
        return keep_a, keep_b, kept

    return narrow
