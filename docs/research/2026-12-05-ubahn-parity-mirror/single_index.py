import random
import sys

sys.path.insert(0, ".")
import hunt  # noqa: F401  (puts finders/ubahn on the path)
import model
import network

n = 6
for k in (network.TURN, network.CROSS):
    for idx in ([0], [2], [0, 1], [0, 1, 2, 3, 4]):
        built = model.build(n, n, "flow")
        for i in idx:
            h = built.m.new_int_var(-n, n, "h")
            built.m.add(
                sum(built.kind[(i, c), k] for c in range(n))
                - sum(built.kind[(r, i), k] for r in range(n))
                == 2 * h + 1
            )
        st, _ = model.sample(built, random.Random(0), time_limit=60)
        print(network.KIND_NAMES[k], idx, st)
