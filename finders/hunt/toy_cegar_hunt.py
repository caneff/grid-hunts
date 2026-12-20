"""A toy hunt on `cegar.py` (#248), the worked example and what its tests start.

A board of `size` holds the numbers 0..size-1, and a number's key is its
remainder mod 5. An answer is a number whose key no other number has. The
master proposes the smallest number left; the checker finds another number
with the same key (the counterexample); the base cut drops the candidate, and
the cut rule `twin` also drops the counterexample, which has the candidate's
key and so is no answer. `--bad` adds `greedy`, an unsound rule that drops
every number above the candidate too.

    uv run finders/hunt/toy_cegar_hunt.py --out DIR [--size 7] --rounds-estimate N [--bad] [--delay S]
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cegar

AUDIT_SIZE = 7
KEYS = 5


def key(number):
    return number % KEYS


class Toy:
    def __init__(self, size, off, bad):
        self.left = list(range(size))
        self.size = size
        self.off = off
        self.bad = bad
        self.delay = 0.0

    def propose(self):
        return self.left[0] if self.left else None

    def counter(self, number):
        time.sleep(self.delay)
        return next(
            (x for x in range(self.size) if x != number and key(x) == key(number)),
            None,
        )

    def cut(self, number, other):
        before = len(self.left)
        self.left.remove(number)
        if other is None:
            return 1
        if "twin" not in self.off and other in self.left:
            self.left.remove(other)
        if self.bad and "greedy" not in self.off:
            self.left = [x for x in self.left if x < number]
        return before - len(self.left)

    def klass(self, number):
        return number


def oracle(size, expired):
    if expired():
        raise cegar.AuditTimeout
    return [x for x in range(size) if sum(key(y) == key(x) for y in range(size)) == 1]


def hunt(bad=False):
    rules = (cegar.CutRule("twin", (Toy.cut,)),)
    if bad:
        rules += (cegar.CutRule("greedy", (Toy.cut,)),)
    return cegar.CutHunt(
        "toy",
        rules,
        lambda size, off: Toy(size, off, bad),
        cegar.Audit(AUDIT_SIZE, oracle, {"keys": KEYS, "bad": bad}),
        shared_code=(Toy, key),
    )


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", type=int, default=AUDIT_SIZE)
    ap.add_argument("--bad", action="store_true")
    ap.add_argument("--delay", type=float, default=0.0)
    cegar.add_audit_args(ap)
    cegar.add_round_args(ap)
    a = ap.parse_args(argv)
    h = hunt(a.bad)

    def search(log, budget):
        engine = h.build(a.size, frozenset())
        engine.delay = a.delay
        status, _ = cegar.drive(
            engine,
            on_found=lambda x: log.append({"verdict": "found", "number": x}),
            budget=budget,
        )
        log.append({"verdict": status})

    config = {"size": a.size, "bad": a.bad}
    return cegar.run(
        h,
        a.out,
        config,
        search,
        rounds_estimate=a.rounds_estimate,
        audit_seconds=a.audit_seconds,
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
