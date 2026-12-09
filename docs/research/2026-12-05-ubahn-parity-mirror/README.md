# U-Bahn parity mirror on the outside numbers (2026-12-05)

**Question (Chris).** A 6x6 U-Bahn grid whose outside numbers obey a parity
mirror. Rulings: pair row i with column i (the main diagonal); the blank
number joins the four piece numbers; return valid grids, one per seed, no
uniqueness asked. Then: **anti-parity**, paired numbers of opposite parity.

**Answer: no 6x6 grid has anti-parity, nor does any board of any size.** The
pair row 1 / column 1 alone already fails it, for two kinds:

- **Cross.** A border cell has at most three arms, so neither row 1 nor
  column 1 holds a cross: both numbers are 0, the same parity.
- **Turn.** Along a border line, each stretch of line ends at a cell with one
  arm along the border and none outward, so its other arm points inward: a
  turn. A branch there has both arms along the border and sits inside a
  stretch. Each stretch has two ends, so a border line's turn number is even:
  row 1 and column 1 have the same parity.

Both arguments hold for every pair of border lines, so the anti-diagonal
pairing (row i with column n+1-i) fails the same way. With the blank number
included there is a second, independent bar: four flipped piece parities make
the piece totals of row i and column i differ by an even amount, so the blank
numbers, n less those totals, share a parity.

## Evidence

Every run: `hunt.py` (this folder), on `finders/ubahn/model.py`'s flow model,
one worker, 60 s limit, box load about 13.

