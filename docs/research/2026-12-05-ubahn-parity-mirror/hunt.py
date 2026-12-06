"""U-Bahn parity mirror hunt (2026-12-05): valid networks whose outside numbers
pair row i with a column by parity, kind by kind.

A one-off research script on the plain finder's model (`finders/ubahn/model.py`)
and rules (`finders/ubahn/network.py`); nothing imports it. One seed samples
one network, as the plain finder does; uniqueness of the outside numbers is
not asked (Chris, 2026-12-05: valid grids, one per seed).

    --pair diag    row i with column i (the main-diagonal mirror)
    --pair anti    row i with column n+1-i (the anti-diagonal mirror)
    --parity same      paired numbers share a parity
    --parity opposite  paired numbers differ in parity
    --parity differ    paired numbers differ (not a parity rule; with
                       --nonzero either: unless both are 0)
    --with-blank   the blank number joins the four piece numbers
    --nonzero all      every pair is held (the default)
    --nonzero both     a pair is held only when both its numbers are non-zero
    --nonzero either   a pair is held unless both its numbers are zero

    uv run docs/research/2026-12-05-ubahn-parity-mirror/hunt.py \\
        --pair diag --parity same --out DIR --seeds 0:20 --workers 1
    uv run docs/research/2026-12-05-ubahn-parity-mirror/hunt.py verify DIR
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "finders" / "ubahn"))
sys.path.insert(0, str(ROOT / "finders" / "hunt"))
# isort: split
import model
import network
from driver import run
from protocol import Empty, Verdict
from ubahn_finder import Candidate, UbahnFinder

PIECES = (network.TURN, network.STRAIGHT, network.BRANCH, network.CROSS)


def partner(i, n, pair):
    return i if pair == "diag" else n - 1 - i


def reflect(cell, n, pair):
    """The reflection that keeps the pairing's own symmetry: transpose for
    diag, anti-transpose for anti."""
    r, c = cell
    return (c, r) if pair == "diag" else (n - 1 - c, n - 1 - r)


def symmetry_group(n):
    """Identity, half turn, transpose, anti-transpose: the four D4 maps that
    keep both pairings (a flip of the columns alone would pair row i with
    another column), in dedupe.py's source-index form."""
    maps = (
        lambda r, c: (r, c),
        lambda r, c: (n - 1 - r, n - 1 - c),
        lambda r, c: (c, r),
        lambda r, c: (n - 1 - c, n - 1 - r),
    )
    return [
        tuple(f(r, c)[0] * n + f(r, c)[1] for r in range(n) for c in range(n))
        for f in maps
    ]


class MirrorFinder(UbahnFinder):
    def __init__(self, n, pair, parity, with_blank, timeout, nonzero="all"):
        super().__init__(n, n, None, timeout)
        self.n, self.pair, self.parity, self.nonzero = n, pair, parity, nonzero
        self.kinds = PIECES + ((network.BLANK,) if with_blank else ())
        self.symmetry = symmetry_group(n)
        self.config |= {
            "pair": pair,
            "parity": parity,
            "with_blank": with_blank,
            "nonzero": nonzero,
        }

    def why_not_mirror(self, found):
        rows, cols = network.outside_numbers(found, self.n, self.n)
        if self.parity == "none":
            return ""
        want = 0 if self.parity == "same" else 1
        for i in range(self.n):
            j = partner(i, self.n, self.pair)
            for k in self.kinds:
                a, b = rows[i][k], cols[j][k]
                held = {"all": True, "both": a > 0 and b > 0, "either": a + b > 0}
                bad = a == b if self.parity == "differ" else (a - b) % 2 != want
                if held[self.nonzero] and bad:
                    name = network.KIND_NAMES[k]
                    return f"r{i + 1} {name} {rows[i][k]} vs c{j + 1} {cols[j][k]}"
        return ""

    def constrain(self, built):
        """Add the parity mirror to a built model of the board ("none": no
        rule, plain U-Bahn)."""
        if self.parity == "none":
            return
        n = self.n
        want = 0 if self.parity == "same" else 1
        for i in range(n):
            j = partner(i, n, self.pair)
            for k in self.kinds:
                a = sum(built.kind[(i, c), k] for c in range(n))
                b = sum(built.kind[(r, j), k] for r in range(n))
                half = built.m.new_int_var(-n, n, f"half{i}_{k}")
                held = self.held(built.m, a, b, f"{i}_{k}")
                rule = built.m.add(
                    a != b if self.parity == "differ" else a - b == 2 * half + want
                )
                if held is not None:
                    rule.only_enforce_if(held)

    def sample(self, rng):
        built = model.build(self.n, self.n, "flow")
        self.constrain(built)
        status, found = model.sample(built, rng, time_limit=self.timeout)
        if status == "timeout":
            return Empty("timeout sampling a network")
        if status == "infeasible":
            return Empty("infeasible: no network meets the condition")
        return found

    def held(self, m, a, b, name):
        """A literal true when the pair (a, b) is held under `nonzero`, or
        None when every pair is held."""
        if self.nonzero == "all":
            return None
        pa, pb = m.new_bool_var(f"pa{name}"), m.new_bool_var(f"pb{name}")
        for p, x in ((pa, a), (pb, b)):
            m.add(x >= 1).only_enforce_if(p)
            m.add(x == 0).only_enforce_if(p.Not())
        held = m.new_bool_var(f"held{name}")
        if self.nonzero == "both":
            m.add_bool_and([pa, pb]).only_enforce_if(held)
            m.add_bool_or([pa.Not(), pb.Not()]).only_enforce_if(held.Not())
        else:
            m.add_bool_or([pa, pb]).only_enforce_if(held)
            m.add_bool_and([pa.Not(), pb.Not()]).only_enforce_if(held.Not())
        return held

    def propose(self, rng):
        found = self.sample(rng)
        if isinstance(found, Empty):
            return found
        return Candidate(self.n, self.n, found, None)

    def verify(self, candidate):
        why = network.why_not_network(candidate.network, self.n, self.n)
        return (
            Verdict(False, why)
            if why
            else (
                Verdict(False, w)
                if (w := self.why_not_mirror(candidate.network))
                else Verdict(True)
            )
        )

    def record(self, candidate):
        rec = super().record(candidate)
        found = candidate.network
        image = frozenset(
            tuple(
                sorted((reflect(a, self.n, self.pair), reflect(b, self.n, self.pair)))
            )
            for a, b in found
        )
        rec |= {**self.config, "self_mirror": image == found}
        return rec


def main(argv):
    parser = argparse.ArgumentParser(prog="parity_mirror", add_help=False)
    parser.add_argument("--side", type=int, default=6)
    parser.add_argument("--pair", choices=("diag", "anti"), default="diag")
    parser.add_argument(
        "--parity", choices=("same", "opposite", "differ"), default="same"
    )
    parser.add_argument("--with-blank", action="store_true")
    parser.add_argument("--nonzero", choices=("all", "both", "either"), default="all")
    parser.add_argument("--timeout", type=float, default=60.0)
    own, rest = parser.parse_known_args(argv)
    finder = MirrorFinder(
        own.side, own.pair, own.parity, own.with_blank, own.timeout, own.nonzero
    )
    return run(finder, rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
