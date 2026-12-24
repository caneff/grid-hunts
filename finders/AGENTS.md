# finders/AGENTS.md

Grid finders: Python code that hunts, verifies, and
renders candidate grids. The `.py` finder code
lives here; notes, hunt outputs, precomputed catalogues, and the `.sh`
drivers that launch a hunt overnight stay under `docs/research/` (#469).
A finder's own input fixture stays beside its code: `finders/qqrr/` holds
the opener link, its decoded JSON and the notes that classify its marks,
because the checker reads them and nothing under `docs/research/` does
(owner ruling on #595, S1).

## Before you build or hunt

- **Before you write a finder, model, search, check or tool: search
  `finders/` and `archive/finders/` for one first** (`rg`), starting from
  § Shared pieces below. The isofill greatest hunt (2026-11-28) rebuilt a
  hunt driver, the target-grid loop, a joint grid-and-clue model and a
  connectivity propagator that were already here.
- **Before writing a new finder, start from `finders/hunt/`** (§ The hunt
  driver).
- **Before starting a hunt, answer the preflight** at the top of
  `docs/agents/grid-finder-lessons.md` in writing, and keep a decision log as
  the hunt runs. The hunt driver enforces the first half: it stops a long run
  with no `preflight.md` in the hunt's `--out`, or in a search's own directory.
  Six lessons in that file were re-derived the expensive way by a later hunt
  that never read it; the preflight is what closes that loop.
  A worked log:
  `docs/research/2026-09-16-counting-shaded-connected-decision-log.md`.


## Shared pieces

| What | Where |
|-|-|
| Hunt driver: hunt directory, dedupe, resume, verify, load gate | `finders/hunt/driver.py`, `protocol.py` |
| Hunt files: lock, JSONL logs safe against a torn last line, atomic writes | `finders/hunt/hunt_files.py` |
| Cut loop (master, checker, cut rules) that refuses to start until each cut rule matches brute force on a small board; first port: `finders/ubahn/zero_all.py` | `finders/hunt/cegar.py` (worked example `toy_cegar_hunt.py`); a hunt states `--rounds-estimate` and stops past twice it with no find |
| Target-grid loop: add a step that holds on the target and fails on a second solution, until unique | `finders/hunt/target_loop.py` |
| A drawn Numbered Rooms board read from its SudokuMaker link (full or short): board JSON for `nr_check.py`, refusing what it cannot place | `finders/nr_link/nr_link.py` |
| Board questions: feasible, unique, forced, enumerate, max, drop-one (CP-SAT) | `finders/query/` |
| Separating-line walk over legal line shapes | `finders/halver/halver_shapes.py` (`separating_paths`) |
| Connectivity as a flow or spanning-tree encoding, or BFS depth from the lowest cell (CP-SAT; BFS beat flow in one run per size, `docs/research/2026-12-09-gemini-review-verdicts.md` § 5b) | `finders/counting_shaded/shapes.py`, `connected.py`, `gridenum.py` (`add_connectivity`) |
| Connectivity as lazy cuts (PySAT CaDiCaL; the IPASIR-UP propagator is archived) | `finders/ubahn/sat_model.py` (`cut_clauses`), `hybrid_sat.py` |
| One uniqueness proof timed on two engines, CP-SAT flow against PySAT lazy cuts (by hand; #19; run of record `docs/research/2026-10-13-uniqueness-engine-timing/`) | `archive/finders/engine_timing/` (archived, untested) |
| Grid and clues solved together in one model | `finders/counting_shaded/joint.py`, `jointharvest.py` |
| Bounded solution counter plus local search | `finders/counting_shaded/shapes.py` (`climb`), `harvest.py` |
| Hot loop in C through `ctypes`, with a parity test | `finders/counting_shaded/fastclimb.py`, `finders/halver/halver_brute_c.py` |
| Independent re-check sharing no code with the finder | `archive/finders/doppelganger_rank/reprove.py` (archived, untested), `finders/counting_shaded/verify_all.py` |
| Greedy clue minimising that keeps a clue on a timeout | `finders/counting_shaded/minimal.py` |

## Each finder's guide

Before you change or reuse a finder, read its `AGENTS.md` if the folder has
one. Claude Code loads it when you touch the folder.

## Archived finders

`archive/finders/` holds the retired finders, untested. Read the README there
before reusing anything.

- `archive/finders/galaxy-copycat/human_solver.py` is the candidate-carrying human
  solver for copycat + paired region-sum lines — the acceptance test for
  whether a board is human-solvable (design doc, "Ruling (2026-09-17)").

## The hunt driver

- `finders/hunt/protocol.py` states what the driver does and what a finder
  supplies; `driver.py`'s docstring states the files a hunt writes. Worked
  examples: `toy_finder.py`, `toy_summary_finder.py`.
- Pictures under `docs/research` (`DIR/renders/`) are not committed; `render
  DIR` redraws them (#246).
- `finders/hunt/hunt_files.py` owns every file a hunt writes and every read of
  one: the lock, JSONL logs whose read drops a torn last line and refuses any
  other bad line, atomic writes, `swap_dir` and `run_log(path, config)`, a
  locked resumable log for any search; finder code reads and writes hunt files
  only through it (a test may read them with `cli_checks.read_jsonl`).
- Not on the protocol: counting_shaded, and qqrr's checker and sweep scripts.
- A new finder folder needs a BUILD file before the gate passes:
  `docs/pants.md`.
