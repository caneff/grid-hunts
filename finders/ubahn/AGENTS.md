# finders/ubahn/AGENTS.md

The rules every finder shares: `finders/AGENTS.md`.

`finders/ubahn/` is the U-Bahn finder (a pencil puzzle, no sudoku), on the
hunt protocol. `sat_model.py` is the PySAT base (#776) the PySAT engine builds
on (`hybrid_sat.py` imports it). The plain finder proves uniqueness on
`sat_model.uniqueness` and its `verify` re-proves on CP-SAT, so two engines
check every hit; keep it so (Chris, 2026-12-05). Conditions arrive one at a
time as finder rules. Preflight answers, 4x4 answers and runs of record:
`docs/research/2026-10-10-u-bahn-finder-decision-log.md`.
The U-Bahn network core (choice, `arms`, `kind`, connectivity) lives once in
`network.lp`, loaded ahead of `hybrid_clingo.lp` and `thermo.lp` by their loaders.
`thermo_solve.py` and `thermo_page.mjs` are the solver bridge's one genre.
Before you change either side of that contract: read
`finders/penpa_bridge/AGENTS.md`.
The 4x4 answers every engine must match are in the decision log, § Hybrid;
`test_ubahn_engine_conformance.py` runs them through every `ENGINES` entry
(a new engine joins it by joining `ENGINES`).
`hybrid_finder.py` is the hybrid's command line; its docstring covers every
flag and subcommand. clingo is the default engine by Chris's ruling of
2026-12-10 (`docs/research/2026-12-10-ubahn-clingo-timing.md`).
The `cpsat` (`hybrid_model.py`) and `pysat-propagator` engines were retired
to `archive/finders/ubahn-hybrid-engines/` (#245); records written under them
still read.
Each engine declares in `TAKES` the `hybrid.Conditions` fields it takes, and
the finder refuses a flag whose field the chosen `--engine` does not take.
**A new hybrid condition is written on clingo only** (Chris's ruling of
2026-12-10, when clingo became the default; it replaces the PySAT-only
ruling of 2026-10-12): its rules in `hybrid_clingo.lp` with the field added
to clingo's `TAKES`, its reading in `hybrid.py` and its 4x4 answers from
`brute.py` in the conformance suite. The PySAT engine's `TAKES`
(`hybrid_sat.py`) lists its fields by name, so
`--engine pysat-lazy` refuses the new flag;
the conditions already on them stay there.
`time_engines.py` and `time_bananas.py` are hand-run timing tools; their
docstrings give the usage. The engine timing of record:
`docs/research/2026-10-10-u-bahn-optimization-queue.md`, § The three hybrid
engines, timed; the min-bananas rows:
`docs/research/2026-10-11-u-bahn-min-bananas-timing/`.
Penpa+ link wire format: `docs/research/2026-10-10-u-bahn-penpa-link.md`.
The three links it is tested against are `finders/ubahn/fixtures/` (`ubahn-*.txt`: ChinStrap's Null-Bahn #0 8x8 with its answer removed, from `docs/research/2026-12-13-ubahn-zero-all-given/`; the empty 6x6 board link of `docs/research/2026-12-16-ubahn-slow-thermo/`; a made-up 10x10 with its answer, drawn by hand as a ring on rows and columns 2-9 with a bar along row 5, a bar down column 5 and a bar down column 7 from row 5 to row 9, then encoded with `penpa.link`).
`penpa_decode.py` is the test decoder, shared by `test_penpa.py` and
`test_ubahn_hybrid_links.py`.
`finders/ubahn/penpa-browser-check.mjs LINKFILE` is the real-browser check
(the success dialog, the Line tool, the icons'
order, the centre point); it needs Chromium and the live page, so
it stays out of both gates. It loads Playwright from `finders/penpa_bridge`'s
install (this checkout's, else the primary's), so the one-time setup is the
card test's: `npm ci --prefix finders/penpa_bridge && finders/penpa_bridge/node_modules/.bin/playwright install chromium`.
With no install reachable it exits 3, naming that command, and downloads
nothing. Run: `node finders/ubahn/penpa-browser-check.mjs LINKFILE` (a
`LINKFILE` under `finders/ubahn/fixtures/`, e.g. `ubahn-10x10-made-up.txt`, the one fixture with an `a=` answer, which the check needs).
