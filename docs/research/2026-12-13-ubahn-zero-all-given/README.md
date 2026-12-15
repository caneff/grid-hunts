# U-Bahn, only 0 givens, every 0 given (2026-12-13)

**Question (Chris, 2026-12-13).** Another only-0s U-Bahn hunt on 8x8, with
the interesting filter kept, plus a new rule: **all 0s are given**, so a
number not shown is not 0. Engine: clingo ("make sure we are using clingo
too").

Under the rule a network N is a puzzle exactly when no other network has the
same zero pattern (which of the 64 piece numbers, 4 kinds by 16 lines, are
0). The givens are N's zero set, so fewest givens means fewest 0s.

**Filter (Chris's pick, 2026-12-13: items 1 to 5).** Asymmetric shape
(`--asymmetric`), every piece kind in the answer (`--all-kinds`), no border
turn 0 (`--no-lame`; under the rule that means every border line is used),
at most 2 of a line's four numbers 0 (`--max-zeros 2`), no blank strip.
Dropped from the last hunt: `--max-doubles`, `--cross-branch`,
`--min-cols`, `--row-turns`/`--col-turns`/`--max-col-turns`,
`--forced-box`/`--max-boxes`, `--min-turns`.

## Method

`zero_all.py` over `zero_all.lp`, whose network rules are
`finders/ubahn/hybrid_clingo.lp`'s word for word. CEGAR on two clingo
controls:

- the master proposes N under the filter with at most K zeros, K rising;
- the checker finds the network M nearest N (fewest edges differ, best in
  `--nearest-seconds`) with N's zero pattern;
- a second M bars the pattern in its 8 images, and a **local cut**: every
  N' with N's arms on the cells N and M differ on, and each kind the swap
  adds to or takes from a line present elsewhere on that line, swaps to a
  network with N''s 0s. Sound only when the swap cannot disconnect, which
  `swap_keeps_connected` tests (each removed edge's ends joined by M's edges
  at the changed cells, and every such component touching N's track); when
  it fails, only the pattern is cut;
- **one-edge flip rules** in the master, up front: adding an edge between two
  track cells, or removing an edge of a unit square whose four edges are on
  with both ends keeping two arms, always leaves a network; if the flip keeps
  every line's set of kinds, N is no puzzle.

Chris, 2026-12-13, "can we be smarter": the first version cut one zero
pattern per round and grew about 10 times a K on 6x6 (none at 7 in 3 s,
timed out at 8 after 4 minutes). On 8x8 (filter on, K = 20) clingo's first M
changes about 40 of 64 cells; the nearest M changes 2 cells (one edge) in
24 of 25 candidates and 3 in the last, about 0.01 s each. That is what the
flip rules and local cuts use.

## Results (8x8, filter items 1 to 5)

`runs/8x8-descend.jsonl`: `zero_all.py --n 8 --descend --to 32 --all-kinds
--asymmetric --no-lame --max-zeros 2 --minutes 120`.

- **One puzzle with 27 zeros**, found at 881 s (K = 32, 12,938 rounds). Its
  givens and Penpa+ link are in `links.txt`.
- **K = 26 is open.** The search ran there from 900 s to the 7,200 s limit,
  27,000 more rounds, and neither found a 26-zero puzzle nor proved none
  exists. So the fewest zeros under this filter is somewhere from 7
  (`timing-8x8.jsonl` proves none at K ≤ 6) to 27.
- **Nearest second networks are small.** Over the 40,160 rounds the nearest
  M with the same pattern changed 2 cells 13,598 times, 3 cells 15,064, 4
  cells 9,974, 5 cells 1,191 and 6 or more 330. The run added 24,408 local
  cuts in 40,292 rounds; each cut still bars only the networks that match N
  at the changed cells, so the master keeps proposing near neighbours of
  networks already refuted.
- **Second engine.** `verify_links.py` checks the found network
  (`network.why_not_network`), that its givens are exactly its zeros, and its
  uniqueness on PySAT/CaDiCaL: every given assumed 0, every other piece count
  assumed at least 1, the found network barred, and the second solve
  unsatisfiable. The link is read back (`links.read_back`). Passed.

## Null-Bahn #0

Chris picked the 27-zero puzzle (2026-12-13) as Null-bahn #2, renamed **Null-Bahn #0** the same day:

- Now the 19-zero puzzle from the cluster climb (Chris, 2026-12-13), its
  record in `null-bahn-0.jsonl`; the 27 was Null-Bahn #0 before it.
- Penpa+ short link (Chris, 2026-12-13): https://tinyurl.com/5yrv4vf8 redirects
  to the 27-zero link titled Null-bahn #2; the current link has no short link
  yet.
- Penpa+: `null-bahn-0-penpa.txt`, minted by `verify_links.py --title
  "Null-Bahn #0" --author ChinStrap` (the same checks as `links.txt`).
- SudokuPad: sudokupad-art `puzzles/null_bahn_0/` (v4; v1 to v3 the 27), Null-bahn #1's look
  for an 8x8 grid with no blank strip.

## Null-Bahn #00

Chris picked E (2026-12-14), the 16-zero puzzle the near-13 search found
(`zero_all.py --near runs/8x8-13.jsonl --radius 8`): the 13's zeros plus
c4:straight, c6:branch and r2:turn. Unique on PySAT and CP-SAT.

- Record: `null-bahn-00.jsonl`.
- Penpa+: `null-bahn-00-penpa.txt`, minted by `verify_links.py --title
  "Null-Bahn #00" --author ChinStrap`.
- Penpa+ short link: https://tinyurl.com/23w3onhl (made 2026-12-14; its
  redirect checked equal to the link in `null-bahn-00-penpa.txt`).
- SudokuPad: sudokupad-art `puzzles/null_bahn_00/` (v1, Null-Bahn #0's look),
  short link https://sudokupad.app/xciikgcfdd?setting-nogrid=true

## Why the full search missed 24s (2026-12-13)

`zero_all.py --near LOG --radius D` searches only the networks within D edges
of a known puzzle. Radius 4 around Null-Bahn #0 (27 zeros) gave 27 puzzles
with 24 to 26 zeros in 6 s (`runs/8x8-near4-r4.jsonl`, all passing
`verify_links.py`), where the two full runs found none at K = 26 in 3.5 hours.

- **Not a bad cut.** `--witness` checks each minute that the master still
  allows every known puzzle not yet found. A 20-minute full run at K = 26
  with the 27 as witnesses (`runs/8x8-witness.jsonl`, 11,621 rounds) never
  lost one; barring a witness's pattern by hand makes the check fail, so it
  can.
- **Search order.** Puzzles are rare and bunched: near one, most small edits
  keep the network pinned down by its 0s. The master's proposals follow
  clingo's own search, which wanders the large regions with no puzzle in them.
- **Lessons.** Finding and proving are separate jobs: climb from cluster to
  cluster to find low counts (`climb.py`), and run the global search only to
  prove, with `--witness`. Necessary conditions in the master (flip rules)
  steer it toward networks with no obvious second network, which is where
  puzzles are. A short neighbourhood test would have shown the bunching
  before two 2-hour runs.
- **Climb result.** `climb.py` from the 24s (`runs/8x8-climb.jsonl`, 20
  minutes) went 23, 22, 21, 20, 19: one puzzle at each, every one passing
  `verify_links.py`. Around the 19 there is none with 18 within 6 edges
  (proved in that ball); radius 8 timed out at 10 minutes. Best found: **19**.
- **Extended climb.** `runs/8x8-climb2.jsonl`: radius 8, 10 and 12 around
  the 19, 30 minutes each, all timed out with no 18 (5,244, 2,685 and 1,034
  rounds). Rounds per ball fall as the radius grows, so wider balls approach
  the full search's cost; an 18 is neither found nor ruled out.
- **Other 19s near Null-Bahn #0** (`runs/8x8-near19-r{5,6,8,10}.jsonl`,
  `--from 19 --to 19`, 30 minutes a radius): three more 19s, all passing
  `verify_links.py`. Within 6 edges there is exactly one (radius 5 and 6
  both finished): 2 cells differ, and the zero r5 straight becomes r5 cross.
  Radius 8 timed out after two more, 9 and 10 cells different, each
  trading the zeros r5 turn and c6 (or c5) straight for c1 branch and r1
  branch. Radius 10 timed out with none new.
- **Floor.** Proven only that 6 or fewer zeros is impossible (the first
  ascending run); that is where the run stopped, not a likely minimum.

## Zero-pattern search (2026-12-14)

**Best found: 14 zeros**, six of them; every puzzle the search found is
unique on PySAT and on the finder's CP-SAT model (`cpsat_check.py`).

`pattern_search.py` edits the zero set instead of the network: a puzzle is
its zero set, and the 19s near Null-Bahn #0 move only 1 or 2 zeros. One
check asks whether exactly one network has exactly these zeros (a PySAT
solve, a bar, a second solve) and takes about 1 ms, against about 0.3 s a
round for the edge-radius searches. Moves: down (drop d+1 zeros, add d) and
plateau (drop p, add p); every plateau puzzle found is queued; patterns are
deduplicated under the 8 board symmetries.

- **One-swap trial** (from Null-Bahn #0, A, B and C): 19, 18, 17, 16, 15 in
  7 s and 12,353 checks, then no one-swap move from the 15.
- **Two-swap run** (`runs/8x8-patterns.jsonl`, `--down-swap 2
  --plateau-swap 2`, 90 minutes): 14 at 805 s, then five more 14s on the
  plateau and no 13 in 956,536 checks (701,840 with no network, 254,686 with
  more than one).
- **What it cannot do.** A dead end proves nothing about lower counts; only
  the cut search proves a floor, which stays at 7. It also reaches only zero
  sets near ones it has found.

**Lesson.** When the puzzle is a clue set, search the clue sets. The
network-space search spent its rounds on networks whose zero sets were
already ruled out; one SAT call per zero set answers the scoring question
directly.

**Sampling** (`sample.py`, measured 15 s each): random networks with exactly
K zeros (8 random edges forced a draw, since phases alone repeat the same
network) gave 6,643 distinct zero sets at K = 14 and 5,769 at K = 22, none
unique; random zero sets of size 16 gave 275,000 checks, 99.7% with no
network, none unique. Puzzles are rarer than 1 in 6,000 random networks even
at 22 zeros. The 10-minute measurement at K = 14
(`runs/8x8-sample-{network,pattern}-k14.jsonl`): random networks gave 76,165
distinct zero sets, all with more than one network; random zero sets gave
4,598,466 in 180 s (99.81% no network, 0.19% more than one) before the job
hit its 4 GB cap (the pattern mode kept every set to catch repeats; fixed),
none unique. Against six 14s from the pattern search in 13 minutes, random
sampling is the wrong tool here.

**Faster search** (`pattern_fast.py`, Chris: "do all those speedups"): zero
sets as 64-bit masks, the filter applied while moves are built, no symmetry
dedupe of down moves, a memory of shrunk no-network cores, and shards over
the seeds. Two minutes of two-swap down moves from a 14: 165,630 candidates
with the core memory (303 cores skipped 118,872, 99.7% of the no-network
ones) and 166,577 without, against about 177 a second in the old run. So
the masks gave the 8x; the core memory saves nothing, because the time goes
to candidates with more than one network (two solves each). Three-swap down
moves (drop 4, add 3) from the six 14s run on 4 shards for up to 8 hours
(`runs/8x8-fast3-s*.jsonl`).

**Sorter page.** `sorter_data.py` builds the puzzle list for the sorter
artifact (every found puzzle, deduplicated by zero set, PySAT-checked, with
its Penpa+ link); the page itself is a private artifact.

## Far hunts (2026-12-14)

**25 puzzles with 21 to 27 zeros, all far from the known ones**; every one
is unique on PySAT (`verify_links.py`) and on CP-SAT (`cpsat_check.py`).

Chris asked for "radically different higher clue count ones (not just
slight edits to the found ones)". `zero_all.py --far LOG... --far-cells 20`
bars every network within 20 cells of a known puzzle, in all 8 images, and
adds each new find to that set. Five workers, each with its own
`--clingo-seed` and one zero count (26, 28, 30, 32, 34), ran for 120 minutes
(`runs/8x8-far20-rand{1..5}.jsonl`). The count is a start: a CEGAR find can
land below it. Finds: rand1 one (26), rand2 one (24), rand3 two (23, 27),
rand4 21 (21 to 26), rand5 none. An earlier 8-minute pair
(`runs/8x8-far20-k26.jsonl`, `k32`) found none.

**How different.** On piece kind per cell (empty, turn, straight, branch,
cross; the best of the 8 images), each find is 35 to 48 cells from the 13
and 38 to 47 from Null-Bahn #0. Between finds the nearest pair is 15 cells;
most are 20 to 36. The workers did not share finds, so two of them could
land near each other; only rand4's own finds kept apart from one another.

## Near the 13 (2026-12-14)

Chris: "i really like a lot of this 13 can you find ones that are nearby".
`zero_all.py --near runs/8x8-13.jsonl --radius R`, 120 minutes a worker.

- Starting at 13 zeros (`runs/8x8-near13-k13-r{8,12}.jsonl`, stopped at 75
  minutes): nothing; the search stays at 13 until it is ruled out.
- Starting at 15 and 16 (`runs/8x8-near13-r{8,12}-k{15,16}.jsonl`): radius 8
  found 12 distinct puzzles (three 14s, two 15s, seven 16s, every one unique
  on PySAT and CP-SAT); radius 12 found none.
- Zero-swap moves from the 13 (`runs/8x8-near13-patterns.jsonl`): exhausted
  after 78,018 checks, so no 12 is one swap from the 13 and no other 13 two.

## Crosses on few lines (2026-12-14)

Chris liked deductions where crosses are limited to a few rows. `zero_all.py
--cross-rows R [--cross-cols C]`: crosses on at most R rows (C columns), up to
26 zeros, 120 minutes a worker. R = 3 and R = 2 alone found nothing; R = 3
with C = 3 found a 25 and a 24 (`runs/8x8-cr3cc3.jsonl`), both unique on
PySAT and CP-SAT. Two finds in six worker-hours: a poor lever.

## Clash cascades and squeezed runs (2026-12-14)

Chris liked how columns 5 and 7 of the 13 work: r8c5 is blank from its row
and column zeros alone, and blanks (or cross-straights) run up from there.

- **Squeezed cell**: its row and column zeros rule out turn and branch, so it
  is a straight, a cross or blank, with both arms along a line or neither. On
  the border it has none, and so does each squeezed cell inward from it.
- `--cascade L`: a clash cell (row and column zeros cover all four kinds) on
  a line with turn 0 and straight 0, then L lines across it with branch 0.
  `--squeeze L --squeeze-lines M`: at least M lines with a squeezed run of at
  least L cells from a border. Both checked on the 13 alone (radius 0):
  cascade 3 and 3 runs of 4 pass; cascade 4, 4 runs of 4 and a run of 5 fail.
- Of the 84 puzzles known before, only the 13's family had a cascade.
- Cascade runs, 120 minutes each: cascade 3 (up to 18 zeros) 2 finds, cascade
  3 at least 14 cells from the 13's family (up to 20) 19, cascade 4 (up to
  22) 73, lowest 17. Every find unique on PySAT and CP-SAT. A condition the
  answer must meet narrows the master, and these finds come at a minute or
  two each, against an hour for the unconditioned far hunts.
- Squeezed-run runs, 120 minutes each, at least 14 cells from the 13's
  family: 4 runs of 3 (up to 19 zeros) 74 finds, lowest 15 and a 16; 3 runs
  of 4 (up to 19) 17, lowest 17; 2 runs of 4 (up to 17) none. Every find
  unique on PySAT and CP-SAT.

## Finding a solving hint (2026-12-14)

To find the next easy step from a solver's marks, probe on the SAT model
with the solver's marks held fixed, and rank each contradiction by the
number of clues in its shrunk core (only clues count; the marks are not
re-derived). Probe whole cells, empty and not empty, and not only single
edges: an edge-only probe misses the overlap step Chris named. A piece that
must sit on a line, such as the straight or branch a clue needs, spans its
cell and the neighbours it reaches, so a cell that every placement covers is
not empty. On Null-Bahn #0 the edge-only probe's best reason took 10 clues;
the cell probe found a 1-clue overlap step. The probe holds a solve state, so
it stays in the git-ignored `.scratch/`.

## Later

Ideas for a faster search, parked by Chris (2026-12-13) while Null-Bahn #0 is
built. The run with the non-bridge flip rule and moved local cuts
(`runs/8x8-descend-v2.jsonl`) shows what is left: its second networks change
3 cells (73%) or 4 (24%), and 95% of local cuts fail `swap_keeps_connected`.
That run (`--to 26`, 120 minutes) timed out at K = 26 with none found and no
proof: 37,123 rounds against the first run's 27,000 there, 186 a minute over
its last ten minutes, so K = 26 stays open.

1. **Pair flip rule.** Remove a non-bridge edge and add a nearby edge between
   two track cells, every line keeping its piece kinds: a master rule like the
   one-edge flips, covering the 3- and 4-cell second networks.
2. **Symmetry breaking in the master.** A puzzle stays one under the board's 8
   symmetries; a tie-allowing order (top-half zeros at least bottom-half, and
   so on) lets the master propose one orientation, up to 8x fewer rounds.
3. **Connectivity carried in the local cut.** When a swap reroutes outside the
   changed cells, add a reachability condition to the cut instead of dropping it.
4. **Raise the lower bound from below.** An ascending run with the new rules,
   to narrow 7 to 27 even if K = 26 does not close.
5. **Multi-threaded clingo** (`--parallel-mode`), within the machine-load rules.
6. **Domain heuristics** toward few zeros, to find a 26 sooner if one exists
   (proves nothing).

## Preflight

1. **Known bounds.** None carry over: the earlier zero hunts (`../2026-12-05-ubahn-parity-mirror/`)
   chose a subset of 0s with no negative rule; here the givens are forced
   and the hidden numbers carry "not 0".
2. **Corpus.** None reasoned from; the 6x6 and 8x8 measurements above come
   from this script with the flags named.
3. **Orbit vs space.** The master ranges over all networks under the filter;
   each found puzzle bars its pattern's 8 images, so the list is one per
   symmetry class.
4. **Lesson contradicted.** "Cuts only pay when each kills a family": the
   pattern cut kills one pattern; the local cut and flip rules are the
   family cuts.
5. **Artefact control.** `brute_check.py N [flags]` lists every network of
   an N x N board, groups by zero pattern, and checks `zero_all.py` lists
   the same classes with every cut, with `--no-flips`, with `--no-local`,
   and with both off; the switches drop the rules from the program, so the
   control does change the model.
6. **Oracle.** A K whose master has no answer is a proof that the list up to
   K is complete; no bound is read off a sample.
7. **Cheap necessary conditions.** The one-edge flip rules.

## Decision log

| When | Decision | Rests on | Cost |
|-|-|-|-|
| 2026-12-13 | Givens are N's whole zero set; hidden numbers are not 0 | Chris's rule | - |
| 2026-12-13 | Filter items 1 to 5 | Chris's pick | - |
| 2026-12-13 | clingo for master and checker | Chris | - |
| 2026-12-13 | Nearest-M local cuts and one-edge flip rules | 8x8 nearest-M measurement above | - |
| 2026-12-13 | Descend from K = 32 instead of ascending | Chris: K is far above 7; ascending took 15 s at K = 6 and over 180 s at 7 | 120 min, K = 26 left open |
| 2026-12-13 | Link rule text: "Every 0 is given. Empty clues are never 0." | Chris's wording | - |
| 2026-12-13 | The 27-zero puzzle is Null-bahn #2; faster-search ideas parked under Later | Chris | - |
| 2026-12-13 | Rule line opens "Negative Constraint on 0s:" (Penpa+ links; Null-bahn #2 SudokuPad v2) | Chris | - |
| 2026-12-13 | Renamed Null-Bahn #0 (Penpa+ title; SudokuPad v3 in `puzzles/null_bahn_0/`) | Chris | - |
| 2026-12-13 | Null-Bahn #0 is the 19-zero puzzle (Penpa+ reminted; SudokuPad v4) | Chris | - |
| 2026-12-14 | Search zero patterns, not networks | Chris ("y"); 1 ms a check | 90 min, best 14 |
| 2026-12-14 | Sample at lower counts: random networks with exactly K zeros, measured before a long run | Chris ("y") | - |
| 2026-12-14 | Sorter artifact for every found puzzle, as for the 7x7 zero-clue hunt | Chris | - |
| 2026-12-14 | Three-swap down search on 4 workers, 8 hours | Chris ("do all those speedups") | 4 cores |
| 2026-12-14 | Far hunts: `--far` 20 cells, 5 seeded clingo workers, 120 min | Chris ("radically different higher clue count ones") | 5 cores, 25 finds |
| 2026-12-14 | E is Null-Bahn #00 (Penpa+ and SudokuPad v1) | Chris | - |

## Shape families (2026-12-14)

Chris asked for the 274 sorter puzzles grouped by how their answers look.
`families.py` sets the distance between two answers to 1 minus the Jaccard overlap of their
edges, taking the best of the 8 board images, and runs average-linkage clustering on it.
`looks.py` makes the input and also gives a "dense mesh" score.
That score ranks the 13 183rd and Null-Bahn #00 244th, both of which Chris likes, so it is not his taste and is not used.

The cut at 8 and the cut at 14 agree on five families. Medoids are sorter ids.

| Family | Size | Zeros | Medoid | Shape |
|---|---|---|---|---|
| Empty corner | 100 | 13–26 | 22-4 | a 4x4 or larger blank block, a dense ladder along two sides; holds the 13 and Null-Bahn #00 |
| Dense mesh | 83 | 14–24 | 19-25 | about 54 cells used, a band of crosses through the middle, small holes |
| Twin pockets | 41 | 18–27 | 25-4 | two blank pockets with a cross column between them; holds Null-Bahn #0; tight (spread 0.11) |
| Clash-cascade ring | 14 | 18–20 | 19-1 | a ring around a central hole, all from the cascade hunt |
| Split corners | 13 | 18–25 | 21-10 | two blank areas on one side with a cross spine down the other |

The other 23 are small Far-hunt groups of 2 to 9.

Clustering by zero set (`zfam.py`, Chris's suggestion) uses the distance 1 minus the Jaccard overlap of the zero sets, taking the best of the 8 images, with average linkage and 8 clusters.
It mostly finds the same families:

- 118 puzzles, 13 to 22 zeros, holding the 13 and Null-Bahn #00: a block of rows with turn 0 and straight 0, and columns with branch 0 or cross 0. 95 of them are shape family "empty corner".
- 72 puzzles, 15 to 19 zeros: turn 0 on most columns and branch 0 on most rows. 68 are "dense mesh".
- 51 puzzles, 15 to 27 zeros, holding Null-Bahn #0: turn-and-straight pairs on middle columns and rows. 41 are "twin pockets".
- 14 puzzles, 18 to 20 zeros: the ring.
- 14 puzzles, 21 to 26 zeros: mixed straight zeros.
- The rest are 1 or 2 each.

## Cascade-free hunt (2026-12-14)

Chris is already publishing a cascade puzzle and wants new families.
There are two new bans:

- `--no-clash` allows no cell whose row and column zeros rule out all four kinds.
- `--ban-run L` allows no run of L squeezed cells from a border.

Of the 274, only 11 pass both with L = 2.
A test with a centre radius of 0 on the 13 checked the bans: `--no-clash` and `--ban-run 4` give none, and `--ban-run 5` gives the 13.

The first five workers (`--no-clash --ban-run 2 --far-cells 20`, at zero counts 20 to 32) were stopped after 3 minutes with no finds, to add the cap below.

**Zero-share cap.** Chris wants "more types of 0 layout patterns", so `--zero-share P` was added.
An answer may share at most P% of its zeros with each puzzle in the `--far` logs, in all 8 images, and with each puzzle found since.
The border lines' cross 0s are true of every network, so they are left out on both sides (Chris: "edge crosses being 0 are always true don't penalize for that").

Among the 274, a puzzle's nearest neighbour holds at least 60% of its other zeros, with a median of 89%.

A test with a centre radius of 0 checked the cap:

- The 13 against itself: a cap of 100 finds it, and a cap of 99 does not.
- The 13 against Null-Bahn #0: they share 44.4%. A cap of 45 finds it, and a cap of 44 does not.

Five workers ran with `--no-clash --ban-run 2 --far-cells 20` for 120 minutes, each with a different zero count and cap (`runs/8x8-zs{P}-k{K}.jsonl`):

- `--zero-share 50` at zero counts 20, 24 and 28.
- `--zero-share 60` at zero counts 26 and 32.

**Result: 25 puzzles** (ten with 24 zeros, fifteen with 26), every one unique on PySAT (`verify_links.py`) and CP-SAT (`cpsat_check.py`).

By hunt:

- zs50-k24: 5.
- zs50-k28: 5. It was killed by `job-run`'s outer timeout while in a long solve; its last line is from minute 98.
- zs60-k26: 15.
- zs50-k20 and zs60-k32: none.

The cascade bans stayed on (Chris: "if this isnt fruitful drop the cascade ban"; it was fruitful).

Zero overlap is the Jaccard overlap of the zero sets, border cross 0s included:

- Each new find against its nearest old puzzle: 0.45 to 0.55.
- Each new find against its nearest other new find: median 0.52.
- Among the old puzzles, each against its nearest neighbour: median 0.83.

Clustering the 299 by zero set into 10 clusters puts 22 of the 25 outside the four old zero families. They form new small groups of 7, 6, 5, 4, 4 and 1, mixed with only a few old puzzles.

By shape the picture is weaker: 13 join "dense mesh" and 8 join "empty corner", but those two families are loose (spread 0.36 to 0.40).

The sorter page now lists 299 puzzles.
