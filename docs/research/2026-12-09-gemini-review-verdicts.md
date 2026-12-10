# Gemini review of grid-hunts, checked against the code (2026-12-09)

Gemini 4 Neon proposed six algorithmic and structural changes. Each claim was
checked against the code, `docs/agents/grid-finder-lessons.md` and the decision
logs. Benchmarks ran in one process with one worker, using scratch scripts
outside the repo. Nothing in `finders/` was edited.

## Verdicts

| # | Claim | Verdict | Payoff |
|---|---|---|---|
| 1 | `zero_hunt.py` residual symmetry bug in `cut_core(found=True)` | Rejected | none: sound as written |
| 1a | Stabilizer subgroup per condition | Partial | low: an invariance test guards future flags |
| 1b | Phase bias toward sparse second answers | Rejected, measured | none: within noise |
| 1c | Minimize the `build()` cores | Rejected, measured | negative: 2.3x slower |
| 1d | Dead-selector clause leak in `second()` | Real, harmless | none: about 18,000 dead clauses by 14 clues |
| 2 | Bridge and dead-component propagation in `hybrid_sat._Watcher` | Partial | low: off every current hunt's path |
| 3a | `drop_one`: one forbid(S*) solve per clue | Confirmed, measured | 2.2x for about 10 lines |
| 3b | Seed `drop_one` / `minimizer` with an assumption core | Partial | low: needs a contract change |
| 3c | `enumerate_solutions` via `enumerate_all_solutions` | Rejected | wrong counts on record |
| 3d | `climb` via `Maximize` + callback | Partial | low: no hunt calls it |
| 4 | Pool of alternatives in `target_loop` | Rejected | already built in the hooks |
| 5a | Doppelganger lex chain for the summed number | Rejected, measured | negative: 3-6x slower |
| 5b | counting_shaded BFS depth in place of flow | Partial, measured | low: the hunt is closed |
| 6 | Shared `finders/hunt/symmetry.py` + `cegar.py` | Partial | small: reuse `dedupe.d4_cell_maps` |

## 1. `docs/research/2026-12-05-ubahn-parity-mirror/zero_hunt.py`

**Symmetry bug: rejected.** `cut_core(core, found=True)` bars all 8 images of
a found clue set and every superset of them. That is sound under any
condition. `second()` proves uniqueness on `self.check`, a bare `SatMirror` with no
hunt conditions (`Hunt.__init__`: `self.check = sat_check.SatMirror(self.finder)`;
conditions go on `self.shape`). So an image f(S) is unique with answer f(N).
Any superset T of f(S) either has no answer or has only f(N), and in both cases
f(S) is a smaller unique subset of T. Minimality is a property of T alone, so it
does not matter whether f(S) itself passes `--row-turns` or `--min-cols`.

The `not found` guard covers cores that say "no shape network has 0 at these
positions". That claim depends only on the shape solver's network set. On the
shape solver:
- `--all-kinds`, `--cross-branch`, `--interesting` and `--min-turns` are
  D4-invariant.
- `--turn-free-rows`, and the networks `bar()` removes for failing
  `--min-cols`, are not D4-invariant. The guard restricts exactly these two to
  the four maps that send rows to rows.

`--row-turns`, `--max-col-turns`, `--col-turns`, `--double-style`,
`--forced-box` and `--max-doubles` add clauses to the master only. They limit
which sets are tried and play no part in whether a core is valid. No current
or planned `--all` hunt is affected.

**1a.** The guard is correct but hand-listed. A test that every shape-solver
condition holds for all 8 images of a sample network, or is in the guard,
would catch a future flag that breaks the symmetry.

**1b.** The `cut()` clause is the nonzero set of M (with `--sound`, M plus N),
so a sparser M gives a shorter, stronger clause. The gain is unmeasured.

**1c.** `build()` returns `m.solver.get_core()` as is. A deletion pass would
shrink each core and widen each cut, at the cost of extra shape solves per core.

**1d.** `second()` makes a fresh selector, adds `[-sel] + 84 edge literals`,
solves, then adds `[-sel]`. Each clause stays dead in the solver after that. The
rt4 hunt made about 1.26M `cut()` rounds by 17 clues. Its time per cut grew
from about 0.4 ms at 14 clues to about 1 ms at 16 clues. The leak is one
candidate cause; harder rounds are another.

