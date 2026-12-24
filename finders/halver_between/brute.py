"""The independent check of a halver + between-line board:
`finders/halver/halver_brute.py` with the between line's narrowing step. It
shares no code with the CP-SAT model in `rules.py`, so a modelling bug in one
shows up as a disagreement with the other.

`solutions(lines, n, box, limit, deadline)` is `halver_brute.solutions` for
between lines, each a (circle a, body cells, circle b) triple.

A pair of circle values needs every body cell a doubled value strictly
between the two, and room: for every house, as many distinct digits in the
open interval as the body has cells in that house, at most one of them halved.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "halver"))

# isort: split
import halver_brute
from halver_brute import OutOfTime, bits

__all__ = ["OutOfTime", "between_narrowing", "solutions"]


def solutions(lines, n, box, limit, deadline=None):
    return halver_brute.solutions(between_narrowing, lines, n, box, limit, deadline)


def between_narrowing(body, houses, n):
    crowd = max(sum(1 for p in body if p in house) for house in houses)
    room = [[False] * (2 * n + 2) for _ in range(2 * n + 2)]
    for lo in range(1, 2 * n + 1):
        for hi in range(lo + 1, 2 * n + 1):
            plain = {d for d in range(1, n + 1) if lo < 2 * d < hi}
            halved = {d for d in range(1, n + 1) if lo < d < hi}
            room[lo][hi] = len(plain) >= crowd or (
                halved and len(plain) >= crowd - 1 and len(plain | halved) >= crowd
            )
    spans = {
        (lo, hi): ((1 << hi) - 1) & ~((1 << (lo + 1)) - 1)
        for lo in range(1, 2 * n + 1)
        for hi in range(lo + 1, 2 * n + 1)
    }

    def narrow(end_a, end_b, bodies):
        keep_a = keep_b = between = 0
        for x in bits(end_a):
            for y in bits(end_b):
                if x == y:
                    continue
                lo, hi = (x, y) if x < y else (y, x)
                span = spans[lo, hi]
                if room[lo][hi] and all(v & span for v in bodies):
                    keep_a |= 1 << x
                    keep_b |= 1 << y
                    between |= span
        if not keep_a:
            return None
        return keep_a, keep_b, between

    return narrow
