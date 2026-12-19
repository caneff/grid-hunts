"""Check zero_all.py's found puzzles on a second engine and link them (2026-12-13).

Each found network is checked by `network.why_not_network`, its givens by
counting (they are exactly its zeros), and its uniqueness on PySAT/CaDiCaL
(the parity mirror's `SatMirror` with no mirror): every given count is
assumed 0 and every other piece count at least 1, and the second solve,
with the found network barred, must come back unsatisfiable. Then a Penpa+
link with only the zeros shown and no blank strip, read back.

    uv run verify_links.py OUT.txt runs/8x8-descend.jsonl ... [--title T] [--author A]

The rules' paragraphs get a blank line between them. `--title` and
`--author` set the Penpa+ puzzle's title (default "U-Bahn") and
author (default "ChinStrap"), as for Null-Bahn #0: `--title "Null-Bahn #0"`.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "2026-12-05-ubahn-parity-mirror"))
# isort: split
import hunt  # puts finders/ubahn on the path
import links
import network
import penpa
import sat_model
from sat_check import SatMirror

RULE = "Negative Constraint on 0s: Every 0 is given. Empty clues are never 0."
PIECES = range(4)  # turn, straight, branch, cross
AUTHOR = "ChinStrap"  # Chris's pen name (AGENTS.md § Puzzle author)


def check(n, net, givens):
    sat = SatMirror(hunt.MirrorFinder(n, "diag", "none", False, 60))
    assume = []
    for axis in "rc":
        for i in range(n):
            for k in PIECES:
                ge1 = sat.at[axis, i, k][1]
                assume.append(-ge1 if (axis, i, k) in givens else ge1)
    found = sat._solve(assume, float("inf"))
    assert found, "no network fits the zeros"
    first = sat_model.edges_on(sat.solver, sat.edge)
    assert first == net, "PySAT's first network is not the found one"
    sat.solver.add_clause([-v if e in first else v for e, v in sat.edge.items()])
    return sat._solve(assume, float("inf")) is False


def styled(title, author=AUTHOR):
    """Penpa+'s title and author fields set and a blank line between the
    rules' paragraphs, by wrapping `penpa.payload`."""
    plain = penpa.payload
    newline = penpa._escape("\n")

    def payload(*args, **kwargs):
        text = plain(*args, **kwargs)
        head, rest = text.split("\n", 1)
        fields = head.split(",")
        fields[15] = "Title: " + penpa._escape(title)
        fields[16] = "Author: " + penpa._escape(author)
        fields[18] = fields[18].replace(newline, newline * 2)
        return ",".join(fields) + "\n" + rest

    penpa.payload = payload


def main(argv):
    opts = {}
    for flag in ("--title", "--author"):
        if flag in argv:
            at = argv.index(flag)
            opts[flag] = argv[at + 1]
            del argv[at : at + 2]
    styled(opts.get("--title", penpa.TITLE), opts.get("--author", AUTHOR))
    out, logs = argv[0], argv[1:]
    lines = []
    for log in logs:
        for raw in Path(log).read_text().splitlines():
            rec = json.loads(raw)
            if rec.get("verdict") != "found":
                continue
            n = rec["n"]
            givens = dict(links.parse(g) for g in rec["givens"])
            net = network.from_drawing(rec["drawing"])
            assert not network.why_not_network(net, n, n)
            rows, cols = network.outside_numbers(net, n, n)
            zeros = {
                (x, i, k)
                for x, nums in (("r", rows), ("c", cols))
                for i in range(n)
                for k in PIECES
                if nums[i][k] == 0
            }
            assert zeros == set(givens) and set(givens.values()) == {0}
            assert check(n, net, zeros), "a second network has the same zeros"
            url = links.link(n, net, list(givens), RULE, blank=False)
            links.read_back(url, n, net, givens, RULE, blank=False)
            lines.append(
                f"# {log}: {len(zeros)} zeros: {' '.join(rec['givens'])}\n{url}\n"
            )
            print(log, len(zeros), "ok")
    Path(out).write_text("".join(lines))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
