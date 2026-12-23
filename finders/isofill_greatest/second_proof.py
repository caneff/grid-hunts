"""The second proof of `isofill_finder.py verify` (#202): an isofill board
with greatest lines proved unique on PySAT lazy cuts
(`finders/engine_timing/isofill_sat.py`), which shares no code with
`sat_model.py` and takes no domain map. On clingo the slowest benchmark board
did not finish in 900 s; here it takes about 90 s
(`docs/research/2026-12-23-isofill-greatest-second-proof-timing.md`).
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "engine_timing"))

# isort: split
# `model` first: `isofill_sat` puts `finders/ubahn` ahead on `sys.path`, which
# has a `model.py` of its own.
from model import RuleCheck  # isort: skip

import isofill_sat  # isort: skip


def check(n, lines, time_limit):
    """The uniqueness of an n x n board with greatest `lines`, as the
    `RuleCheck` of `model.py`: `infeasible`, `unique` (its grid as `first`),
    `not_unique` (two grids) or `timeout`, never a verdict from a run the
    limit cut off."""
    try:
        found = isofill_sat.grids(n, 0, {}, most=2, time_limit=time_limit, lines=lines)
    except TimeoutError:
        return RuleCheck("timeout")
    status = ("infeasible", "unique", "not_unique")[len(found)]
    return RuleCheck(status, *found)
