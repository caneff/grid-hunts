"""Toy finder with its own --parity config, for test_finder_config.py (#491).

uv run finders/hunt/toy_config_finder.py --out DIR --seeds START:END --parity odd
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from driver import run
from protocol import Empty, Verdict
from toy_finder import ToyFinder


class ToyConfigFinder(ToyFinder):
    def __init__(self, parity):
        self.parity = parity
        self.config = {"parity": parity}

    def propose(self, rng):
        if rng.random() < 0.3:
            return Empty("toy: nothing this seed")
        return super().propose(rng)

    def verify(self, candidate):
        ok = sum(candidate) % 2 == (self.parity == "odd")
        return Verdict(ok=ok, reason="" if ok else f"not {self.parity}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--parity", choices=("even", "odd"), default="even")
    own, rest = parser.parse_known_args(sys.argv[1:])
    sys.exit(run(ToyConfigFinder(own.parity), rest))
