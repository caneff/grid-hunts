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
