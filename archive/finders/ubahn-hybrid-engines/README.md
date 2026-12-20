# ubahn-hybrid-engines (retired)

Retired 2026-12-20 (issue #245, Chris's ruling in the triage grill): the
`cpsat` and `pysat-propagator` engines of the U-Bahn hybrid finder. `clingo`
(the default) and `pysat-lazy` (the independent verifier) stay in
`finders/ubahn/`. New conditions go on clingo only, `cpsat` took neither
Battenberg field, and the two engines cost gate time without adding coverage
beyond the two-engine cross-check.

- `hybrid_model.py`, `test_ubahn_hybrid_model.py` — the `cpsat` engine and its
  suite, moved here with `git mv` from `finders/ubahn/`.
- `hybrid_sat_propagator.py` — the `pysat-propagator` engine's connectivity
  (`_Watcher`) cut out of `finders/ubahn/hybrid_sat.py`, with the lines that
  connected it. Everything else in `hybrid_sat.py` was shared with
  `pysat-lazy` and stays.
- **Last passed the gate at:** `cb8a9ca`.
- **Records:** hunt directories and timing files written under these engines
  still read: `hybrid_finder.py verify|summary|links` never read the engine
  back, and `time_engines.py report` reads `docs/research/2026-10-11-u-bahn-hybrid-engine-timing/`
  (its default bar is still read against `cpsat`).
- **Untested from here on.** `tests/all.sh` does not list anything under
  `archive/`, so these files import modules that may drift.
- **Reviving** is a ticket that moves the files back to `finders/ubahn/`,
  re-adds the engines to `hybrid_engines.ENGINES` and `hybrid_sat.py`'s
  `PROPAGATOR` connectivity, and makes the suites pass.
