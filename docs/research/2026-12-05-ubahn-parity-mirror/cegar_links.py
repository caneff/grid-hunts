"""Penpa+ links of cegar.py's found puzzles, built and read back by links.py.

uv run cegar_links.py OUT.txt cegar-k2.jsonl cegar-k3.jsonl ...
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
import links
import network

out = []
for log in sys.argv[2:]:
    line = json.loads(Path(log).read_text().splitlines()[-1])
    if line["verdict"] != "found":
        continue
    found = network.from_drawing(line["drawing"])
    givens = dict(links.parse(x) for x in line["givens"])
    url = links.link(6, found, givens)
    links.read_back(url, 6, found, givens)
    out.append(f"{len(givens)} givens: {' '.join(line['givens'])}\n{url}\n")
Path(sys.argv[1]).write_text("\n".join(out))
print(f"wrote {len(out)} links, each read back")
