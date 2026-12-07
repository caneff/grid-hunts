"""Check and link zero_cegar.py's found puzzles (2026-12-07).

Each found line is re-checked on CP-SAT (`minimal.check`, flow and tree: unique,
same network), its network by `network.why_not_network`, and its givens by
counting; then a Penpa+ link with only the givens shown, no blank strip, read
back with `links.read_back`.

    uv run zero_links.py OUT.txt zero-k.jsonl ... [--with-blank]

`--with-blank` draws the blank strip (puzzles from `zero_cegar.py --with-blank`).
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cegar
import hunt
import links
import minimal
import network

RULE = "Only some numbers are given."


def main(argv):
    blank = "--with-blank" in argv
    argv = [x for x in argv if x != "--with-blank"]
    out, logs = argv[0], argv[1:]
    cegar.RULE.update(parity="none", nonzero="either", with_blank=blank)
    lines = []
    for log in logs:
        for raw in Path(log).read_text().splitlines():
            rec = json.loads(raw)
            if rec.get("verdict") != "found":
                continue
            n = rec.get("n", 6)  # zero_cegar.py logs are 6x6 and carry no n
            finder = hunt.MirrorFinder(n, "diag", "none", blank, 60, "either")
            givens = dict(links.parse(g) for g in rec["givens"])
            net = network.from_drawing(rec["drawing"])
            assert not network.why_not_network(net, n, n)
            rows, cols = network.outside_numbers(net, n, n)
            for (x, i, k), v in givens.items():
                assert (rows if x == "r" else cols)[i][k] == v == 0
            for conn in ("flow", "tree"):
                status, found = minimal.check(finder, list(givens), givens, conn, 60)
                assert status == "unique" and found == net, (log, conn, status)
            url = links.link(n, net, list(givens), RULE, blank=blank)
            links.read_back(url, n, net, givens, RULE, blank=blank)
            lines.append(f"# {log}: {' '.join(rec['givens'])}\n{url}\n")
            print(log, "ok")
    Path(out).write_text("".join(lines))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
