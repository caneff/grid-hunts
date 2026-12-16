# U-Bahn with slow thermometers on the outside numbers (2026-12-16)

**Idea (Chris, 2026-12-16).** Slow thermometers drawn through the outside
numbers, the numbers never decreasing from the bulb. A network is never
empty, so it always has turns, and nothing else is guaranteed: the network's
top and bottom rows each hold at least 2 turns (the leftmost cell of the top
row can only go right and down), and so do its leftmost and rightmost
columns, while a middle row can hold none. So on a slow thermometer through
all of one strip's turn numbers, every cell after the second-to-last of them
is at least 2. Straight, branch and cross numbers can all be 0 (a plain
rectangle loop).

**Rulings (grill, 2026-12-16).** Thermometers may cross any number cell; a
turn number cell on no thermometer is warned of, not refused. The bulb is
the lowest end. A digit typed in a number cell is a given. 6x6 to start, no
blank strip, `finders/ubahn/penpa.py`'s layout (cross, branch, straight, turn
from the outside in). Built directly, no spec (Chris's go).

## The loop: draw in Penpa+, solve here

- `board-link-6x6.txt`: the empty board, an edit link Penpa+ wrote itself
  (`blank_board.py | mint_edit_link.mjs`), opening in the Problem layer
  with the Thermo tool, solid grid lines and no answer check. Penpa+ reads
  `penpa.py`'s payload layout only as a solve link: under `m=edit` it drops
  every cell, icon and divider (the first board link, 2026-12-16, came
  through empty that way). So `blank_board.py` writes a solve link and
  `mint_edit_link.mjs` opens it on upstream Penpa+, picks the Thermo tool
  and saves `pu.maketext()`, refusing a board with no cells or icons.
- `ubahn-bridge.user.js` (Tampermonkey): Alt+Q or its button sends
  `pu.nx`, `pu.ny`, `pu.nx0`, every thermometer, the question layer's
  numbers and the edit link to `localhost:8765`, and draws the answer back:
  forced numbers in the solution layer, forced edges as solution lines,
  the count and warnings in a panel. It also lets a press on a
  thermometer's tip pick that thermometer up again, so dragging back
  shortens it and dragging on lengthens it (Penpa+ alone starts a new
  thermometer on every press: `re_specialdown` in `class_p.js`).
- `bridge_server.py`: the local end, stdlib only. Each board and answer go
  to `.scratch/ubahn-thermo/boards.jsonl` and `latest.json` (git-ignored: a
  unique answer is a solution).
- `thermo_solve.py`: the plain finder's CP-SAT model (`model.build`, flow
  connectivity), a count variable per number cell, `<=` along each
  thermometer, givens held. Counts networks up to 50 (solve, forbid on the
  edges, re-solve); forced numbers and edges by one solve per fact still
  seen with one value.

`board-link-8x8.txt` is the same board at 8x8 (Chris, 2026-12-16); an empty
8x8 board solves in 6.9 s (50+ networks), one 6-cell thermometer in 7.9 s.

Run: `uv run bridge_server.py` in this folder, open a board link, Alt+Q.

## Checks (2026-12-16)

- Every number given for a 4x4 rectangle loop on 6x6: 1 network, 0.5 s.
- No clue at all: 50+ networks, 2.2 s on one worker; the 4 forced numbers
  are the outer rows' and columns' crosses, 0 by the rules.
- Row 0 turn 2 then row 1 turn 0 on one thermometer: no network; the same
  thermometer reversed: networks.
- `browser_check.mjs` on the fork's page
  (`https://chinstrap45.github.io/penpa-edit/`), headless Chromium, the
  userscript loaded with its two grants stood in for: a mouse drag stored
  one 6-cell thermometer in `pu_q.thermo`; a press on its tip and a drag
  back two cells left one 4-cell thermometer; Alt+Q solved it (3 s), drew 4
  numbers back, no page error. Undo after a tip edit was not checked.