## 2. `finders/ubahn/hybrid_sat.py`

The premise is half true. `propagate()` always returns `[]`
(`hybrid_sat.py:108-118`), but `_refusal()` (`:123-149`) already queues a
learned clause when two on-edges can no longer join. Doing the proposed
propagation soundly takes care:
- Run it on the graph of edges not yet turned off.
- Prune a component only once some edge is on.
- Give each forced literal a reason clause.

`docs/research/2026-10-10-u-bahn-optimization-queue.md:293-303` and `:495-498`
profiled this engine. It runs at about half the speed of `pysat-lazy`, because
Python is called on every edge assignment, and it adds under one cut per
solve. Chris made `pysat-lazy` the default on 2026-10-11
(`finders/ubahn/AGENTS.md:41-46`). No zero-givens hunt imports `hybrid_sat`.

## 3. `finders/query/query.py`, `finders/hunt/minimizer.py`

**3a, confirmed.** `drop_one` (`query.py:262-265`) calls `check_uniqueness`
once per clue, which is solve, forbid, solve again. Proving the full board
unique once, then asking `build(rest)` + forbid(S*) for each clue, is sound
and needs one solve per clue. It is the repo's own rule
(`2026-10-10-u-bahn-cpsat-finder.md:183`). On halver_between `unique_9x9.json`
(19 clues), the current code took 6.84 s and forbid(S*) took 3.05 s, with the
same 19 verdicts (3 droppable). On a board that is not unique it must say
"board not unique".

**3b.** It is sound: every clue outside a core can be dropped at once. It
already exists in `finders/counting_shaded/minimal.py:97-136`. Here it needs a
per-clue enable literal in every finder's `build` (`query.py:18-23`). U-Bahn
drop-one already runs on PySAT assumptions at 1-5 ms
(`2026-12-05-ubahn-parity-mirror/README.md:115-119`).

**3c, rejected.** `enumerate_all_solutions` gave a wrong count on fillomino,
because extra variables produced duplicate solutions
(`2026-10-10-u-bahn-cpsat-finder.md:175-179`). Today's loop forbids on the
named variables only, which is the right projection.

**3d.** `climb` is an anytime generator that writes witnesses as it goes. A
`Maximize` callback would have to render inside the solver thread, and it
would change `--time-limit` from a per-step cap to a whole-climb cap. No hunt
calls it.

## 4. `finders/hunt/target_loop.py`

Rejected. `target_loop` passes a single second solution to
`hooks.separate` on purpose. The pool lives in the hooks:
- halver: `halver_hunt.py:20-31`, `:143-194`, `--pool` default 20.
- Doppelganger: `doppelganger_rank/hunt.py:19-27`.

The design is in `2026-10-16-halver-between-truths.md:140-146`.

## 5. CP-SAT modelling

**5a, rejected.** Sizes are fixed at 4, 6 and 9
(`doppelganger_rank/check.py:47`), so n >= 10 never happens and 10^8 is far
inside int64. The summed number is only compared when the leads tie
(`model.py:145-146`). The lex chain already exists as the independent second
model (`reprove.py:15-19`). Swapping it in, at 1 worker:

| Board | Current model | Lex chain |
|---|---|---|
| opening_9x9 | 0.37 s | 1.25 s |
| tie_6x6 | 0.04 s | 0.23 s |
| hit_9x9 | 1.7 s | 6.6 s |

The verdicts matched.

**5b.** The root is free: an exactly-one over 81 bools (`shapes.py:81-82`).
The flow has 450 variables, not 288. A BFS depth from the lowest cell already
exists in `gridenum.py:86-114` and `shapeenum.py:74-100`. One run per size:

| Size | Flow | Tree | BFS |
|---|---|---|---|
| 22 | 10.5 s | 22.8 s | 4.2 s |
| 24 | UNKNOWN at 50 s | not run | 32.6 s |

The counting-shaded hunt is closed. The useful step is to make
`gridenum.add_connectivity` (which uses module globals) the listed shared
connectivity helper, with flow kept as the cross-check.

## 6. Shared symmetry and CEGAR modules

