# Second proof for isofill + greatest-line `verify`: clingo against PySAT lazy cuts (#202)

2026-12-23. `verify` needed an independent uniqueness check that finishes on a
10x10 isofill + greatest-line board, where CP-SAT (`model.py`) timed out at
60 s, 600 s and 1800 s. The bar: a `unique` answer within 600 s, one thread,
on each benchmark board. Clingo first, PySAT lazy cuts if clingo missed.

Boards (10x10, over `fixtures/three_corners_10x10.json`; their added lines and
grids are not published): `hit-1800`, the hit CP-SAT timed out on at 1800 s;
`fresh-1` and `fresh-2`, two fresh hits of `isofill_finder.py` on that opener.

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

## PySAT lazy cuts (`archive/finders/engine_timing/isofill_sat.py` plus greatest lines)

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
`--check-time-limit` defaults to 600 s, nearly six times the slowest board.

The check shares nothing with `finders/isofill_greatest/sat_model.py`. One
change outside it: `lazy_search.py` loaded U-Bahn's `sat_model` by the bare
name `sat_model`, which an importer holding the isofill finder's `sat_model`
would have been handed instead, so it now loads that file under its own name.

## Clingo again, tuned (2026-12-24): it finishes in 19 s

The clingo run above was one first-draft program on default settings. A tuned
program proves `hit-1800` unique under each of four presets, one thread each,
the four run at once, 600 s limit, clingo 5.8.3:

| preset | status | seconds | first grid at | conflicts | load (1 min) |
| --- | --- | --- | --- | --- | --- |
| default | unique | 19.4 | 9.4 s | 417,089 | 7.8 |
| `trendy`, `--sat-prepro=2` | unique | 20.0 | 17.9 s | 490,022 | 7.8 |
| `crafty` | unique | 92.4 | 86.1 s | 3,633,652 | 6.6 |
| `frumpy` | unique | 182.8 | 131.2 s | 3,639,195 | 7.3 |

What changed in the program, all at once, so no single gain is known:

- Order-encoded digits (cell holds at least v), and the greatest-line rule
  stated on them, one constraint per pair of thresholds in place of one per
  triple of digits.
- Each digit's first cell found by a chain in reading order, not `#min`.
- Three redundant facts every isofill grid keeps, the ones `sat_model.py`'s
  docstring lists: a cell shares its digit with a neighbour; two digits never
  take the two diagonals of a 2x2; cells n or more steps apart differ. They
  are written separately, but the idea is shared with the finder: a wrong one
  would be wrong in both proofs. Not timed without them.

Checks: 2,808 grids at 4x4, each kept by `rules.py`; on 150 random 4x4 line
sets the verdict matched `rules.py` under every preset (110 not unique, 32
infeasible, 8 unique).

Limits: one board, one seed per preset. `fresh-1` and `fresh-2` were not run.
PySAT's 86.2 s on this board was measured at load 16.6, and without the
redundant facts, so the ratio is rough.

## The swap (#315, 2026-12-24): clingo is the second proof

`second_proof.check` now answers from clingo, one thread, on
`finders/isofill_greatest/second_proof.lp` (the tuned program above). It
imports nothing from `sat_model.py` or `archive/finders/engine_timing/`, takes no
domain map, and the greatest-line clauses and the `lazy_search.py` loader
change #313 added to `engine_timing` are gone with it.

### Redundant facts: kept

`hit-1800`, default clingo settings, one thread, 600 s limit, the box at a
1-minute load of 29 to 39 (other agents' suites; the two runs were back to
back):

| program | status | seconds |
| --- | --- | --- |
| without the three redundant facts | timeout | 600.0 |
| with them (shipped) | unique | 27.7 |

The tuned program's 19.4 s above was measured at load 7.8; this one at load
about 30, so the two are not comparable beyond order of magnitude. Without
the facts the board does not finish in 600 s, so they stay. The 2,808 grids at
4x4 are still all found with them (`test_second_proof.py`, checked against
a solver-free tiling of the board).

### The shipped check on all three boards

`second_proof.check`, one thread, 600 s limit; the fresh boards are two hits of
`isofill_finder.py --no-verify` on the same opener (seeds 11 to 16, the first
two records; their lines and grids are not published). "Witness" is whether
the grid clingo returned is the hit's own grid.

| board | status | seconds | witness | load at start |
| --- | --- | --- | --- | --- |
| hit-1800 | unique | 27.7 | not compared (the hit's grid was not kept) | about 30 |
| fresh-1 | unique | 44.3 | the hit's | 9 |
| fresh-2 | unique | 12.8 | the hit's | 9 |

All three finish well inside 600 s. The two fresh boards were not timed
without the redundant facts, since `hit-1800` already settles it.
