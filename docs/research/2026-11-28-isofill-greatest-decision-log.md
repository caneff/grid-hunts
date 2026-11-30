# Isofill + greatest lines: decision log

Chris's question (2026-11-28): a 10x10 isofill (digits 0-9, ten connected
regions of ten cells, one digit each) with greatest lines (on each line
exactly one cell is greater than the sum of any two other cells on it). His
drawn board, `finders/isofill_greatest/fixtures/drawn_10x10.json`, has four
staircase lines in the lower left. Which further greatest lines make the
board unique?

Rule sources: isofill is Marty Sears' *Homogeneous*
(sudokumaker-custom-constraints `examples/isofill/README.md`); the greatest
line is Dorlir's (`docs/research/2026-11-23-greatest-line-lmd-puzzles.md`
there).

## Rulings

- A T drawn off a line is more cells of that line: the rule reads the set of
  cells only. New lines go on cells no line uses; any connected shape of
  three or more cells. (Chris, 2026-11-28.)
- L1's greatest cell is r10c7; its value (8 or 9) is not forced. L2's is
  r10c6. (Chris, 2026-11-28.) L1 to L4 are the 16-, 13-, 8- and 3-cell
  lines.
- New lines may share an end with another line (Chris, 2026-11-28, "i would
  be ok if some new lines shared an end with one of the others"). Read as:
  a new line may end on an end cell of a drawn line (`board.ends`, from drawn
  order, T spurs included). New lines may also share an end with each other
  (Chris, 2026-11-29, "y"): `Cover`'s `--overlap ends`, a cell that is an
  end of both, at most two lines on it. On the drawn board only r3c1, r5c4, r9c8 and r10c7 touch a free cell.
- New lines may cross another line, only diagonally, and through no more
  than one other line (Chris, 2026-11-29: "b only diagonal crossing though
  and not through more than one other line"). Read as: a new line may take
  diagonal steps; two lines cross only where they hold the two diagonals of
  one 2x2, sharing no cell; each line is crossed at most once
  (`synth.diagonal_paths`, `Cover(diag=...)`; crossing the same line twice
  also counts as two, which is stricter than the ruling). The drawn base
  lines' diagonal steps are not crossable by any new line: their crossing
  cells are line cells.
- No CP-SAT comparison needed for the SAT engine's speed (Chris,
  2026-11-28); correctness checks compare SAT variants to each other.

## Proven facts (query driver, `forced`, held, complete)

- r10c1 is 0; r9c1, r10c1, r10c2 are each 0 or 1 (L4 is {1, 0, 0}).
- L3's largest digit is 3 or 4.

## What the rules force

- On a line with values v1 > v2 >= v3, v1 > v2 + v3, so v2 + v3 <= 8: at
  most one non-greatest cell is 5 or more. The drawn lines' 40 cells hold at
  least 32 of the 50 cells of 0-4, so at most 18 low cells lie off the lines,
  and a new line of k cells needs k - 2 of them.
- A 6, 7 or 8 that is not its line's greatest sits only beside cells of at
  most 2, 1 or 0 under a 9; two of {6, 7, 8} share a line only as 8+6 with
  at most a 1, 8+7 or 7+6 with a 0.
- Regions touching no line can swap digits. In every sampled grid four
  regions touch no line ({5,6,7,8} or {5,6,7,9}), so each region shape
  carries 95 to 143 digit relabelings the drawn lines allow
  (`labels.relabelings`). In the ten sampled shapes no new line of 3 to 5
  free cells breaks every 6/7/8 swap: those shapes pack 6, 7 and 8 into the
  top right beside only 4s and 5s. A target must put free cells of 0-2 next
  to the high regions (`synth.py`'s contact condition).

## Engines, measured on the drawn board (uniqueness answer, one core)

| Engine | Result | Time |
|-|-|-|
| CP-SAT flow (`model.py`) | no grid | 300 s cap |
| CP-SAT flow + line facts | no grid | 300 s cap |
| CP-SAT counts + lazy cuts, solver rebuilt each round | no grid, 401 rounds, 8,609 cuts | 300 s cap |
| PySAT CaDiCaL, lazy cuts, neighbour and 2x2 clauses | not unique, 14,952 cuts | 104.4 s |
| + span clauses (cells 10+ steps apart differ) | not unique, 13,269 cuts | 41.1 s, 46.9 s |
| + counter encoding of the line | not unique, 15,860 cuts | 58.9 s |
| + distance-from-root connectivity | not unique, 0 cuts | **5.2 s** |
| + distance + counter | not unique, 0 cuts | 7.9 s |

Kept: distance-from-root, span, neighbour and 2x2 clauses. Dropped: the
counter encoding (slower both times). The SAT engine and CP-SAT found the
same grid sets on two 4x4 boards (640 and 89 grids); each SAT variant
matched the plain SAT engine on the 89-grid board.

Abandoned along the way, each for a measured reason: enumerating every grid
(12-163 s a grid, the grids spread over the whole board), a full digit map
on CP-SAT (one cell settled in 8 minutes), and a line search with a free
target (the solver moved the target each round; 38 rounds, no hit, on a
5x5).

## The search (`synth.py`)

Per target, fixed: the pool is the connected free-cell sets of 3-5 cells
that hold on it; the cover picks the fewest pairwise-disjoint pool lines
breaking every known second grid, each grid entering with its relabeling
class; one SAT solve with the target forbidden checks it.

## Runs

Hunt 1 (6 processes, 19 targets, contact-condition draws, pool 3-5 free
cells): no hit. All 19 targets ended "no cover", a proof for that pool and
target: 15 at round 1 (some swap of T's own digits no pool line breaks), one
after 45 rounds, one after 139 (5 lines a round; each round's second grid a
new region shape in the top right).

Screen of those 19 targets, counting the targets whose own digit swaps the
pool can all break: 3 with 3-5 free cells, 4 with shared ends added, 3 with
3-7 cells, 4 with 3-7 and shared ends. Longer lines buy nothing; the target
decides it.

Chris's redraw (`fixtures/drawn_10x10_v2.json`: L1 one row higher, 18 cells,
r5c5 spur; L2 without the r7c4 spur): 2 of 24 contact-condition targets
separable, against 4 of 19 on the drawn board. Its own lines pin more digits
(11-95 relabelings a target, against 47-719) but its pools are smaller. The
swaps left unbreakable are high pairs: (7,8) 9 times, (5,6) 7, (6,8) 7, (6,7)
6, (5,8) 6 in twelve targets.

Kept solver: one SAT solver per target, chosen lines added once behind a
switch literal. On 25 logged rounds of hunt 1 it answered as a fresh solver
did every round, 62.9 s against 313.6 s.

Witness draws (`--witness 5,6,7,8,9`): the draw requires, for each pair of
high digits, a free three-cell set that holds on T and fails once the pair
swaps. Two draws on the drawn board, 14 and 34 s: both separable (pools 143
and 161). Hunt 2 runs on it: below.

Hunt 2 (6 processes, witness draws, shared ends, kept solver, pool 3-5):
no hit in 120 targets. 65 were unseparable at the draw; the other 55 all
ended "no cover" after 1 to 422 rounds (checks 4-5 s mean on the drawn
board, 12-31 s on the redraw).

Why: blind spots. If another grid G agrees with T on every cell some
holding pool line touches, no pool line can tell G from T. `blind_second`
asks for such a G in one SAT solve. It found one for every one of hunt 2's
43 no-cover targets on the drawn board, in 0.4-1.1 s each, against the
6-422 rounds the cover took. The screen now runs before the cover.

Coverage (every free cell in a holding three-cell set): no grid of the
drawn board has it, proven by the SAT engine in 45 s. Not a proof against
new lines: a cell out of sight can still be pinned by the regions.

Sighted draws (`SightedDraw`): draw T, screen it, and require the next T to
differ from each blind G at a cell in sight of a switched-on 3- or 4-cell
set (`add_line` behind a switch). It ends in a target the screen passes, or
proves none exists for sight by those sets.

Sighted draws on the drawn board: 5,400-6,700 draws a process, no pass, no
proof. Targets kept 9-32 of 60 free cells in sight; blind grids differed
over 8-67 cells.

## The three-line base (Chris, 2026-11-29)

Ruling: the starting board is open. What Chris wants kept is the 3-cell
corner line and two longer lines wrapping it, forcing the 3-cell line to
0,0,1, the middle line's largest to 3 or 4, the outer line's largest to 7, 8
or 9; L1 can go. `fixtures/three_lines_10x10.json` is the drawn board
without L1. On it the SAT engine proves all three facts, each in under 2 s.

Screen of 24 targets: pools 167-632 lines, 33-56 of 76 free cells in sight,
blind grids differing in 2-31 cells, every target still blind. The blind
spots: high-region boundaries in rows 1-2, and values trading places on L2
or L3's own cells (no new line can see those).

Sighted mode in synth (`--sighted 3,4`): one draw solver per process; a
grid no pool line tells from a target (blind, or an unbreakable relabeling)
becomes a block, a 3- or 4-cell set that fails on it must be switched on.
Hunt 3 runs it, 4 processes: below.

Staircase bases (32: middle line at band 2 or 3, outer at band 4-6, hooks
on or off; band k is the cells k or k+1 steps from r10c1): every valid one
keeps all three forced facts. None passed the blind-spot screen in 6
targets. Sight is highest with the outer line at band 4 against the middle
(42-61 of 77-79 free cells); a gap costs sight (band 6: 9-36). The
line-cell trades are two cells of one line swapping values: a greatest
line reads only the values on it, so only region connectivity stops a
swap, whatever the base.

Hunt 3 (three-line base, 4 processes) and two band-base hunts: one target
each passed both screens after 49-1,339 draws; 41-142 rounds, no hit, no
"no cover", before a one-hour wrapper limit killed them. Rounds took about
50 s, nearly all in the cover: each counterexample brings about 2,000
relabelings. Fix: clauses entered once per set of killing lines (128k
counterexamples gave 25k clauses), and 10 second grids per round from the
kept check solver, each forbidden as found (sound: the cover makes every
later choice kill it). About 25 s a round for 10 counterexamples. Hunt 6
runs it: 4 processes on the three-line base, 2 on band bases.

Near counterexamples (`--near`: the check solver prefers T's digits) end a
dead target in 1-4 rounds instead of up to 422; the cover moved to one
CaDiCaL solver with an incremental totalizer (matches brute force, 380
instances). Each unkillable counterexample becomes a draw block.

Why targets die (hunt 10, 29 dead targets, 3-5 lines, shared ends): 12 a
high-only zone (5-9 regions trade cells where no low reaches), 10 a swap
between a free cell and a base-line cell that the base line still allows,
5 killing lines that would overlap, 4 mixed lows. 23 of 42 unkillable
counterexamples change 2 cells: a region border moving one cell where
nothing sees it. Lines of 6-7 cells cleared the unkillable counterexample
in 1 of the first 7 dead targets, and that one then needed lines to cross.

Border condition (`--borders high`): in a sighted draw, every border
between two regions of 5-9 has a free cell in sight of a switched-on 3- or
4-cell set. Drawable on the three-line base (first draw 446 s). Hunt 11
runs it.

`--borders all` (every border between two different digits beside a free
cell, base-line cells included) is drawable too: first draw 379 s on the
three-line base. It targets the free/base-line swaps as well. Hunt 12 runs
it (2 processes) beside hunt 11; the band-base hunts stopped.

Spaced base (`fixtures/band_spaced_3_6_10x10.json`: middle line at band 3
with its end hook, outer at band 6 with both hooks; all three facts forced):
no grid meets `--borders all` with 3- and 4-cell sight sets, proven by the
draw solver on its first draw in seconds. The gap's borders cannot all be
seen. Hunt 13 runs it under `--borders high`.

Diagonal lines (`--diagonal 3,4`, the crossing ruling) on hunt 10's 21
dumped targets, each target's known counterexamples only: 3-5-cell
orthogonal lines with shared ends covered 1; adding 3- and 4-cell diagonal
paths covered 12. Pools grew 2.6 times; covers took 4-8 lines, most of them
diagonal; no chosen set broke the crossing rule (each cover checked). The
other 9 kept 1-5 counterexamples no line breaks. Hunt 14 runs it on the
three-line base (`--borders high`, 2 processes with 3- and 4-cell sight
sets, 2 with 3-cell); hunt 11 stopped.

Memory: hunts 12-14 were stopped by the machine running low on memory;
long-lived targets held up to 950k counterexamples each as nested tuples.
`Cover.seen` now keeps 100-byte strings.

Relabelings, faster: in `Cover.add_class` the pool lines carrying one digit
multiset on a counterexample hold or fail together under every relabeling,
so each multiset is tested once. Same clauses as before on 4 dumped targets
(1,200 grids each); 3 to 10 times faster (0.9 to 0.3 s, 4.0 to 0.4 s), the
time nearly flat in pool size. That makes 5-cell diagonal paths affordable:
pools of 1,560-2,727 lines once filtered to lines holding on the target, not
the 19,411 unfiltered. Hunt 16 runs `--diagonal 3,4,5` (hunt 15 stopped).

numpy (Chris, 2026-11-29: "add a numpy dependency to this repo for sure";
now a direct dependency). `labels.relabelings_array` checks every
assignment of the on-line digits at once: the same relabelings in the same
order as the loop it replaced on 169 grids of three bases, 6 times faster
(6.1 to 1.0 s). `Cover.add_class` takes the array and tests each digit
multiset for all relabelings at once: same clauses, 10-20 times faster
than the original (4.1 to 0.2 s with 5-cell diagonals). What is left is
SAT time, in CaDiCaL already: hunt 16's draws with 3- and 4-cell diagonal
sight sets drew nothing in 15 minutes against 18-159 s with 3-cell sight,
so hunt 17 runs all four processes on 3-cell sight.

Near-miss boards (base + the last chosen lines of the 10 targets that ran 5
or more rounds in hunts 12 and 14), solutions counted up to 5,000: 9 reached
the cap; the 70-round, 11-line board has exactly 548. Those 548 differ on
nearly every cell (538 region shapes), and no line on the cells left free
holds on any of them: the 11 lines used the low cells, so nothing is left to
add. Rounds survived are not closeness to uniqueness; finishing near-misses
is dropped.

Hunt 17 (numpy, 5-cell diagonals, 3-cell sight): rounds 0.8 s adding, 12.3
s choosing, 6.1 s checking (hunt 14: 8.6, 6.2, 20.0); targets ended "no
cover" after 2-3 rounds, 8 of 9.

Library (`--library`): second grids shared by every process on one board in
a JSONL file, read at each new target, appended with each batch; library
grids enter the cover without their relabelings. Seeded with the 1,495
grids of every dump (1,223 valid on the three-line base). Hunt 18 runs it.

## Precomputation and the joint search (2026-11-29)

Cell domains (`domains.py`): on the three-line base, 192 of the 1,000
(cell, digit) pairs are impossible, all proven, 87 s on one core. As unit
clauses (`SatIsofill(domains=...)`) they cut 10 grids per board from a
median 22.7 s to 17.8 s (12 boards of hunts 14 and 18, total 338 to 286 s).

The joint search (`joint.py`): target and lines on one SAT model; each
second grid adds "some chosen line fails on G", which holds for every
target, so no work is thrown away. On empty boards: 5x5 unique after 17
rounds (6 lines), 6x6 after 23 rounds (11 three-cell lines), 6x6 with 3- and
4-cell lines after 135 rounds; each hit re-checked unique on a fresh solver.
Every relabeling of each second grid as its own clause took 11 GB by round
78 on the 6x6 with 2,087 lines (515k clauses of up to ~2,000 literals); added
only as the check finds them, the 135-round run held ~1,300 clauses. The
10x10 run (four processes, 5 GB address-space cap each, library of 1,825
grids, domains) replaces hunt 18.

## Connectivity: what it costs, and existing propagators (2026-11-29)

Bound (`bound_conn.py` in the session scratchpad): 10 grids per board on
boards from hunts 14 and 18, domains on, with the distance encoding 5-34 s,
with no connectivity at all (regions may split) 0.3-1.5 s in the first 7
boards. Connectivity is most of the solver's work; a native propagator
could save up to that gap.

The repo's own Python propagator (U-Bahn, `pysat.engines.Propagator`) lost
to lazy cuts 2-3 times over: CaDiCaL called back into Python ~250k times a
run (`docs/research/2026-10-10-u-bahn-optimization-queue.md`). Native ones
found (web search, 2026-11-29):

- cspuz_core (semiexp, Rust, PyO3 Python binding built with `pip install .`
  from https://github.com/semiexp/cspuz_core): a CSP solver for pencil
  puzzles with native connectivity constraints (`active_vertices_connected`,
  `division_connected`, via the cspuz wrapper,
  https://github.com/semiexp/cspuz). Built for puzzles like this one;
  incremental use with assumptions not checked yet. Cargo 1.97 is on the box.
- csugar (same author, C++): Sugar reimplementation with graph connectivity
  as a native constraint.
- MonoSAT (https://github.com/sambayless/monosat): SAT modulo graph
  reachability with a Python library; built with CMake, zlib and GMP, tested
  on Ubuntu 14.04/16.04; CMake is not on the box.
- CaDiCaL's IPASIR-UP (`ExternalPropagator` in `src/cadical.hpp`): the hook
  a custom C++ propagator would use; published examples (Hcup for
  Hamiltonian cycles, ZykovColor) are other constraints, not region
  connectivity.

### cspuz_core, measured (2026-11-29)

Same boards as the bound above (the base plus a round's chosen lines, 10
grids each, the earlier ones forbidden, precomputed domains), cspuz_core
built from source (commit as cloned 2026-11-29), `division_connected`,
greatest lines as `g[i] -> x[p] > x[a] + x[b]` with one `g` true per line,
a fresh solve per grid (the Python binding is one-shot).

| board | ours, distance encoding | cspuz_core, Glucose |
|-|-|-|
| 0 | 9.6 s | 65.6 s |
| 1 | 14.2 s | 166.8 s |
| 2 | 14.2 s | 71.2 s |
| 3 | 9.2 s | 165.5 s |
| 4 | 5.0 s | 79.4 s |

5 to 18 times slower; the 600 s cap stopped it after 5 boards. One fresh
grid on board 0 took 7.9 s, near our 9.6 s for all 10, so the incremental
Rust API (`IntegratedSolver::add_constraint`/`solve`, `answer_iter`; no
assumptions) cannot close the gap. The CaDiCaL backend cannot run this
model: in `cspuz_core/src/sat.rs` `add_graph_division` and
`add_order_encoding_linear` are `todo!()` for `SAT::CaDiCaL`, so the native
connectivity propagator exists only on Glucose. Dropped.

### Connectivity already in this repo (2026-11-29)

The survey above missed the repo's own: `finders/ubahn/hybrid_sat.py`
has a connectivity propagator on IPASIR-UP, in Python, through PySAT's
`Cadical195.connect_propagator` (`_Watcher`: flood fill over the edges not
turned off, a refusal clause naming the edges leaving the reached cells),
and lazy cuts on full grids (`sat_model.cut_clauses`). On the U-Bahn
hybrid, 8x8 and 10x10, the lazy cuts beat CP-SAT by 8.4 and 11.2 times at
the median and the propagator by 3.9 and 5.7 times
(`docs/research/2026-10-10-u-bahn-optimization-queue.md`, #786). On
connected counting shaded, lazy cuts lost to a flow encoding (2073 cuts in
120 s, no shape, against 77 s; `docs/agents/grid-finder-lessons.md`).
Neither has been tried on isofill, whose ten regions are ten colour
classes of cells, not one network of edges.

Which finders could use one general propagator ("for each colour, the
cells of that colour are connected", on any graph): isofill (ten colours),
U-Bahn (one colour, edges as vertices), counting shaded (one colour, but
on CP-SAT, which takes no IPASIR-UP propagator, so only after a port to
PySAT). No other finder encodes connectivity.

### Repo search, late (2026-11-29)

The isofill tools were built without first searching the repo. What it
already held:

- `finders/hunt/` (`driver.run`, `protocol.py`, `hunt_files.py`): the
  shared hunt driver `finders/AGENTS.md` says a new finder starts from:
  output directory, dedupe, resume after a kill, inline verification,
  the load gate, locked torn-line-safe JSONL logs (what `synth.Library`
  re-does). Halver, doppelganger_rank, ubahn and qqrr's `tie_finder` are on
  it; isofill is not.
- `finders/hunt/target_loop.py` (#130): the target-grid loop (sample a
  target, add one step that holds on it and fails on the second solution,
  until unique), the greedy form of `synth.py`'s fixed-target search.
- `finders/counting_shaded/joint.py`: the grid and the shape solved
  together in one model, the idea of `joint.py`, on CP-SAT.
- `finders/ubahn/hybrid_sat.py`: connectivity by lazy cuts and by an
  IPASIR-UP propagator on PySAT CaDiCaL (section above).

## Preflight, answered late (2026-11-29)

`docs/agents/grid-finder-lessons.md` asks for this before the first long
run. It was not answered until eighteen hunts in.

1. Known bounds of the base puzzle: none borrowed. The facts used were
   proven on this board by the solver (§ What the rules force, the
   three-line base forcing, the cell domains).
2. Corpus and its flags: the second-grid library (`library_three.jsonl`,
   `joint10/library.jsonl`) came from check solves under `--near` and
   random phases, so it leans to grids close to the targets drawn; the
   "12 of 21 dead targets rescued by diagonals" figure is about hunt 10's
   targets under its own flags, not about targets in general.
3. Sampler coverage: targets are SAT models under random phases, one per
   round. The base lines are fixed, so no board symmetry applies;
   relabelings are the one symmetry, handled by `labels.py`.
4. Lessons this plan contradicts:
   - "Cuts only pay when the master solve is cheap and each cut kills a
     family; in counting shaded the master could always move the grid to
     dodge the cut; the counter plus local search won." `synth.py` and
     `joint.py` are cut loops with the grid free, and the logs show the
     dodge: most second grids differ from the target by 2 cells, a region
     border moved one cell (§ The three-line base). Not yet shown to
     differ from counting shaded; the counter route is untried here.
   - "Connectivity: prefer an encoding to lazy cuts." Followed (distance
     encoding). U-Bahn is the repo's counter-example (lazy cuts won there).
   - "Verify the whole catalogue with code that shares nothing with the
     finder." Not followed: the small-board hits were re-checked on a fresh
     `SatIsofill`, the same encoding. They need a re-check on `model.py`
     (CP-SAT) or a brute count.
   - "A hot loop in ctypes C is worth ~90x": the hot loop here is the SAT
     solve, already C++; the Python share was measured small.
5. What would make a result an artefact: a hit that holds only because of
   an encoding bug in `SatIsofill` (same model draws and checks). Control:
   the independent re-check in 4.
6. Asked the solver directly: the forcing facts and the cell domains, yes.
7. Cheap necessary conditions: the relabeling argument (every off-line
   region pair must be separated by some line), the high-zone count (at
   most 2 cells of 5-9 per line), the domains.

### Small-board hits, re-checked independently (2026-11-29)

The joint search's three hits (5x5 6 lines, 6x6 11 lines, 6x6 9 lines with
3- and 4-cell lines) re-read by `rules.py` (no violations) and re-proved
`unique` by `model.py`'s CP-SAT model (flow connectivity, no code shared
with `sat_model.py`), its one grid equal to the hit's grid each time.

### A connectivity propagator on PySAT, measured (2026-11-29)

U-Bahn's `_Watcher` (`finders/ubahn/hybrid_sat.py`) adapted to ten digits,
in place of the distance encoding (scratch: `pre/conn_prop.py`,
`conn_bits.py`, `conn_c.py`): on each `propagate`, per digit whose
literals changed, flood the cells not ruled out from each cell set to the
digit; a component short of n cells, or two components holding set cells,
is refused by a clause naming the ruled-out cells around it. Parity: every
4x4 and 5x5 grid counted, 2,808 and 480,720, the same as the distance
encoding, complete, set and bitmask versions both; no lazy cut fired.

Same 12 boards as the bound above, 10 grids each, one core:

| encoding | median | total |
|-|-|-|
| distance | 18.87 s | 304.6 s |
| propagator, flood on Python sets | slower on 6 of the first 9 boards; 77-85% of its time in `propagate` | |
| propagator, flood on 100-bit integers | 4.38 s | 112.0 s |
| no connectivity (floor) | 1.01 s | 10.6 s |

The set version cut conflicts 4 to 17 times against the distance encoding
on every board, and lost on time only to its Python flood. Crossings are
cheap: on board 0, 357k callbacks spent 0.13 s outside `propagate`. With
the bitmask flood, `propagate` is 15-20% of the run.

### The flood in C, forcing, and the interface cost (2026-11-29)

The bitmask flood moved to C (`unsigned __int128`, ctypes, system gcc;
scratch `pre/conn_flood.c`, `conn_c.py`). A second C version
(`pre/conn_force.c`, `conn_forcing.py`) also forces literals with their
reasons: cells it cannot reach are set false, cut cells and an exact fill
are set true. Both count every 4x4 and 5x5 grid, 2,808 and 480,720,
complete.

Same 12 boards, 10 grids each, one core:

| version | median | total | callback share |
|-|-|-|-|
| C flood, conflicts only | 3.95 s | 59.5 s | about 10% |
| C flood with forcing | 4.01 s | 155.8 s | about 10-17% |

Forcing won 4 of the 12 boards (board 0: 0.83 s against 3.19 s; board 5:
2.24 s against 8.11 s) and lost badly on three: board 7 46.4 s against
4.6 s, board 8 59.3 s against 12.7 s, board 11 23.4 s against 8.8 s, with
1.4x to 5x the conflicts. One run per board, so the tail may
be solver luck, but the total decides: the conflicts-only C flood is the
one to land.

Interface cost, measured directly: the no-connectivity floor took 9.0 s
over the 12 boards; the same floor with a propagator that does nothing but
observe every cell variable took 9.7 s, over 1.86 million `on_assignment`
crossings (about 0.4 µs each). Scaled to the C flood's run, crossings plus
callback work are about 10 s of 59.5 s, so a C++ propagator inside CaDiCaL
would buy about 1.2x. Deferred (Chris, decision 15a).

### numpy kept (2026-11-29)

`labels.py`, `joint.py` and `synth.py` import numpy; it lands with the
finder as a dependency (Chris, decision 16a).

### Counter route against the cut loop, empty 6x6: too easy to decide (2026-11-29)

Scratch counter climb (`counter/climb.py` in the session scratchpad): the
state is a set of pool lines and no target; the score, the number of grids
under them counted up to 30 on one `SatIsofill` holding every pool line
behind a switch with `legality_clauses`; a count of 1 is a hit. Its first
version let a drop through at an equal score, and at the cap every move
scores 30, so the set drifted at 4 lines; refusing a drop at an equal score
fixed it. Same pool as `joint.py`'s defaults (420 lines).

Empty 6x6, one core, 25 minutes each: the climb 51 hits (2.0 a CPU-minute);
`joint.py`, one process per seed, 152 hits in 152 seeds over 1,129 s wall
(8.1 a minute, most in 2-11 s, seed 1 after 168 rounds). Nine test hits of
the climb re-checked unique on `model.py` with the same grid.

This does not answer decision 11. The question is whether the target dodges
the cuts by moving a region border a cell, which held up `joint.py` for 180
rounds on the 10x10; on an empty 6x6 both routes hit in seconds, so the
board is too small to show it. The comparison needs a board where
`joint.py` already struggles.

### How much a line can say: the 10x10 is at the edge (2026-11-29)

A line that holds on a fraction p of the board's grids rules out the rest:
-log2 p bits. A unique board needs its lines' bits to reach log2 of the
grid count. Measured on the 5,255 grids of `joint10/library.jsonl` (second
grids near drawn targets, so a biased sample), every pool line on the
three-line base:

| line | pool | median p | median bits | bits a cell |
|-|-|-|-|-|
| 3 cells (with 3-cell diagonals) | 1,088 | 0.254 | 1.98 | 0.66 |
| 4 cells | 990 | 0.142 | 2.82 | 0.71 |
| 5 cells | 2,863 | 0.081 | 3.62 | 0.72 |

The grids themselves carry 0.72 bits a cell at 4x4 (2,808 grids) and 0.75
at 5x5 (480,720), rising with size; at 0.75 the 76 free cells of the base
hold about 57 bits. Median 3-cell lines covering every free cell give about
50. So a hit needs lines from the low-p tail packed onto nearly every free
cell; the 6x6 hits covered 72-76% of their cells. `joint.py`'s draw takes
any line set that holds on its target (9-20 lines on the 10x10) and prefers
neither low-p lines nor coverage, which fits every 10x10 round still
finding 10 second grids. An estimate (extrapolated count, independent
lines, biased sample), not a proof.

**Withdrawn the same day.** The same count says no 6x6 hit exists: the
6x6 hits put lines on about 27 of 36 cells, 0.66 bits a cell gives about
18 bits, and a 6x6 board's grids carry about 27; yet the empty-6x6 runs
found 228 hits. Lines chosen to hold on a target carry far more than the
median line, so the median count cannot say whether the 10x10 is at the
edge. Nothing above about the 10x10 stands.

### The 10x10 second grids do not repeat (2026-11-29)

`joint10/library.jsonl`, every second grid the 10x10 joint runs found:
6,035 grids, all distinct, in 5,999 region layouts (digits ignored); 36
layouts came twice, none more. With the propagator a round takes seconds,
and its second grids differ from the target in about 90 of 100 cells. Each
cut rules out one grid of a space far too large to empty that way: the
lesson's failure case, a cut that kills a point and not a family.

### Pinning every border cell asks too much (2026-11-29)

Decision 21 (Chris, "y"): require in the draw that every free cell beside
a digit e has a chosen three-cell line through it failing once the cell
reads e (`joint.py --pin-borders`). The draw came back unsatisfiable on an
empty 5x5, where unique boards exist. Read on the unique boards found
earlier, the rule fails every one: the two 5x5 boards leave 15 and 19 of
their 40 one-cell border shifts unseen by any line, the nine 6x6 boards 15
to 29 of 56-60. A one-cell shift alone is no grid: a region keeps n cells,
so a cell moves back, and both regions stay connected; regions stop many
shifts without a line. The exact condition is on two-cell trades that leave
a valid grid, which the draw cannot state cheaply (connectivity of the
traded grid); per drawn target, Python can list them all and add each as a
cut before the check.

### Trades no added line can see, on the three-line base (2026-11-29)

Decision 24 (Chris suspects the base can never be unique). Scratch
`counter/base_trades.py`: per target (random phases, each forbidden after),
every pair of base-line cells, neither an end a new line may share (17
such cells), holding different digits, swapped; kept when `rules.py` reads
the swapped grid as valid. Such a swap is a second grid of every board on
that target, whatever lines are added. 500 targets, 59 s: 276 have one
(first trades mostly 0/1, 125; then 1/3, 0/3, 1/4); 224 have none. So the
base does not rule out every target by this test alone. Not tested: trades
of three or more cells, and trades mixing a base-line cell with a free cell.

### The opener's connectivity, reasoned (2026-11-29)

Chris's opener: a short line L1 surrounded by L2, so L1's digits must repeat
on L2; L2 surrounded by L3, so L2's high repeats on L3; hence L1 is 0s and a
1. "Surrounded" is an enclosure, not adjacency: a region (10 orthogonally
connected cells) with a cell in a pocket of fewer than 10 cells must leave
it, so its digit is on the enclosing line, whatever free cells lie between.

On the three-line base (L1 3 cells, L2 8, L3 13, no free cell between them):
L2 cuts off 3 cells, so digits(L1) within digits(L2). L3 cuts off 11, one
over a region, but no region fills 10 of them: L1 holds two digits at least
(a > b + c), so the spare cell is on L1 and all of L2 one digit, which no
line allows. So digits(L2) within digits(L3). All three proven by the SAT
engine. Then with L1 sorted a > b + c: L2's greatest g > a + b, L3's greatest
t > g + a, t <= 9, so a <= 3 before the finer cases; the engine closes it at
L1 = 1, 0, 0.

The lines are packed (24 cells, no gap), so the 0 and 1 regions leaving L1
run along L2's and L3's own cells, where they can swap with every line still
holding and no added line reaching them: the 0/1 trades of the last entry.
The repeats need only the pocket sizes, not touching lines: one-cell-thick
enclosing lines (diagonal steps still block orthogonal paths) with free gap
cells between keep the forcing and let the low regions leave through cells
an added line can see.

Chris (2026-11-29): stop adding only three-cell lines; they are the hardest
to reason about.

**Corrected the same day.** Thin gap openers (scratch `counter/gap_openers.py`:
L1 any three-cell line, a pocket of L1 and gap cells up to 9, L2 its
one-cell ring, a second pocket up to 12, L3 its ring; 805 openers after
symmetry): all 805 fail to force L1. The repeats hold in the small pockets,
but L1's largest can be 9: (9, 4, 4) on L1, a 9 as L2's greatest and as
L3's. The step "L2's greatest g > a + b" above assumed L1's high is not L2's
greatest; it can be.

What the base does instead (Chris: "both digits of L1 must be forced to
repeat on L2 by geometry"): in 200 sampled grids of the three-line base, L1's
0 and 1 each sit on 2 to 5 cells of L2, never one. A digit on two cells of
a line is not its greatest, so it is at most 4 (two copies sum below the
greatest, at most 9). L2's greatest sits twice on L3, so it is at most 4; L1's
digits sit twice on L2 below its greatest, so 2d < 4 and d <= 1. "Repeat"
is at least twice on the next line, and the geometry must force it: every
way out of the pocket crosses the enclosing line through two of its cells
(the base's two-cell-thick staircases), where a one-cell ring lets a region
cross through one.

### Chris's three-corner opener (2026-11-29)

`fixtures/three_corners_10x10.json`, Chris's drawing: bottom right the full
opener (G r10c9 r10c10 r9c10; F, 7 cells, r10c7 to r7c10; E, 11 cells, r10c5
to r5c10); bottom left and top right a short line in the corner inside one
seven-cell staircase (D in C, B in A). 41 line cells, 14 of them ends.
Feasible (1.4 s). Cell domains by the SAT engine (11 s): G forced 0s and a 1
with r10c10 = 0, r9c9 = 1, F's greatest 2 or 4; the right column and bottom
row are line cells of 0 or 1 only, so the 0 and 1 regions run along those
edges into every corner; B and D hold 0 or 1 at their corner cells and 2-4
at the third; A, C and E split into 0/1 cells and 2-4 cells, their
greatest anywhere 2-9.

Hidden trades (two line cells, not ends, swapping digits into a valid grid
by `rules.py`), 100 targets: 84 clean, against about 45 on the three-line
base. Counting the ends too, 37. The trades left are high pairs, (3, 7)
most; the 0/1 trades of the three-line base are gone. A necessary check
only, not a uniqueness argument.

## The three-corner opener places regions 0 and 1 whole (2026-11-29)

On `fixtures/three_corners_10x10.json` alone, a SAT probe of every cell for
0, 1 and 2 (scratch `lows.py`, 8.9 s on SatIsofill) gives: the right column
and the bottom row are 0 or 1 (r10c10 is 0), r9c9 is 1, and no other cell
holds a 0 or a 1. So the regions 0 and 1 are those 20 cells. Every other
cell is 2 or more, and the upper-left triangle (r1c1-r1c6 down to r6c1) is
3 or more. An added line then has its two smaller digits at 2 or more, so
its greatest is 5 or more. A line that must tell 6, 7 and 8 apart cannot
use a 0 or a 1, which the tight combos in the base analysis needed.

Smoke 2 (`--sizes 3,4 --diagonal 3 --trades --max-short 5`, 600 s): 654
rounds, 0 to 8 lines drawn, 641 rounds with a live trade, 13 checks, the
fewest second grids 10. Smoke 3 (the same with `--min-lines 12`): the first
draw did not finish in 600 s.

Ruling (Chris, 2026-11-29): "how about just stick with length 3. There is a
lot forced about this opener". The pool is now 3-cell lines (and 3-cell
diagonals); this replaces "the majority is probably 4+" for this opener.

### Every holding 3-cell line still leaves second grids (2026-11-29)

Test (scratch `maxfill.py --all`): for an opener grid T (random phases, the
domain map of `domains.py` on the opener, 11 s, nothing unknown), turn on
every pool line that holds on T, the overlap rule ignored, and count the
opener's grids under them. Lines only remove grids, so a count of 2 or more
means no legal subset of the pool makes T unique.

3-cell lines and 3-cell diagonals (pool 851): 20 of 20 grids T reached the
cap of 20 grids, each in at most 3 s (32 to 108 lines held per T). The
cells that change in the other grids are mostly highs trading (5, 6, 7 and
8, at times 9: `6>5`, `7>8`, `5>8`); 2, 3 and 4 trade in 5 of the 20; in 2
of the 20 the 0 and 1 regions trade cells along the right column and bottom
row (the opener places the pair of regions, not which is 0). Draw probe on
this pool: at least 12 lines drew in 12.4 s, at least 16 did not finish in
100 s.

### The northwest triangle (Chris, 2026-11-29)

Chris: "ANY line that is more northwest than the r1c7 to r7c1 diagonal only
can have 3 as a low". The domain map agrees: the 21 cells with r+c at most 7
(1-based) hold only 3, 5, 6, 7, 8 or 9 (the six nearest r1c1 not 9). So a
line wholly in the triangle:
- holds a 3: its two smaller digits sum to less than its greatest, at most
  9, and without a 3 the two smallest are 5 or more (sum 10);
- says only X >= 7 (3+3) or X = 9 (3+5); it cannot set 8 apart from 7
  (needs 3+4 or 2+5) nor 6 from 5 (needs 2+3).
So the 3 region must reach the triangle for any line to sit there, and a
5, 6, 7 or 8 region in the triangle is settled only by a line crossing the
diagonal to a 2 or 4, or by elimination once the other highs are placed.

The every-holding-line test above sampled 20 random targets; it shows a
random target fails, not that the opener does (withdrawn as a verdict on
the opener). The target search is `joint.py --overlap any` (lines all
allowed together), then a legal packing on any target it finds.

### First legal 10x10 hit on the three-corner opener (2026-11-29)

`joint.py` on the opener with `--sizes 3 --diagonal 3 --share-ends
--overlap ends --trades --triangle 3 --domains` (the domain map; `--triangle
K` is new: at least K drawn lines wholly at row + column <= 7): a hit in
round 393, about a minute. The opener plus 6 three-cell lines (8 drawn, the
minimiser dropping 2): r3c2-r4c1-r4c2, r3c4-r4c3-r5c2 (both in the
triangle), r3c6-r4c6-r4c7, r4c5-r4c4-r5c3, r4c7-r5c8-r5c9,
r5c9-r6c8-r7c7. Region 3 runs along row 4 and down column 1. Short link:
https://sudokumaker.app/p/WGmjKMPbnr

Before it, `--overlap any` (no triangle) hit in round 1144 with 7 lines
through the board's middle, two sharing a middle cell (r4c7, r6c7); Chris
called it "realllly ugly" and asked for the triangle to drag 3s high.

Checks: rules.py passes the grid on all 13 lines. model.py (CP-SAT, one
worker) timed out on both hits: 600 s unhinted on the first, 1800 s hinted
with the target on this one. Uniqueness rests on SatIsofill alone so far.

## Lessons for the next hunt (2026-11-30)

Chris closed the hunt with his own puzzle built from the three-corner
opener. What the run taught:

1. Map the opener before hunting. `domains.py` took 11 s and showed what
   hours of search had not: the opener uses up regions 0 and 1 whole, no
   cell outside them holds a 0 or 1, and the northwest triangle holds no
   2 or 4. Chris read the same facts off the board by hand first.
2. The target is the hard part, not the lines. Twenty random targets each
   failed even with every holding line on (overlap ignored), while the
   joint draw, which picks the target, found a unique one in 2 minutes.
   A verdict from random targets says nothing about the opener.
3. Split the question: first "can any target be unique?" with legality
   relaxed (`--overlap any`), then a legal and good-looking set.
4. Steer the target with the solve logic the setter wants. One cardinality
   constraint (`--triangle 3`: lines where only 3 can be a low) pulled
   region 3 high and gave a legal hit in a minute.
5. Line length follows the opener: with lows used up, 4-cell lines stalled
   the draw past 10 lines; 3-cell lines drew 12 in 12 s.
6. Plan the independent check before the hunt: model.py on one CP-SAT
   worker could not prove a 10x10 in 30 minutes, hinted or not.
7. Answer the size asked: tests on 6x6 to 8x8 settled nothing about 10x10.

### Code lessons (2026-11-30)

What the tools lacked, in the order it cost time:
1. The domain map came late. `domains.py` should run first on any opener
   and its map go into every later solve as unit clauses (`--domains`), as
   a default and not a flag found by hand.
2. No two-stage tool. Target first (`joint.py --overlap any`), then a
   legal packing on that fixed target (scratch `pack.py`, never run). The
   second stage belongs in the finder.
3. The saturation test (scratch `maxfill.py --all`: every holding line on,
   count the grids) is the cheap "can this target be unique" check; it
   belongs beside the finder, run on drawn targets, not random ones.
4. Steering was one hard-coded region (`--triangle`). A general form,
   at least K lines wholly inside a named cell set, serves any opener.
5. Hit records held only the added lines; verify and the link builder each
   had to add the opener's lines back by hand. A record should name its
   board.
6. A stalled draw logged nothing for 10 minutes (`--min-lines 12` with
   4-cell lines). The draw needs a time limit and a heartbeat line.
7. The independent check (model.py, one CP-SAT worker) does not scale to
   10x10; a hunt needs a check that can finish at its size, chosen before
   it starts.
8. Scratch grew to a dozen scripts (`maxfill`, `pack`, `verify_hits`,
   `sm_build`, the probes); `verify_hits` and `sm_build` are the finder's
   `verify` and `links` in all but name, which the hunt protocol
   (`finders/hunt/`) already provides.
