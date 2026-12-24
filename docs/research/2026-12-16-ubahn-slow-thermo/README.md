# U-Bahn with slow thermometers on the outside numbers (2026-12-16)

**The code moved** (#254 to #260). The bridge is `finders/penpa_bridge/`
(receiver, card, loader; its `AGENTS.md`), the genre is `finders/ubahn/`
(`thermo_solve.py`, `thermo.lp`, `thermo_page.mjs`). This folder keeps the
notes, the board links and their minting scripts (`blank_board.py`,
`mint_edit_link.mjs`). Its own `bridge_server.py`, `thermo_solve.py`,
`thermo.lp`, `ubahn-bridge.js` and `browser_check.mjs` are gone (in git
history); the sections below name them as they were when written.
`ubahn-bridge.user.js` is now a copy of the new loader at version 5, kept
here only so an installed old loader's update check finds it and moves to
`finders/penpa_bridge/penpa-bridge.user.js`.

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
- `ubahn-bridge.user.js` (Tampermonkey) is a loader: on each page load it
  fetches `ubahn-bridge.js` from `bridge_server.py`, which reads it from
  disk, and runs it with the two grants passed in, so a change needs a page
  reload, not a Tampermonkey update. Its header carries `@updateURL` and
  `@downloadURL` (main on GitHub), as Chris's other userscripts do, for the
  loader itself. Version 3 and earlier held the code and had neither line.
- `ubahn-bridge.js`: Alt+Q or its button sends
  `pu.nx`, `pu.ny`, `pu.nx0`, every thermometer, the question layer's
  numbers and the edit link to `localhost:8765`, and draws the answer back:
  forced numbers in the solution layer, forced edges as solution lines,
  the count and warnings in a panel. Alt+R also writes, small, every value
  each other number can still take. The panel says why the count stopped
  (the cap, the time limit, every network found) and, on a board with no
  network, which thermometers and givens clash. It also lets a press on a
  thermometer's tip pick that thermometer up again, so dragging back
  shortens it and dragging on lengthens it (Penpa+ alone starts a new
  thermometer on every press: `re_specialdown` in `class_p.js`).
- `bridge_server.py`: the local end, stdlib only. Each board and answer go
  to `.scratch/ubahn-thermo/boards.jsonl` and `latest.json` (git-ignored: a
  unique answer is a solution).
- `thermo_solve.py` over `thermo.lp` (clingo; the network rules are
  `hybrid_clingo.lp`'s by way of `zero_all.lp`): three runs, each under 20 s.
  Count networks up to 50 (one answer set per network); cautious mode for
  the forced numbers and edges (dropped on a timeout, since a cut-short
  cautious run over-claims); every value each number can take, asked one
  value at a time ("Ranges, one value at a time" below; brave mode until
  #252). Each thermometer and given holds under its own assumption on a free
  external, so a board with no network gets a clingo core naming a set
  that clashes (not always the smallest).
- Engine: first written on CP-SAT (`model.build`), on my wrong claim that
  clingo had only the hybrid's program; moved to clingo when Chris asked
  why (2026-12-16). On Chris's 8x8 board with one thermometer, CP-SAT took
  7.3 s for count and forced facts and 29 s with min and max per number;
  clingo does all three, the full value sets included, in 0.14 s. The
  value sets agree with CP-SAT's ranges on that board.

`board-link-8x8.txt` is the same board at 8x8 (Chris, 2026-12-16).

To run the bridge today: `finders/penpa_bridge/AGENTS.md`.

## Checks (2026-12-16)

On clingo (the CP-SAT figures above were the same boards):

- Every number given for a 4x4 rectangle loop on 6x6: 1 network, 48 forced
  numbers, 12 forced edges, 0.03 s. No clue at all: 50+ networks and the
  4 border crosses forced, 0.04 s.
- Row 1 turn 2 then row 2 turn 0 on one thermometer, plus an unrelated
  given: no network, clash named as the thermometer and the two givens on
  it, the unrelated given left out. Reversed: 50+ networks.
- `browser_check.mjs ... --key r` with Chris's 8x8 thermometer (column
  turns 1 to 8, then column 8's straight): every number cell shows its value
  set, the turn numbers of columns 7 and 8 at least 2 (`2-4`, `24`), the
  panel "networks: 50+ (stopped at the cap of 50)", 0.1 s, no page error.
  The clash text was checked in the solver only, not on the page.
- The panel's text inherited the fork's dark-theme colour and was invisible
  on its white box (seen on Chris's screen); it now sets its own, checked as
  `rgb(17, 17, 17)` on the page through the loader.

On CP-SAT, before the move:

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

## Answers in the Problem layer (2026-12-16)

Chris could not delete what the bridge drew: it wrote into the Solution layer
with no undo records. Ruling (option a): the bridge writes into the Problem
layer in light blue (number style 8, line style 9), a colour only it uses,
through Penpa+'s `record()` under one undo group. Delete works on its marks,
one Ctrl+Z takes back a whole answer, a send skips light-blue numbers when it
reads the givens, and each answer and the clear button remove every
light-blue mark. Recolouring a mark keeps it as a given. Marks left in place
ship with a Share link, so clear before sharing. Checked headless through the
loader on the fork (`browser_check.mjs --key r`): 64 marks after a send, 64
after a second send with `givens: 0`, the first answer's 64 back after one
undo, 0 after a second, the thermometer kept.
Forced edges, checked the same way with `--givens`: every number given for a
2x2 loop in the top-left corner of the 8x8 board gives 1 network and 4
forced edges, drawn as a light-blue loop through the four cell centres; 4
lines after a second send, 4 after one undo, 0 after a second.

## What SudokuMaker does with marks, and the bridge copying it (2026-12-16)

Chris asked for SudokuMaker's behaviour: candidates are truth, and clearing
them is how to start again from the base puzzle. Read in the recorded
SudokuMaker bundle
(`sudokumaker-custom-constraints/.scratch/dfm-compare/prod-main.js`, app of
2026-10-02; the `TX` class, `i_`, `s_`, `N3`, `og`):

- "Find all solutions and valid candidates" solves from the cells as they
  stand: a non-given cell's entered value or centre pencil marks restrict it
  (`usingUserData` is any non-given cell with a value or candidates).
- With such marks present the log opens "Making use of the filled-in values
  and pencil marks..." and the verdict reads "This is a unique solution
  (based on already entered values and pencil marks.)", or "All solutions
  found (based on ...)".
- Each solution found is folded in (`i_`): a cell with one value across them
  all gets that value, any other cell the union of its values as candidates.
  The result overwrites every cell's value and candidates (`s_`), live every
  100 solutions or second, as one undo step.
- A setting, off by default, "Clear the grid before finding all solutions
  and valid candidates", clears first (`N3`); otherwise clearing is by hand.
- It writes the union of the solutions found even when counting stops at its
  limit or time limit, so candidates can be too narrow then.

The bridge copies this with its light-blue marks: a forced number is the
entered value, a range the centre pencil marks, and a light-blue line a
forced edge, which SudokuMaker has no counterpart for. Every send restricts
each marked number cell to its marked values and holds every marked line,
each behind its own assumption so a clash names the marks; the panel says
"using the light-blue marks" and its verdict adds "(based on the
light-blue marks)". A run cut short by the time limit still writes what it
found, as SudokuMaker does (Chris's ruling, 2026-12-16): forced numbers
then may be wrong and ranges too narrow, the panel says so, and clearing the
marks is how to redo it. The bridge has no "clear first" setting; Chris
clears by hand.

Timed on Chris's slow board (the last in `.scratch/ubahn-thermo`, which hit
the 20 s limit), solver alone, one run each: no marks and a 120 s limit,
77 s, nearly all in the ranges (brave) run; only the forced numbers and
edges fed back as marks, ranges still cut short at 120 s; the complete
ranges fed back, 0.37 s with the same ranges. So the marks speed a send up
once ranges are among them, and a cut-short first send writes ranges that
may be too narrow, which later sends then hold.

## Ranges, one value at a time (#252, 2026-12-19)

The same board with no marks now takes the whole solve about 4 s at the
default 20 s per run (3.5, 4.1 and 4.5 s, load about 15 on the 32-core box),
and the ranges are complete and equal to the long brave run's 233 values.
`thermo.lp` holds each outside number order-encoded (`atleast(A,V)`), and
`_possible` asks one grounded control for each (cell, value) as an
assumption, highest values first, skipping values an earlier network showed,
on `--configuration=frumpy` with four threads (`RANGE_THREADS`).

Measured on that board, ranges only, one thread, one run each with several
running at once (load 15 to 29), so read them as rough; `-` was not measured:

| Ranges | Exact count (before) | Order-encoded |
| --- | --- | --- |
| brave, default | 130 s | - |
| brave, `crafty` | 69 s | 45 s |
| brave, `frumpy` | - | 49 s |
| per value, `crafty` | 29 s | 17 to 22 s |
| per value, `frumpy` | - | 7 to 14 s |
| per value, `jumpy` | 58 s | 48 s |

Nearly all the time goes to proving a few values impossible (5 or more turns
in row 6 or 7). Also tried, with no clear gain: a parity clause (a line with
no branch cell holds an even number of turns), a clause that a line's four
numbers fit its width, and adding each refuted value back as a constraint.
Seeding from the count run's networks was not tried.

Threads, with no constraint added back, three runs each at load 11 to 19,
ranges only, on that board and on the last board of 2026-12-16 with its marks
stripped (a harder one, drawn later; 180 values):

| Threads | Slow board | Later board |
| --- | --- | --- |
| 1 (one run) | 7 s | 23 s, cut short at the default |
| 2 | 4.7 to 7.6 s | 11.5 to 12.4 s |
| 3 | 4.9 to 5.1 s | 11.2 to 14.0 s |
| 4 | 3.5 to 3.8 s | 8.8 to 9.5 s |

Limits: the panel has the two SudokuMaker offers, how many networks to count
("networks up to", default 50) and how long each clingo run may take
("seconds per run", default 20; there are three runs, count, forced and
ranges, and the ranges limit covers all its values together). They are kept
in the browser's localStorage and sent with each board. Checked on the fork:
a cap of 7 reads "networks: 7+ (stopped at the cap of 7)"; a second send
reads "using the light-blue marks: 64 cells, 0 lines".

## Slow-bahn (2026-12-22)

A 7x7 with one slow thermometer through 32 outside cells and, since
2026-12-24, one given: c2 turns = 0, off the thermometer. One network
(Chris's puzzle, found by editing a hunted board and adding c3 branches and
c7 branches to its thermometer).

**The given (Chris, 2026-12-24).** The puzzle was already unique without it;
the 0 is there to ease the start in columns 1 and 2. A scratch scorer rated
each board by its hardest single step (how many number, cell and line changes
it makes, one row or column at a time, before one assumption fails; not always
the fewest possible):

| Board | Hardest step |
| --- | --- |
| no given | 56, in column 2 |
| c3 crosses = 3 given | 38 |
| **c2 turns = 0 given** | **29** |
| c1 branches = 3 given | 11, too much given away |

Neighbours with no given did not help: of 787 saved unique boards with a 4
on the thermometer (the 2026-12-22 searches) the best scored 50, and so did
the best of 1,006 reroutes on the same network. The scorer did not finish 118
of the first and 910 of the second. No thermometer over 32 cells fits this
network without crossing itself, holding to the column crosses 2 to 6, the row
7 turns and a 4 at the tip. The score is a stand-in for how a step feels.

- Record: `slow-bahn.json` (the thermometer from the bulb, its numbers, the
  given, the network). `thermo_solve.py` on clingo finds one network and rules
  out a second, with the given and without it; no second engine has checked it.
- Penpa+: `slow-bahn-penpa.txt` (solve link with the answer check; on the
  board without the given, the full answer passed it and the answer less one
  line did not, and the answer is unchanged) and
  `slow-bahn-penpa-edit.txt` (edit link). Title "Slow-bahn", author ChinStrap.
  Both rules open "Draw a non empty and connected loop network" (Chris,
  2026-12-22; it was "totally connected"): without it a blank grid fits every
  clue (each count 0, the thermometer all 0), and `network.lp` assumes it (at
  least one edge).
- Penpa+ short link: none for the board with the given. The earlier
  https://tinyurl.com/26ucz54g (2026-12-22) holds the board without it, and
  on 2026-12-24 TinyURL sent it to a `preview/deprecated` page of its own, not
  to the puzzle. https://tinyurl.com/2y94bcj3 holds the "totally connected"
  rules.
- SudokuPad: sudokupad-art `puzzles/slow_bahn/` (v6: v5 with the
  given; the thermometer on a white halo above cell colours, and the non-empty
  wording). Short link: https://sudokupad.app/vc6vnonpek?setting-nogrid=true
  (v5, no given: https://sudokupad.app/mpwdf9zqyx?setting-nogrid=true)