D4 helpers already exist and are tested: `finders/hunt/dedupe.py:17`
(`d4_cell_maps`) and `:81` (`canonical_key`), and `joint.py:40,71` (lex-min).
About 15 research scripts roll their own `images`, but most act on different
objects (edge sets, skyscraper layouts, masks).
`2026-09-16-finder-plumbing-share.md:128` judged the CEGAR loop rule-specific,
with about 10 shared lines. The cheap step is pointing `zero_hunt.py` at
`dedupe.d4_cell_maps`.

## Benchmark: rt4 to 14 clues (2026-12-09)

The rt4 flags (`--sound --answer-cuts --no-lame --row-turns 4
--max-col-turns 3 --all-kinds --max-zeros 2 --cross-branch --asymmetric
--min-cols 4 --all`) were run to `--to 14`, one process, through a scratch
wrapper that patches `zero_hunt.Hunt` in memory. Every variant listed the
same 4,741 puzzles. The 1-minute box load was 2 to 6, so wall times vary by
about 15% between identical runs: base without rebuilds ran at 161, 151 and
182 s.

| Variant | Wall s | Notes |
|---|---|---|
| base | 182 | |
| rebuild `self.check` every 20,000 / 50,000 | 161 / 151 | never rebuilt: `second()` ran only about 18,400 times |
| rebuild every 5,000 | 180 | 3 rebuilds |
| phase bias (`set_phases`, `at[p][1]` False on `self.check`) | 196 | |
| core deletion (1c) | 426 | 46,197 cores, 606,466 positions in, 577,129 out (5%) |
| 1c + rebuild | 380 | |

Correction to 1d above: the "1.26M" was the count of cuts (`len(h.seen)`,
up to 8 images each), not of `second()` calls, so the leak is about 18,000
dead clauses by 14 clues and is not a cost.

**cProfile of base (268 s under the profiler):**

| Where | Cumulative s | Share |
|---|---|---|
| `cut()` | 131.7 | 49% |
| of which `answer_ok()`, 136,684 calls (once per image) | 108.2 | 40% |
| of which `nonzero()` | 33.5 (also called elsewhere) | |
| master `solve()`, 87,629 calls | 78.6 | 29% |
| `build()` | 17.9 | 7% |
| `second()` | 13.6 | 5% |
| `cut_core()` | 4.2 | 2% |

The cost is Python in `cut()`, not either solver. `answer_ok` runs on each of
the 8 images of every second network. Its checks are D4-invariant except
`--min-cols`, and a transpose only swaps row and column span. So it can run
once per network and give the column check per image, about 8x fewer calls.
That would remove up to about 40% of the run. The master is 29% here, not the
93% measured on the 6x6 fewest-clues run (`zero_ihs.py` header), so an MILP
or MaxSAT master is not this hunt's bottleneck.

Done on 2026-12-10 (`hunt/ubahn-zero-givens` b21bed6): the rt4 run to 14
clues went from 157 s to 128 s at load 0.7, about 18% faster, with the same
4,741 finds up to the 8 board symmetries. It saved less than the profile's
40% because cProfile inflates the many small calls in `answer_ok`.

## Order of next steps

1. File 3a as a ticket: measured 2.2x, about 10 lines, with a halver_between
   test.
2. Benchmark 1c, 1d and 1b in a scratch copy of `zero_hunt.py`, rerunning
   rt4 to 14 clues against the current code and comparing seconds per cut.
   For 1d the only clean fix is rebuilding `self.check` every N rounds: a
   selector cannot be reused once `[-sel]` is asserted, and PySAT's
   `Cadical195` has no `constrain()`. For 1b, `Cadical195.set_phases`
   toward `at[p][1]` False (Gemini's follow-up). Static lex-leader breaking on
   the master is a separate, larger change: it must use only the maps that
   keep the master's conditions.
3. Add the 1a invariance test with the next shape-solver flag.
4. 5b, only if a connectivity-heavy hunt reopens: flow against BFS at sizes
   20-26, 3-5 seeds each.
5. Drop: 2, 3c, 3d, 4, 5a, 6's CEGAR harness.

Separately, the rt4 hunt (job `ubahn-rt4-7x7`) was stopped by a TERM signal
partway through 17 clues, not by its time limit. Its list is complete only up
to 16 clues. Chris, 2026-12-09: do not resume it.
