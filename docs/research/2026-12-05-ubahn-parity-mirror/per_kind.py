import itertools
import random
import sys

sys.path.insert(0, ".")
import hunt
import network

names = network.KIND_NAMES
for n in (4, 5, 6):
    for size in (1, 2):
        for ks in itertools.combinations(hunt.PIECES, size):
            f = hunt.MirrorFinder(n, "diag", "opposite", False, 60)
            f.kinds = ks
            r = f.sample(random.Random(0))
            print(
                n,
                "+".join(names[k] for k in ks),
                "infeasible" if isinstance(r, hunt.Empty) else "found",
            )
