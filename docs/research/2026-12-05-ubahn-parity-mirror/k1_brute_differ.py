"""Cross-check of cegar.py's k=1 "none" on CP-SAT, sharing none of its cut
logic: every single given (60 positions, values 0 to 6) checked by
`minimal.check` for a unique network under the rule. Run from this folder."""

import collections
import sys

sys.path.insert(0, ".")
import cegar
import minimal
import network

cegar.RULE.update(parity="differ", nonzero="either")
f = cegar.finder()
seen = collections.Counter()
for axis in "rc":
    for i in range(6):
        for k in network.KINDS:
            for v in range(7):
                g = (axis, i, k)
                status, _ = minimal.check(f, [g], {g: v}, "flow", 60)
                seen[status] += 1
                if status in ("unique", "timeout"):
                    print(axis, i + 1, network.KIND_NAMES[k], v, status, flush=True)
print(dict(seen))