| Run | Seeds | Result |
|-|-|-|
| `diag-opposite-blank/` (Chris's ruling as stated) | 0:1 | infeasible, 2 s |
| `diag-opposite/` (four piece kinds) | 0:20 | 20 infeasible, under 1 s |
| `anti-opposite/` | 0:3 | 3 infeasible |
| `diag-same/` (control: same code, same parity) | 0:3 | 3 grids, each verified |
| `anti-same/` (control) | 0:3 | 3 grids, each verified |

The controls show the parity constraint is not what empties the search on its
own: flipping `--parity` to `same` finds grids at once, and `verify` re-reads
each with `network.py` (rules and the mirror by counting, no solver).

`per_kind.py`: opposite parity on one or two kinds at a time, main diagonal.
On 6x6 (and 4x4), turn alone and cross alone are infeasible; straight alone,
branch alone and straight+branch each have a grid. On 5x5 every kind is
infeasible, for a reason of its own: the row-minus-column differences of a
kind sum to 0 over all i, which an odd count of odd differences cannot.

`single_index.py`: on 6x6, opposite turn parity (or cross parity) at index 1
alone is infeasible, at index 3 alone it has a grid. That locates the bar on
the border pair, which the proof above then explains.

## Anti-parity only on non-zero numbers

Chris, 2026-12-05: "what about anti parity only for non-zero clues". Two
readings, `--nonzero both` (a pair is held only when both its numbers are
non-zero) and `--nonzero either` (held unless both are zero), main diagonal,
10 seeds each:

| Run | Result |
|-|-|
| `diag-opposite-nz-both/` | 10 grids, each verified |
| `diag-opposite-nz-both-blank/` (blank number included) | 10 grids, each verified; Penpa+ links in `links/` |
| `diag-opposite-nz-either/` | 10 infeasible |
| `diag-opposite-nz-either-blank/` | 10 infeasible |

**Why `either` has none.** A border line that holds any line has an even turn
number of at least 2 (the proof above). Under `either`, a pair of border
lines then needs both empty (0 and an even non-zero number share a parity).
With rows 1 and 6 and columns 1 and 6 empty, rows 2 and 5 and columns 2 and 5
are the border of what is left and the argument repeats, down to the 2x2 in
the middle: four turns, row 3 and column 3 each 2 turns, same parity.

**Every `both` grid empties a border line at each corner pair.** Two
non-empty border lines both have even, non-zero turn numbers, which `both`
holds and fails; so one of row 1 and column 1 is empty, and one of row 6 and
column 6. All 10 blank-included hits show it (seed 3 empties rows 1 to 3 and
columns 4 to 6).

## Fewest givens, drop-one per grid

Chris, 2026-12-05: minimal given outside numbers for the `both` reading, the
rule printed and in force in every uniqueness check, blank numbers allowed as
givens, the fewest over all grids the goal and this per-grid pass first.

`minimal.py diag-opposite-nz-both-blank minimal-both-blank.jsonl`: from all
60 numbers of each of the 10 grids, drop each in one seeded order (seed 0)
when the network stays unique under the rule (CP-SAT, `model.py` flow plus
`MirrorFinder.constrain`, one worker, 60 s limit); the final set re-proved on
the tree encoding. Every full set was unique; no check timed out; every final
set re-proved unique; 2 to 6 s a grid, 61 checks each.

| Givens | Grids |
|-|-|
| 5 | 2, 3, 4, 9 |
| 6 | 0, 5, 7 |
| 7 | 1, 6 |
| 9 | 8 |

So the fewest over all grids is at most 5 (grid 2:
`r4:straight=2 r5:blank=1 c2:blank=4 c3:turn=2 c6:straight=2`). Each count is
one drop order's minimal set, not that grid's minimum. Proving 4 or fewer
impossible is not done: a set-by-set sweep is about 420 candidate givens
(60 numbers, values 0 to 6), so size 3 alone is about 12 million checks.

### The 5-given puzzles, and a second engine

`links.py` writes a Penpa+ link per 5-given set (`five-given-links.txt`,
grids 2, 3, 4 and 9): only the givens shown, the blank strip drawn, the rule
added to the rules text, the plain link's answer check. Each link is read back
with `penpa_decode.py`: the numbers shown are exactly the givens and the
answer is the grid. A screenshot of grid 2 on the live page shows the five
givens in their strips. `penpa-browser-check.mjs` was not run: a Node module
it imports is not installed here.

`sat_check.py` is the check on PySAT/CaDiCaL: one incremental solver, a unary
counter per line and kind, the rule as clauses, the givens as assumptions,
lazy connectivity cuts. `sat_verify.py` re-checks all 10 drop-one sets on it:
each unique with the same network, and each set with any one given dropped
not unique, so it agrees with CP-SAT on every set. A check there takes 1 to
5 ms against about 50 ms on CP-SAT.

## Fewest givens over all grids: 2, proven

`cegar.py` (counterexample cuts on `sat_check.SatMirror`, one worker): a
master picks a network and at most K positions, a check looks for a second
network under the rule and those givens, and each second network found adds
a clause valid for every grid and every K. A master with no answer at K is a
proof that no grid has a unique puzzle with K or fewer givens.

| K | Rounds | Seconds | Verdict | Givens |
|-|-|-|-|-|
| 5 | 36 | 0.2 | found | `r3:turn=1 r4:blank=5 c2:blank=0 c4:straight=0 c4:blank=2` |
| 4 | 448 | 5.0 | found | `r1:turn=4 r3:straight=3 r3:branch=0 r4:blank=4` |
| 3 | 338 | 3.0 | found | `r4:turn=3 c3:straight=4 c4:branch=4` |
| 2 | 237 | 1.5 | found | `r4:turn=1 c5:straight=5` |
| 1 | 154 | 1.0 | none | |

Each found puzzle was re-checked on CP-SAT (`minimal.check`, unique, same
network) and by `network.py` and `MirrorFinder.why_not_mirror` (the rules
and the mirror by counting). The K = 1 proof was cross-checked by
`k1_brute.py`, which shares none of the cut logic: all 420 single givens
(60 positions, values 0 to 6) on CP-SAT, 304 not unique, 116 infeasible, no
unique, no timeout (62 s). The logs are `cegar-k1.jsonl` to `cegar-k4.jsonl`
(K = 5 was a sanity run, not kept); `fewest-given-links.txt` holds the
Penpa+ links of the 2-, 3- and 4-given puzzles, each read back by
`links.read_back`, and a screenshot of the 2-given one on the live page shows
its two givens in their strips.

## A second rule: differ, unless both are 0

Chris, 2026-12-05: anti-parity is hard to use from a solver's seat. The
replacement asked for: row N's number of each kind differs from column N's,
unless both are 0 (`--parity differ --nonzero either`, blank number
included). Without the exemption it has no grid: border lines hold no cross,
so row 1's and column 1's cross numbers are both 0 (`diag-differ-all-blank/`,
3 seeds infeasible).

- `diag-differ-either-blank/`: 10 grids from 10 seeds, each verified.
- `minimal-differ.jsonl` (drop-one on CP-SAT): 4 grids are not unique even
  with all 60 numbers; the other 6 come down to 9, 11, 14, 14, 16 and 17
  givens. PySAT (`sat_check.py`, its new `differ` clauses) agrees on all 6.
- `differ-cegar-k1.jsonl`: no 1-given puzzle; cross-checked by
  `k1_brute_differ.py` on CP-SAT (420 single givens: 344 not unique, 76
  infeasible, none unique).
- `differ-cegar-k2.jsonl`: a 2-given puzzle, `r4:blank=6 r5:turn=6`, found at
  2,650 rounds in 498 s (rounds slowed from about 0.006 s to 0.5 s each);
  unique on CP-SAT with the same network and passing the rule reader. **The
  fewest givens under `differ` is 2, proven.** The puzzle is thin: the empty
  row 4 splits the board, so the network sits in rows 5 and 6.
- `differ-given-links.txt`: its Penpa+ link (`cegar_links.py --differ`),
  read back with the differ rules text. These logs predate `cegar.py`
  writing its rule into each line, so the flag names it.

### No empty line given: still 2, proven (2026-12-06)

Chris, 2026-12-05: "6 blanks given is too lame to be fun". A blank number of
6 is no longer a given (`cegar.py --no-empty-line`; `pair_brute.py
--no-empty-line`).

- `differ-noempty-k2.jsonl`: `cegar.py` at k=2 timed out at 30 minutes
  (4,101 rounds, each slowing to about 0.7 s), no verdict.
- A try at more cuts per round (up to 8 second networks a round, each cut in
  its 4 symmetric images) was slower, not faster: 302 rounds in 480 s on the
  unbanned k=2, against 2,650 rounds and a find at 498 s before, because 9,618
  cuts swamped the master. Not kept.
- `pair_brute.py` checks every 2-given puzzle instead: 465 position pairs (one
  per class under identity, half turn, transpose, anti-transpose) times every
  value pair feasible on its own, on `sat_check.SatMirror`. 18 to 22 s a run, no
  timeouts.
  - `differ-pairs.jsonl` (no ban), the control: 15,324 checks, 2 unique
    classes. One is the anti-transpose of `r4:blank=6 r5:turn=6`; the other
    is new, `c2:straight=6 c3:turn=6`.
  - `differ-pairs-noempty.jsonl` (ban): only `c2:straight=6 c3:turn=6`.
    Unique on CP-SAT too (`minimal.check`, flow and tree, same network).
    With no unique single given (above), **the fewest givens under the ban
    is 2, proven**, and that pair, up to symmetry, is the only puzzle of that
    size. It is still thin: a full column of straights beside a full column
    of turns.
- `differ-noempty-links.txt`: its Penpa+ link, read back with the differ
  rules text.

### No 6 given at all: 3, proven (2026-12-06)

Chris, 2026-12-06: "6 anything too lame as a given digit. if it winds up
being that way in the final answer fine but I dont want it given". No given
is 6, of any kind (`--no-full-line` on `cegar.py` and `pair_brute.py`); the
answer may still hold a 6.

- `differ-pairs-nofull.jsonl`: every 2-given puzzle, none unique (11,422 not
  unique, 542 infeasible, no timeouts). With no unique single given, the
  fewest is at least 3.
- `differ-nofull-k3.jsonl`: `cegar.py` at k=3 timed out at 30 minutes (4,932
  rounds).
- `differ-triples-nofull.jsonl`: `pair_brute.py --k 3`, every 3-given puzzle
  over 8,555 position classes, a value set checked only when each pair in it
  is feasible. It hit its 2-hour cap after at least 2,000 classes (the last
  progress line; about 1.5 s a class, slower than the k=2 rate implied) and
  found 3 puzzles, no timeouts. **The fewest givens under the ban is 3,
  proven**; the list of 3-given puzzles is not complete.
  - `c1:turn=0 c3:straight=5 r6:turn=0`
  - `c1:turn=0 r4:straight=5 r5:turn=4`
  - `c1:straight=3 c2:blank=4 c4:straight=5`

  Each is unique on CP-SAT too (`minimal.check`, flow and tree, same
  network).
- `differ-nofull-links.txt`: their Penpa+ links, read back with the differ
  rules text.

### Border turn 0 is lame too (2026-12-06)

Chris, 2026-12-06: "0 turns in r16 or c16 is lame". A non-empty border line
holds at least 2 turns, so turn 0 there only says the line is empty.
`--no-lame` bans it along with any 6. Of the three 3-given puzzles above,
only `c1:straight=3 c2:blank=4 c4:straight=5` survives, so the fewest stays
3. The sweep to list every 3-given puzzle under this ban was stopped for the
no-blank question below.

### No blank numbers at all: 4, proven (2026-12-06)

Chris, 2026-12-06: "no given blanks just the normal 4 clue version". No blank
numbers exist: none is given, and the rule compares turn, straight, branch
and cross only (`--no-blank`, `cegar.RULE["with_blank"]`). The `--no-lame`
bans hold.

- `differ-noblank-k1.jsonl`, `differ-noblank-k2.jsonl` (`pair_brute.py`): no
  puzzle with 1 or 2 givens (59 and 7,283 checks, no timeouts).
- 3 givens, none, by two methods: `pair_brute.py` (`differ-noblank-k3.jsonl`,
  classes 1 to 1,500, stopped; then `-s1` to `-s3`, the rest) and
  `pool_brute.py` (`differ-noblank-k3-pool.jsonl`, all 4,324 classes in 51 s).
- 4 givens: `pool_brute.py`, three shards (`differ-noblank-k4-s1` to `-s3`)
  over all 48,852 classes, 6 to 14 minutes each: **281 puzzles**, no
  timeouts. **The fewest givens is 4, proven.**
- `differ-noblank-links.txt`: 8 of them, picked for using all four kinds,
  both rows and columns, and fewest 5s; each unique on CP-SAT too (flow and
  tree, same network) and read back. `links.py` draws no blank strip for
  them (`blank=False`).

Chris, 2026-12-06: "I want puzzles that only have at most one 4+ given".
Of the 281, exactly one: `c1:straight=3 c3:straight=5 c6:straight=3
r4:cross=3`, unique on CP-SAT too; its link is in
`differ-noblank-onebig-links.txt`. The 4-given sweep was exhaustive, so it is
the only 4-given puzzle under that limit.

Two speedups along the way:

- `pair_brute.py` slowed from 0.19 to 2.2 s a class over a long run: each
  check leaves a dead forbid clause in the one solver. A fresh process ran
  the same classes at 0.27 s. `--rebuild N` starts a fresh solver every N
  checks.
- `pool_brute.py` screens with a pool of networks under the rule (random
  edge assumptions, four images each, plus every network a check finds): a
  value set two pool networks share is not unique, with no SAT call. On the
  blank version's k=2 ban run it matches `pair_brute.py` count for count
  (1 unique, 944 infeasible, 13,330 not unique) in 5.5 s against 20 s.

## Plain U-Bahn under the same limits (2026-12-06)

Chris, 2026-12-06: "smallest number of givens for standard u-bahn with these
restrictions?" No mirror rule (`--parity none`, which `hunt.py` and
`sat_check.py` read as no clause), the four standard numbers, and the limits:
no 6, no border turn 0 (`--no-lame`), at most one given of 4 or more
(`--max-big 1`). The same limit on the differ version reproduces its one
4-given puzzle.

