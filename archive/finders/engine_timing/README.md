# engine_timing (retired)

Retired 2026-12-24 (issue #331, Chris's ruling): a hand-run timing tool nothing
live uses, moved here from `finders/engine_timing/` with `git mv` so it stops
costing gate time.

- **Moved at:** `4076866` of main.
- **Results:** the run of record, `docs/research/2026-10-13-uniqueness-engine-timing/`,
  and `docs/research/2026-12-23-isofill-greatest-second-proof-timing.md`.
- **Untested from here on.** `tests/all.sh` does not list anything under
  `archive/`, so imports of `finders/ubahn/sat_model.py` (`lazy_search.py`),
  `sudoku_kit` and any `Path(__file__)` lookup may have drifted.
  `time_uniqueness.py` still loads the CP-SAT models it times from a checkout
  of `caneff/sudokumaker-custom-constraints` (`--source`).
- **Reviving** is a ticket that moves this folder back to
  `finders/engine_timing/`, restores its `BUILD` file from history and makes
  its suites pass.
