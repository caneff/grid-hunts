import json
import sys
import time

sys.path.insert(0, ".")
import hunt
import links
import sat_check

cfg = json.load(open("diag-opposite-nz-both-blank/run.json"))["config"]
f = hunt.MirrorFinder(
    6, cfg["pair"], cfg["parity"], cfg["with_blank"], 60, cfg["nonzero"]
)
recs = [json.loads(l) for l in open("diag-opposite-nz-both-blank/examples.jsonl")]
sm = sat_check.SatMirror(f)
for l in open("minimal-both-blank.jsonl"):
    r = json.loads(l)
    found = f.candidate_from_record(recs[r["example"]]).network
    g = dict(links.parse(x) for x in r["givens"])
    t = time.time()
    st, net = sm.check(list(g), g, 60)
    # drop each given: must not stay unique (drop-one minimality)
    drops = [sm.check([x for x in g if x != y], g, 60)[0] for y in g]
    print(
        r["example"],
        r["count"],
        st,
        net == found,
        "drops:",
        set(drops),
        f"{time.time() - t:.2f}s",
    )
