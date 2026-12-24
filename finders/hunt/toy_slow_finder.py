"""Slow toy finder for the hunt resume (#487) and preflight (#224) tests.

toy_finder.py's rule; `propose` sleeps per seed so a test's SIGKILL lands
mid-hunt.

    uv run finders/hunt/toy_slow_finder.py --out DIR --seeds START:END
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from driver import run
from toy_finder import ToyFinder

SLEEP_SECONDS = 0.01


class SlowToyFinder(ToyFinder):
    def propose(self, rng):
        time.sleep(SLEEP_SECONDS)
        return super().propose(rng)


if __name__ == "__main__":
    sys.exit(run(SlowToyFinder(), sys.argv[1:]))