- `plain-k1.jsonl` to `plain-k3.jsonl`: no puzzle with 1 to 3 givens, no
  timeouts.
- `plain-k4-s1` to `-s3`: all 48,852 classes, exactly 3 puzzles, no
  timeouts. Each walls the network into columns 1 and 2 with three zero
  givens on one column (two of them force an empty column):
  `c1:straight=4 c3:turn=0 c3:straight=0 c3:branch=0`,
  `c2:straight=4 c3:turn=0 c3:straight=0 c3:branch=0`,
  `c1:branch=4 c2:straight=0 c2:branch=0 c2:cross=0`.
  So the fewest is 4, but only by that trick.
- Chris ruled the trick out ("y" to banning three or more 0 givens on one
  line, `--max-zeros 2`); rerun on the shard that held two of them, none is
  left. The 5-given sweep under every limit is running in 6 shards.

## Plain U-Bahn, every given a 0 (2026-12-07)

Chris, 2026-12-07: "only 0 clues. what is the minimal amount, and dont give
blanks as clues". Plain 6x6 U-Bahn (no mirror rule), the four standard
numbers, every given a 0.

**The fewest givens is 7, proven; 8 without border turn 0s; 10 with that and at most one 0 a line** (corrected 2026-12-07: the 11 first reported rested on an unsound cut; see below). Every minimum
found is a small loop walled into two rows by the 0s.

