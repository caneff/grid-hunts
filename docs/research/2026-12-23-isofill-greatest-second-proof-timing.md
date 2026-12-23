# Second proof for isofill + greatest-line `verify`: clingo against PySAT lazy cuts (#202)

2026-12-23. `verify` needed an independent uniqueness check that finishes on a
10x10 isofill + greatest-line board, where CP-SAT (`model.py`) timed out at
60 s, 600 s and 1800 s. The bar: a `unique` answer within 600 s, one thread,
on each benchmark board. Clingo first, PySAT lazy cuts if clingo missed.

Boards (10x10, over `fixtures/three_corners_10x10.json`; their added lines and
grids are not published): `hit-1800`, the hit CP-SAT timed out on at 1800 s;
`fresh-1` and `fresh-2`, two hits of `isofill_finder.py` (seeds 1 and 2, `--trades
--triangle 3`).

## Clingo (`hit-1800` only)

Rules written from `rules.py`'s docstring: one digit per cell, n cells per
digit, reachability from each digit's first cell in reading order, a choice of
the greatest cell per line with the pair rule. Counted 2,808 grids at 4x4 and
matched `rules.py` on 3x3 and on 4x4 boards with a unique, an infeasible and a
not-unique verdict.

| board | status | seconds | engine | threads | load (1/5/15 min) |
| --- | --- | --- | --- | --- | --- |
| hit-1800 | timeout | 900 (limit set to 900) | clingo 5.8.3 | 1 | 22.5 / 16.5 / 12.8 |

Clingo missed the 600 s bar on the first board, so `fresh-1` and `fresh-2`
were not run on it, and its code is not landed.

## PySAT lazy cuts (`finders/engine_timing/isofill_sat.py` plus greatest lines)

A literal per line cell, exactly one true, and a clause per (greatest cell,
other pair, values) with the greatest cell not above the pair's sum. Flood-fill
cuts for connectivity, as the engine already had. CaDiCaL via PySAT 1.9.dev15.

| board | status | seconds | witness is the hit's grid | threads | load (1/5/15 min) |
| --- | --- | --- | --- | --- | --- |
| hit-1800 | unique | 86.2 | yes | 1 | 16.6 / 16.3 / 13.2 |
| fresh-1 | unique | 96.2 | yes | 1 | 22.4 / 22.5 / 19.4 |
| fresh-2 | unique | 104.0 | yes | 1 | 30.6 / 24.6 / 20.5 |

All three finish well inside 600 s, on a box at load 16 to 30 (32 cores, other
agents running), so the PySAT engine is the one shipped; `verify`'s
`--check-time-limit` defaults to 600 s, six times the slowest board.

The check shares nothing with `finders/isofill_greatest/sat_model.py`. One
change outside it: `lazy_search.py` loaded U-Bahn's `sat_model` by the bare
name `sat_model`, which an importer holding the isofill finder's `sat_model`
would have been handed instead, so it now loads that file under its own name.
