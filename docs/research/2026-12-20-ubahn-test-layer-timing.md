# U-Bahn tests: one pytest process, cold `pants test`, warm `pants test` (#279)

> **Correction, 2026-12-23:** Pants 2.33.1 does run pytest 9.2.0. The
> `_console_main` failure below came from a missing setting, not a Pants limit:
> `[pytest] install_from_resolve = "python-default"` in `pants.toml` makes the
> runner and the tests use one pytest. Checked on a one-test scratch project,
> which failed with that error without the setting and passed with it; our own
> suites have not been run that way
> (https://github.com/pantsbuild/pants/issues/23426). The `pytest>=8.3,<9` pin
> is not a cost of the Pants route. The timings below used pytest 8.4.2.

Measured 2026-12-20 on the shared 32-core WSL box, one worker per process
(`process_execution_local_parallelism = 1`), after #216 moved the finder tests
to pytest. Set: the 20 `finders/ubahn/` suites the gate lists
(`bash tests/all.sh --list`, ubahn rows; the five slow-marked files are the
slow group and sit outside it). Every figure carries the box's 1-minute load
average at the start of the run; other agents were running, so each figure is
one sample on a noisy box, good to roughly ±25%.

## Result

| run | wall | load at start | what ran |
|---|---|---|---|
| today: 20 × `uv run pytest <file>`, one after another | 231 s | 2.3 | 20 suites |
| (a) one `uv run pytest <20 files> -m "not slow"` | 249 s | 7.3 | 74 tests |
| (b) cold `pants test finders/ubahn:: -- -m "not slow"`, run 1 | 254 s | 4.7 | 20 suites (5 slow-only files exit 5, no tests) |
| (b) cold, run 2 (new BUILD deps, so every result missed) | 362 s | 13.1 | same |
| (c) warm rerun, nothing changed | 12 s / 14 s | 3.1 / 11.0 | 0 of 20 |
| (c) warm after one line added to `hybrid_render.py` | 183 s | 11.4 | 12 of 20 |
| (c) warm after one line added to `brute.py` | 241 s | 19.9 | 12 of 20 |

Pants builds 25 targets for `finders/ubahn::`; the five slow-only ones run no
test (pytest exit 5, under a second each) and never cache, so "of 20" counts
the 20 suites that run tests. The (c) rows are from the second pass, with `finders/ubahn/BUILD` letting Pants
infer imports. The first pass had every test depend on every ubahn module by
hand and reran all 20 on either change (253 s, 301 s); that wiring is a
mistake of this measurement, not a Pants cost.

## What it says

- **A single pytest process does not pay.** (a) ran 249 s against 231 s today,
  inside the noise. `brute.hybrid_grids` already sits behind `@cache`, so a
  session fixture adds nothing: building `hybrid_grids(4, 4)` takes 3.6 s
  (3.9 s with the blank strip). Of the 11 test files that call it, 5 are
  slow-marked and outside this set, leaving 6 suites and 7 builds today
  against 2 in one process, so the saving is at most ~5 × 3.6 s ≈ 20 s of the
  serial 231 s; most of the time is the finder subprocesses and solver calls.
  That ceiling is below the load noise here.
- **Cold Pants is not faster than today**: 254 s on a quiet box, 362 s on a
  loaded one. With one worker it runs the same suites one by one, plus the
  resolve and the sandbox copy per suite.
- **Warm Pants is the one real win**, and only on an unchanged or narrow diff:
  12 s with nothing changed. A one-line change to a mid-graph module
  (`hybrid_render.py`, `brute.py`) reran 12 of the 20 suites: 183 s and 241 s.
  Against the quiet cold run (254 s) that saves 28% and 5%; against the loaded
  cold run (362 s) 49% and 33%; the two baselines differ because the box did.
  The result cache only helps a change that few suites reach, and the gate already narrows that way by file
  (`tests/all.sh --changed`, Pants's dependents).
- Pants ran the slow-marked files too until `-m "not slow"` was passed, so its
  default `pants test finders/ubahn::` is not the gate's set.

## Cost of the Pants setup (measuring branch only, not landed)

34 added / 5 removed lines in 5 files, plus a 2 003-line lockfile
(`3rdparty/python.lock`), a second dependency list beside `uv.lock`:

- root `BUILD`: seven `python_requirement`s copied from `pyproject.toml`, with
  `sudoku-kit` pinned to the commit `uv.lock` holds;
- `pants.toml`: `enable_resolves`, `[python.resolves]`, `local_cache = true`,
  `/finders` as one more source root (for `finders/conftest.py`);
- `finders/BUILD` for that conftest; `finders/ubahn/BUILD` rewritten from
  `code_dir()` to `python_sources` plus `python_tests`; `docs/research/BUILD`
  so two suites find the research files they read (without it
  `test_zero_all.py` and `test_ubahn_time_engines.py` fail in the sandbox);
- `pytest>=8.3,<9` in place of the project's `pytest>=9.1.1`: Pants 2.33.1's
  pytest runner fails on pytest 9.2 with
  `module '_pytest.config' has no attribute '_console_main'`. Running the
  tests under Pants therefore means a different pytest (8.4.2) than `uv run`
  (9.2.0), and the resolve is rebuilt from `pyproject.toml` rather than
  exported from `uv.lock`. Whether pytest 8 against 9 moves the suite time is
  not measured; the suites' own work is solver time, so it should not.
- The setup was not kept: the diff is on no pushed branch. To redo it, apply
  the items above to a branch off `main` as of 2026-12-20 (34 added / 5
  removed lines, then `pants generate-lockfiles`).

## For #243

On these numbers neither route shortens a cold gate run: one pytest process
saves at most the ~45 s of `hybrid_grids` rebuilds, and cold Pants matches
today's serial time at a cost of a second lockfile, a pinned older pytest and
BUILD wiring for every suite's data. Pants's result cache earns its keep only
on a rerun of an unchanged or narrowly-changed tree. Gate parallelism
(`GATE_JOBS`, 4 jobs on CI at 256 s) is the lever that moved the clock before,
and neither route here uses it.