`zero_cegar.py`: a master picks a network and at most K positions where its
number is 0; a second network N' found under those 0s adds the cut "S holds a
position where N' is not 0", which bans every subset of N''s zero set at once
and holds for every K. A master with no answer at K is a proof. Every run took
under a second.

| Limits | Fewest | Puzzle found | Log |
|-|-|-|-|
| none | 7 (none at 6) | `r2:straight r5:straight c1:turn c2:turn c3:turn c5:turn c5:branch`, a 2x3 loop | `zero-k.jsonl` |
| no border turn 0 (`--no-lame`) | 8 (none at 7) | `r2:straight r4:straight c2:turn c2:straight c2:branch c3:turn c5:turn c5:branch`, a 2x3 loop | `zero-k-nolame.jsonl` |
| at most 2 givens a line (`--max-zeros 2`) | 7 | `r2:straight r5:straight c1:turn c3:turn c3:branch c5:turn c6:turn`, a 2x3 loop | `zero-k-maxzeros2.jsonl` |
| both | 8 | `r2:straight r4:branch r5:straight c2:turn c2:branch c3:turn c4:turn c5:turn`, a 2x6 loop | `zero-k-nolame-maxzeros2.jsonl` |
| no border turn 0, at most 1 given a line (Chris, 2026-12-07) | 10 (none at 9, sound cut); the old run's 11 was too high | `r1:branch r2:turn r3:turn r4:turn r5:turn r6:straight c2:branch c3:turn c5:turn c6:branch`, a 6x2 loop in columns 1 and 2; link in `zero-sound-links.txt` | `zero-sound-6x6.jsonl` (old: `zero-k-nolame-maxzeros1.jsonl`) |

