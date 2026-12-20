# doppelganger_rank (retired)

Retired 2026-12-20 (issue #214, Chris's ruling): the Doppelganger + Full Rank
hunt is finished, moved here from `finders/doppelganger_rank/` with `git mv` so
it stops costing gate time.

- **Last passed the gate at:** `085ff69` (this folder is unchanged since `e11585e`).
  `test_hunt_9x9.py` was in the slow group, outside the gate.
- **Results:** the 9x9 hunt of record and its links,
  `docs/research/2026-10-22-doppelganger-rank-9x9-hunt/`; the rules, decision
  log and other notes, `docs/research/2026-10-22-doppelganger-*`.
- **Untested from here on.** `tests/all.sh` does not list anything under
  `archive/`, so imports of `finders/halver/`, `finders/query/`,
  `finders/hunt/` or of other loose modules, and any `Path(__file__)` lookup of
  a sibling finder, no longer resolve from here or may drift.
- **Reviving** is a ticket that moves this folder back to
  `finders/doppelganger_rank/`, restores its `BUILD` file from history and
  makes its suites pass.

## Terms

A 9x9 Doppelganger sudoku with Full Rank clues. Rules and sources:
`docs/research/2026-10-22-doppelganger-full-rank-rules.md`. **Value**
already means other things in `GLOSSARY.md`; here it, and **clue**, mean the
following.

- **doppelganger** — the board rule: every row, column and box holds one 0
  and eight of the digits 1 to 9. The solver is not told where the 0s are.
- **missing digit** — the one digit of 1 to 9 that a row, column or box does
  not hold. No two rows miss the same digit, nor two columns, nor two boxes;
  a 0's row, column and box miss three different digits.
- **notespace** — the cells outside the grid where the solver writes the
  missing digits: one cell per row in a strip right of the grid, one per
  column in a strip below it, and a 3x3 for the boxes.
- **rank clue** (**clue** here) — a number outside the grid at one end of a
  row or column: the rank, 1 the lowest, of the number that row or column
  makes read away from the clue, among the 36 numbers the 9 rows and 9
  columns make read both ways. A 0 is read as the digit 0, so every number
  has nine digits. Equal numbers share a rank: a number's rank is 1 more
  than how many of the 36 are strictly smaller.
- **mark** — a digit Chris entered on the opening board as a deduction from
  its clues, in the grid or the notespace: checked against every solution,
  never posted as a constraint. `GLOSSARY.md`'s halver **mark** in this rule.
