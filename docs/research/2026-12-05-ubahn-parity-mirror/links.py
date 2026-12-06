"""Penpa+ links of the drop-one puzzles (2026-12-05): only the given numbers,
the blank strip drawn, the parity mirror added to the rules text.

`penpa.payload` draws every number; this wraps its one `_layer` call that
carries numbers so only the givens (and the icons) stay, and appends the rule
to its rules text. The answer check is the plain link's. Each link is read
back with `penpa_decode.py` (no code shared with `penpa.py`): the numbers
shown must be the givens with their values, and the answer the grid.

    uv run links.py HUNT_DIR MINIMAL.jsonl OUT.txt [--count N]
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hunt  # puts finders/ubahn on the path
import network
import penpa
import penpa_decode

RULE = (
    "Parity mirror: compare each number in row N with the number of the same "
    "kind in column N (row 1 with column 1, and so on). Where both are "
    "non-zero, one is odd and the other even. Only some numbers are given."
)


DIFFER_RULE = (
    "Mirror: each number in row N differs from the number of the same kind in "
    "column N (row 1 with column 1, and so on), unless both are 0. Only some "
    "numbers are given."
)


def link(n, found, givens, rule=RULE, blank=True):
    """`blank=False` draws no blank strip: the plain four-number puzzle."""
    t = penpa._table(n, n, blank)
    g = t.grid_origin
    kinds = penpa.KINDS_WITH_BLANK if blank else penpa.PIECE_ORDER
    keep = set()
    for axis, i, k in givens:
        j = kinds.index(network.KIND_NAMES[k])
        at = (
            t.cell(penpa.MARGIN + j, g + i)
            if axis == "r"
            else t.cell(g + i, penpa.MARGIN + j)
        )
        keep.add(at)
    strips = range(len(kinds))
    numbered = {t.cell(penpa.MARGIN + j, g + i) for j in strips for i in range(n)}
    numbered |= {t.cell(g + i, penpa.MARGIN + j) for j in strips for i in range(n)}
    layer, rules = penpa._layer, penpa._rules_text

    def only_givens(**filled):
        if "number" in filled:
            filled["number"] = {
                at: v
                for at, v in filled["number"].items()
                if at not in numbered or at in keep
            }
        return layer(**filled)

    penpa._layer = only_givens
    penpa._rules_text = lambda k: rules(k) + "\n" + rule
    try:
        return penpa.link(n, n, found, blank_number=blank)
    finally:
        penpa._layer, penpa._rules_text = layer, rules


def parse(text):
    head, value = text.split("=")
    line, name = head.split(":")
    return (line[0], int(line[1:]) - 1, network.KIND_NAMES.index(name)), int(value)


def read_back(url, n, found, givens, rule=RULE, blank=True):
    kinds = penpa.KINDS_WITH_BLANK if blank else penpa.PIECE_ORDER
    d = penpa_decode.Decoded(url)
    by_row, by_col = penpa_decode.numbers_of(d, len(kinds), n, n)
    order = [network.KIND_NAMES.index(k) for k in kinds]
    shown = {}
    for axis, table in (("r", by_row), ("c", by_col)):
        for i, strip in enumerate(table):
            for j, v in enumerate(strip):
                if v is not None:
                    shown[axis, i, order[j]] = v
    assert shown == givens, (shown, givens)
    assert penpa_decode.edges_of(d, len(kinds)) == found
    assert rule in d.rules


def main(argv):
    p = argparse.ArgumentParser()
    p.add_argument("hunt_dir")
    p.add_argument("minimal")
    p.add_argument("out")
    p.add_argument("--count", type=int, default=5)
    a = p.parse_args(argv)
    run = json.loads((Path(a.hunt_dir) / "run.json").read_text())["config"]
    finder = hunt.MirrorFinder(
        run["rows"], run["pair"], run["parity"], run["with_blank"], 60, run["nonzero"]
    )
    with (Path(a.hunt_dir) / "examples.jsonl").open() as f:
        records = [json.loads(line) for line in f]
    with Path(a.minimal).open() as f:
        results = [json.loads(line) for line in f]
    out = []
    for res in results:
        if res.get("count") != a.count:
            continue
        found = finder.candidate_from_record(records[res["example"]]).network
        givens = dict(parse(x) for x in res["givens"])
        url = link(finder.n, found, givens)
        read_back(url, finder.n, found, givens)
        out.append(f"grid {res['example']}: {' '.join(res['givens'])}\n{url}\n")
    Path(a.out).write_text("\n".join(out))
    print(f"wrote {len(out)} links, each read back")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