### Blank 0s allowed (2026-12-07)

Chris, 2026-12-07: "same search but blanks allowed as 0s". The blank number
joins as a fifth kind, so blank=0 (a full line) may be given; still no border
turn 0 and at most one 0 a line (`zero_cegar.py --with-blank --no-lame
--max-zeros 1`, `zero-k-blank-nolame-maxzeros1.jsonl`). **The fewest is 8,
9 or 10**: the 10-given puzzle below stands, and the sound cut proves none at
7 but timed out at 8 after 31 minutes (`zero-sound-6x6.jsonl`). The first run's
"none at 9" (458 s, K = 9 alone 270 s and 32,839 rounds) rested on the
unsound cut. The puzzle:
`r1:blank r2:branch r3:turn r5:turn r6:branch c1:blank c2:straight c3:turn
c4:turn c5:turn`, all 0. Row 1 and column 1 are full lines. Its link, with
the blank strip, is `zero-blank-links.txt`; it passed the same checks below.
The log's `with_blank` field was added after the run (the flag was on; the
script now writes it).

### The cut was unsound; re-proved with a sound one (2026-12-07)

The cut above, "S holds a position where N' is not 0", also bans every
puzzle whose one answer is N' itself: such an S sits inside N''s zero set. So
did the seed cuts from rectangle loops (`zero_hunt.py`), which ban every
puzzle whose answer is a rectangle loop. A master with no answer at K then
proved nothing. The sound cut is "S holds a position where N or N' is not 0":
S must not fit both. `zero_hunt.py --sound` cuts that way (both networks
mapped by the same symmetry), with no seeds and no cuts file. Puzzles found
under the old cut are still puzzles (the checks below do not use the cuts);
only the "none at K" claims fell.

Re-run with `--sound` (`zero-sound-6x6.jsonl`, each case capped at 30 minutes):

| Limits | Old | Sound |
|-|-|-|
| none | 7 | 7 (0.4 s) |
| no border turn 0 | 8 | 8 (0.6 s) |
| at most 2 a line | 7 | 7 (0.3 s) |
| both | 8 | 8 (1.1 s) |
| no border turn 0, at most 1 a line | 11 | **10** (1.9 s), a 6x2 loop, the kind the rectangle seeds banned |
| that, plus blank 0 allowed | 10 | none at 7; timed out at 8 (31 min, 381,286 cuts) |

The 10-given puzzle passed the checks below (`zero-sound-links.txt`). The
7x7 interesting hunt (every line touched, a cross, 3 branches, at most 2 a
line) ran under the old cut and was stopped at K = 7; its "none at 6" is
void and its log was not kept.

`zero_pernet.py` (fewest for one fixed network N) cuts only N's own 0s, so its
cut is sound for N. Of 200 sampled interesting 7x7 networks under those
limits, none can be a puzzle: in each, another network has 0 at all of N's
0s.

