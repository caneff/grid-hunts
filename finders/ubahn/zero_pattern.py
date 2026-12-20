"""The zero-given U-Bahn's pattern and symmetry helpers, with no solver.

A network's pattern is the set of (axis, line, kind) whose outside number is
not 0; its zeros are the rest. A puzzle is a network no other network shares
a pattern with, listed once per class of the board's 8 symmetries. `brute.py`'s
oracle and `zero_all.py`'s loop both read these.
"""

import network


def cell_maps(n):
    """The 8 symmetries of the square board."""
    m = n - 1
    return [
        lambda r, c: (r, c),
        lambda r, c: (c, m - r),
        lambda r, c: (m - r, m - c),
        lambda r, c: (m - c, r),
        lambda r, c: (r, m - c),
        lambda r, c: (m - r, c),
        lambda r, c: (c, r),
        lambda r, c: (m - c, m - r),
    ]


def map_line(f, x, i):
    """The image of row or column i under the cell map f."""
    r, c = (i, 0) if x == "r" else (0, i)
    r2, c2 = f(r, c)
    r3, _ = f(*((i, 1) if x == "r" else (1, i)))
    return ("r", r2) if r2 == r3 else ("c", c2)


def pattern_images(pattern, n):
    return {
        frozenset((*map_line(f, x, i), k) for x, i, k in pattern) for f in cell_maps(n)
    }


def map_net(f, net):
    return frozenset(tuple(sorted((f(*a), f(*b)))) for a, b in net)


def canon(net, n):
    """The class of `net` under the 8 symmetries, as a sorted edge tuple."""
    return min(tuple(sorted(map_net(f, net))) for f in cell_maps(n))


def nonzero(net, n):
    """N's pattern: the (axis, line, kind) whose number is not 0."""
    rows, cols = network.outside_numbers(net, n, n)
    return frozenset(
        (x, i, k)
        for x, nums in (("r", rows), ("c", cols))
        for i in range(n)
        for k in range(4)
        if nums[i][k]
    )


def zeros_of(net, n):
    """N's zero set: the (axis, line, kind) whose number is 0."""
    every = {(x, i, k) for x in "rc" for i in range(n) for k in range(4)}
    return every - nonzero(net, n)


def shape_symmetric(net, n):
    """N moved to the top-left corner equals one of its 7 other images moved
    there too."""

    def corner(edges):
        r0 = min(r for e in edges for r, _ in e)
        c0 = min(c for e in edges for _, c in e)
        return frozenset(tuple(sorted((r - r0, c - c0) for r, c in e)) for e in edges)

    images = [map_net(f, net) for f in cell_maps(n)]
    base = corner(images[0])
    return any(corner(image) == base for image in images[1:])


class Conditions:
    """The answer conditions the zero-given hunt takes, as plain tests on a
    network: the oracle applies them in Python, the loop's master as ASP
    facts (`zero_all.py`)."""

    def __init__(
        self, all_kinds=False, asymmetric=False, no_lame=False, max_zeros=None
    ):
        self.all_kinds = all_kinds
        self.asymmetric = asymmetric
        self.no_lame = no_lame
        self.max_zeros = max_zeros

    def as_json(self):
        return dict(vars(self))

    def holds(self, net, n):
        """The conditions the pattern decides, plus `asymmetric`."""
        pat = nonzero(net, n)
        if self.all_kinds and not {0, 1, 2, 3} <= set(network.kind_grid(net, n, n)):
            return False
        if self.no_lame and any((x, i, 0) not in pat for x in "rc" for i in (0, n - 1)):
            return False
        if self.max_zeros is not None and any(
            sum((x, i, k) not in pat for k in range(4)) > self.max_zeros
            for x in "rc"
            for i in range(n)
        ):
            return False
        return not (self.asymmetric and shape_symmetric(net, n))
