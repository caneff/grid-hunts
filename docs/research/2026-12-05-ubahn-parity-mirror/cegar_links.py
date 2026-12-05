"""Penpa+ links of cegar.py's found puzzles, built and read back by links.py.

uv run cegar_links.py OUT.txt cegar-k2.jsonl cegar-k3.jsonl ...
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
import links
import network

args = sys.argv[1:]
differ = args[:1] == ["--differ"]
args = args[1:] if differ else args
out = []
for log in args[1:]:
    line = json.loads(Path(log).read_text().splitlines()[-1])
    if line["verdict"] != "found":
        continue
    found = network.from_drawing(line["drawing"])
    givens = dict(links.parse(x) for x in line["givens"])
    rule = links.DIFFER_RULE if differ else links.RULE
    url = links.link(6, found, givens, rule)
    links.read_back(url, 6, found, givens, rule)
    out.append(f"{len(givens)} givens: {' '.join(line['givens'])}\n{url}\n")
Path(args[0]).write_text("\n".join(out))
print(f"wrote {len(out)} links, each read back")