### Interesting 7x7, at most two 0s a line: 15 givens found (2026-12-07)

Chris, 2026-12-07, ruled the cap up to two 0s a line for the interesting 7x7
(every row and column touched, at least one cross and 3 branches), keeping
only 0 givens, blank 0 allowed and no border turn 0. A sound global search is
out of reach (the 6x6 blank case above timed out at K = 8), so
`zero_pernet.py` finds the fewest for each sampled network, sound for that
network. Dense networks never work: their few 0s are shared by another
network. `--max-cells` samples sparser ones (1,000 networks a cap, seed 2;
full logs kept in the git-ignored `.scratch/`):

| Networks | Puzzles | Fewest found | Time |
|-|-|-|-|
| any size, 5,200 sampled (40 to 45 cells used) | 0 | - | 70 s |
| at most 32 cells | 0 | - | 30 s |
| at most 26 cells | 1 | **15** (26 cells) | 54 s |
| at most 20 cells | 1 | 16 (20 cells) | 46 s |

The 15: `r1:branch r2:turn r2:branch r3:turn r4:turn r5:turn r6:straight
r6:blank r7:straight c2:straight c3:branch c4:turn c6:branch c6:cross
c7:branch`, all 0. The 16: `r1:straight r2:straight r3:blank r4:turn
r4:branch r5:turn r6:straight r7:straight c1:branch c2:straight c3:turn
c4:turn c4:branch c5:blank c6:branch c7:straight`. Both passed the checks
below (`zero_links.py` now reads the board size from each record); records in
`zero-7x7-found.jsonl`, links in `zero-7x7-links.txt`. Each is the fewest for
its network only; no bound is proven over all 7x7 networks.

### 7x7, only 0 givens, no blank givens, asymmetric: 12 found (2026-12-08)

Chris, 2026-12-08: a 7x7 or 8x8 with at least one branch and one cross in
the answer, every given a 0, no blank given; first with `turn=0` given on
every row but the first and last, then "not so symmetric", then the row
condition dropped "if we can keep it unique", then "3 0s in one row/col is
also pretty lame" (at most 2 a line). No border turn 0 throughout.

`zero_pernet.py` (fewest for each sampled network, sound for that network),
with new flags: `--turn-free-rows` and `--cross-branch` (on `zero_hunt.Hunt`),
`--min-cols W`, `--asymmetric` (N equals none of its 8 images; a symmetric
shape off the board's centre still passes), `--rect-cuts` and `--learn`.

- **Turn-free rows** (`turn=0` given on rows 2 to 6, counted): 155 puzzles in
  about 2,400 networks capped at 30, 24 and 20 cells, fewest 13, every one
  walled into 3 columns; with `--asymmetric --min-cols 4` one in 1,000, 17
  givens. Why so few: a rectangle loop on rows 1 to 7 meets the forced
  givens, so it beats any N whose nonzero numbers cover its own.
- **Row condition dropped**, sampled blind: 0 puzzles in 3,000 networks
  (caps 30, 26, 22). A 2x2 or larger rectangle loop inside N's nonzero
  numbers is a second answer to every set of 0 givens.
- **`--learn`**: when N's fullest set of 0s has a second network M, the
  sampler gets the clause "N is 0 at some givable position where M is not",
  in M's 8 images. It is necessary for any puzzle, so no puzzle is lost.
  `--rect-cuts` seeds the same clause from every rectangle loop. Uncapped
  (`--min-cols 4`): 400 of 400 networks are puzzles, fewest 12, 7,457 cuts
  learned, 10 minutes.
- **At most 2 a line** (`--max-zeros 2`, `zero-7x7-learn-cap2.jsonl`): 321 of
  400 networks are puzzles (79 have none under the cap): 1 at 12 givens, 5
  at 13, 22 at 14; 41 s of checks.

The 12:
`r2:straight r4:branch r5:straight r6:branch c2:turn c3:turn c3:branch
c4:turn c5:turn c5:straight c6:turn c6:branch`, all 0, 30 cells in rows 3 to
7. Three 13s are kept beside it, one from the uncapped run that also meets
the cap. Records `zero-7x7-learn-cap2-found.jsonl`, links
`zero-7x7-learn-cap2-links.txt`, each checked by `zero_links.py` (below).
Each count is the fewest for its network; no bound over all 7x7 networks is
proven. 8x8 not run yet.

Checks: `zero_links.py` re-checks each puzzle on CP-SAT (`minimal.check`,
flow and tree: unique, same network), the network by `network.py`, and every
given as 0 by counting, then writes its Penpa+ link with no blank strip, read
back (`zero-links.txt`). Independent of the cuts, CP-SAT on every set of 1 or
2 zero givens (1,224 checks, 75 s): none unique. Each puzzle is one the master
happened to find, not a list of all minimal ones.

**Correction (2026-12-08):** the 12 above is symmetric. `--asymmetric`
then compared whole-board images only, so a symmetric shape off the board's
centre passed. `shape_symmetric` (in `zero_pernet.py`) now moves each image
to the top-left corner before comparing. The 12 fails it; the fewest
asymmetric one found under the cap is 13.

### At most 1 a line: none exists, proven (7x7 and 8x8)

Chris, 2026-12-08: at most one 0 given per row or column. Conditions as above
(cross, branch, at least 4 columns, asymmetric shape, no border turn 0).

- **Why so few:** every 2x2 loop must be beaten, and its only nonzero numbers
  are the turns on its two rows and two columns. So `turn=0` must sit on an
  interior line of every 2x2 window, and with no border turn 0 the `turn=0`
  lines must cover every adjacent pair of rows (or of columns): at least
  three lines, each spending its one given on turn.
- **Sampled:** the 2,200 networks already found, rechecked with the cap, and
  six capped `zero_pernet.py` hunts (2,500 more networks): none has a puzzle.
- **Proof:** `zero_hunt.py --sound --answer-cuts`. A second network M that
  fails the answer conditions can never be the answer, so every wanted
  puzzle's givens rule it out: its cut is M's nonzero set alone, which is
  sound. Every rectangle loop (no cross) seeds such a cut. A first network N
  that fails them is barred from the shape solver. Checked on 6x6 (cap 1,
  cross and branch): the same 12 givens as the plain sound cut, the same
  given set, in 0.6 s instead of 52 s.
  - 7x7: none at any K up to 14 (one a line, 14 lines), 7 s
    (`exact-7x7-cap1.jsonl`).
  - 7x7 with only cross and branch kept: one 14, a mirror-symmetric ladder
    in rows 1 to 4 (`exact-7x7-cap1-cb.jsonl`). The asymmetry condition is
    what rules out the cap.
  - 8x8: none at any K up to 16, 22 s (`exact-8x8-cap1.jsonl`).
  - 9x9: none at any K up to 18, 76 s (`exact-9x9-cap1.jsonl`), though the
    `turn=0` cover takes 4 of its 18 lines against 3 of 14 on 7x7.

### At most 2 a line, at most one line with two: 13, proven fewest (7x7)

Chris, 2026-12-08: "7x7 with max 1 2-cap". `zero_hunt.py --max-zeros 2
--max-doubles 1`, the same conditions and `--sound --answer-cuts`: none at
any K up to 12, then a 13 in 11.5 s (`exact-7x7-cap2d1.jsonl`):
`r1:straight r2:turn r3:branch r4:turn r5:turn r6:turn r6:straight
c1:branch c2:straight c3:branch c4:turn c6:turn c7:branch`, all 0, r6 the one
line with two. Checked by `zero_links.py` (CP-SAT flow and tree, network,
givens by count, link read back); link in `zero-7x7-cap2d1-links.txt`. On
6x6 `--max-doubles 0` gives the same 12 as the cap-1 run.

Every one (`--all`, `all-7x7-cap2d1.jsonl`, 26 s): 111 minimal puzzles, one
per symmetry class of given sets, 16 at 13 givens, 58 at 14, 37 at 15 (15 is
the most the caps allow). Each found set is barred with its 8 images and
their supersets, so the list is complete up to symmetry. All 111 re-checked
on CP-SAT (flow and tree) with links read back, for the sorter.

### Forcing the network's edges (7x7, 2026-12-09)

Chris wanted the clues to say which rows are the network's top and bottom
and which columns its left and right, without a case split, and without
`turn=0` on every interior row.

- **Which lines can be an edge.** Every piece of the network's top row is a
  turn, then straights or branches, then a turn (nothing above it); the
  bottom row alike, with the same piece kinds. So a line can be an edge
  only if one such piece survives the 0 givens: no `turn=0` on the line or
  on the piece's two end lines, and no cell between where straight and
  branch are both 0 (each from the line or the crossing one). A line can
  hold several pieces; one is enough to stay a candidate.
- **`--forced-box`** makes this a condition on the given set (clauses on the
  master, checked against a scratch reader on 6,000 random sets): at most
  `--box-lines B` rows and B columns can be an edge (B = 2 fixes the box).
  `--max-turn-zeros T` caps `turn=0` at T among rows and T among columns.
- **B = 2, no cap:** the first 7 found (13 givens) all rule out rows 2-6 by
  `turn=0` and columns by blocked cells: the turn-free rows again.
- **Why T >= 3:** two neighbouring turn columns admit a two-cell piece with
  no cell between to block it, so a row without its own `turn=0` survives;
  with no border `turn=0` that takes `turn=0` on at least c2, c4, c6, and
  rows alike. T = 3 then needs at least 4 lines with two givens (instant
  check on the master).
- **B = 2, T = 3, at most 4 lines with two** (`forcedbox-t3d4-7x7.jsonl`):
  none, proven (57 rounds, 0.3 s). Relaxed (more per line, or no shape
  conditions) the only finds are 3-row networks in rows 3 to 5.
- **B = 3, T = 3, at most 4 lines with two** (`box3-7x7.jsonl`): all 17,
  one per symmetry class: 1 at 15 givens, 4 at 16, 12 at 17. The 15:
  `r2:turn r2:straight r3:straight r3:branch r4:turn r4:straight r5:branch
  r6:turn r6:straight r7:branch c2:turn c3:branch c4:turn c5:cross c6:turn`,
  edge rows 1, 5, 7 and edge columns 1, 5, 7. In the sorter, re-checked on
  CP-SAT with links read back.

- **Sharper: count boxes, not lines.** `--max-boxes K` (with
  `--forced-box --box-lines 0`): at most K boxes (top, bottom, left, right),
  top above bottom and left of right, where each edge line holds a piece
  inside the box. Checked against a scratch reader on 4,000 random sets.
  A line count misses that the top row's piece must fit between the left
  and right columns, and so on. Chris's two hand-solved puzzles allow 18
  and 47 boxes.
- **One box, T = 3, at most 4 lines with two** (`boxes1-7x7.jsonl`): all 6,
  each 17 givens, each a 4-row strip (rows 4 to 7 or 3 to 6) across all
  seven columns; none below 17. **At most 3 boxes** (`boxes3-7x7.jsonl`):
  27, 8 at 15 givens, 2 at 16, 11 at 17, 6 at 18. All in the sorter with
  each card's box count and edge lines, and a sort by fewest boxes.

- **"So boring":** the one-box finds are thin strips. `--min-box M` makes the
  givens rule out every box smaller than M by M. One box at least 6x6 (or
  the full board), or at most 3 boxes at least 5x5: none under T = 3 with up
  to 4 lines with two, nor with T = 4, up to 7 lines with two, or up to 3
  givens a line (each proven in 2 to 71 s). The only find: T = 5 (13
  givens), and it rules rows out with `turn=0` on all of rows 2 to 6 again;
  its box is rows 1 to 7 by columns 2 to 7. A big forced box seems to need
  turn-free lines in one direction.

- **Back to turn-free rows** (Chris: "go back to all 5 turn 0s in a 7x7"):
  `--turn-free-rows --max-zeros 2 --max-doubles 7 --forced-box --box-lines 0
  --max-boxes 1 --all`, cross, branch, asymmetric, at least 4 columns
  (`tfr-box1-7x7.jsonl`, 58 s): all 1,282, 6 at 13 givens, 334 at 14, 192
  at 15, 517 at 16, 166 at 17, 36 at 18, 31 at 19. Answers span 4 to 7
  columns (148, 497, 358, 279). Chris's other ask, a column's two givens
  with turn and a row's with branch not turn (`--double-style`), found none
  on 8x8 (one box at least 6x6, T = 4 or 5) or on 7x7 (up to 3 boxes, T = 3).

## What still has grids

- Anti-parity on **straight and branch only** (turn and cross left free):
  `per_kind.py` found a 6x6 grid.
- Anti-parity on the **inner pairs only** (indices 2 to 5): not run.
- **Same parity** (the first reading): grids at once; a network symmetric in
  the main diagonal meets it trivially, so a hunt for it should exclude
  those (`self_mirror` in each record flags one).
