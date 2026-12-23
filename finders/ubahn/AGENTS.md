# finders/ubahn/AGENTS.md

Moved word for word from `finders/AGENTS.md` (2026-11-29); the rules
every finder shares stay there.

`finders/ubahn/` is the U-Bahn finder (a pencil puzzle, no sudoku), on the
hunt protocol: `ubahn_finder.py` its docstring and flags, `model.py` the
CP-SAT model, `network.py` the solver-free rules `verify` reads;
`sat_model.py` is the PySAT base (#776) the PySAT engine builds on
(`hybrid_sat.py` imports it). The plain finder proves uniqueness on
`sat_model.uniqueness` and its `verify` re-proves on CP-SAT, so two engines
check every hit; keep it so (Chris, 2026-12-05). `measure_baseline.py` times a hunt's proposal
step per seed and cause (#777; by hand, outside both gates). Conditions
arrive one at a time as finder rules. Preflight answers and measurements:
`docs/research/2026-10-10-u-bahn-finder-decision-log.md`. The five
slowest U-Bahn suites run in `just test-slow`, not the gate (#77; each is
marked `slow` in its own file, their times
`docs/research/2026-10-22-ubahn-suite-times.md`).
The U-Bahn network core (choice, `arms`, `kind`, connectivity) lives once in
`network.lp`, loaded ahead of `hybrid_clingo.lp` and `thermo.lp` by their loaders.
`thermo_solve.py` with `thermo.lp` is U-Bahn with slow thermometers on the
outside numbers, the one genre of the solver bridge
(`finders/penpa_bridge/bridge_server.py`, spec #253): `ACTIONS` is what the
receiver can ask of it. Its page module `thermo_page.mjs` gives the card the
board it reads, the marks an answer draws, and the label, header title and
puzzle titles that pick the genre. Before you change either module's side of
that contract: read `finders/penpa_bridge/AGENTS.md`.
`hybrid.py` is the solver-free rule reader of the hybrid with Choco-Banana
(spec #781): values, regions, circles, windows and Battenberg markings,
a terminal drawing. `brute.py R C`
counts a tiny board's valid hybrid grids and classifies circle conditions,
with `--min-bananas N` under that condition too; `--battenberg "CELLS"`
classifies a set of Battenberg markings, each window by its top-left cell,
and `--battenberg-only` adds the negative constraint (#21);
the 4x4 answers every engine must match are in the decision log, § Hybrid;
`test_ubahn_engine_conformance.py` runs them through every `ENGINES` entry
(a new engine joins it by joining `ENGINES`).
The hybrid finder is three files (spec #117, #133): `hybrid_engines.py`
holds `ENGINES`, `HybridFinder` and `Candidate`, `hybrid_searches.py` the
`climb` and `fewest_markings` searches (both take `engines=`, so a test
calls them with a fake engine: `test_ubahn_hybrid_searches.py`), and
`hybrid_finder.py` is the command line over them, one table of
subcommands and one error path. A timing tool or test imports the engines
module, never the command line, and `Conditions.asking(...)` derives the
conditions of a search's next step.
`hybrid_finder.py` is the hybrid finder on the hunt protocol (#783): the
conditions `--circles "r6:turn r2c3"`, `--exactly N:KIND:rK`,
`--blank-strip` and `--min-bananas N` (at least N banana regions, #792,
on every engine) in, valid grids out, one per seed, each re-read by
`hybrid.py` in `verify`; `hybrid_finder.py classify` takes the same
conditions and answers `infeasible`, `unique`, `not_unique` or `timeout`;
`--help` prints the usage text. `--engine` picks the solver: `pysat-lazy`
(the default from 2026-10-11 to 2026-12-10; `hybrid_sat.py`, #784: the
rules as clauses over `sat_model.py`'s, with connectivity kept by cuts on
full grids) or `clingo`
(`hybrid_clingo.py` and its ASP program `hybrid_clingo.lp`, #220, spec #218:
connectivity as native reachability from the first track cell, a seed given
to clingo with a random sign heuristic; it takes circles, `--exactly`,
`--blank-strip`, `--min-bananas` and `--number-circles` (#221), and
`--battenberg` and `--battenberg-only` (#222)), the default by Chris's
ruling of 2026-12-10 (`docs/research/2026-12-10-ubahn-clingo-timing.md`).
`hybrid_sat.listing` returns up to a cap of grids with its cut count.
The `cpsat` (`hybrid_model.py`) and `pysat-propagator` engines were retired
to `archive/finders/ubahn-hybrid-engines/` (#245); `--engine` refuses both,
naming the two left, and records written under them still read.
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
`--battenberg "c1:turn r3c1"` is the first such condition (spec #20, #22):
each named window, a 2x2 of board cells named by its top-left cell, is a
checkerboard window in every grid returned, and `--battenberg-only` is the
negative constraint, no checkerboard window but the marked ones, the
number strips included. Both go on the hunt and on `classify`, with
`--circles` if wanted; a window not wholly on the board is refused, naming
the cell. A record carries `battenberg`, `battenberg_only` and
`checkerboard_windows`, every checkerboard window of its grid. The 4x4
answers and the 5x5 check against the rule reader: the decision log,
§ Hybrid: Battenberg markings.
`--number-circles K` is the condition "at least K valid circles on number
cells" (#794), on every engine; a grid cell that is a valid circle
counts for nothing. `hybrid_finder.py climb --out DIR` is its hunt: it
raises K until no grid reaches it, each step a hunt directory
`DIR/at-least-K` and a line of `DIR/climb.jsonl`, and calls the maximum
proven only when one more came back as no grid, never on a time limit
reached. The 7x7 run of record: the decision log, § Hybrid: the most valid
circles on number cells.
`hybrid_finder.py fewest-markings --out DIR` finds the fewest Battenberg
markings that leave exactly one grid with the negative constraint on
(spec #29, #30), on the engines that take markings. It classifies no markings, then
every set of 1 window, then every set of 2, the other conditions as fixed
background, and stops at the first size with a `unique` set, up to
`--max-size K` (3 unless given); `--workers N` splits one size's sets over
N processes. Each set tried is a line of `DIR/sets.jsonl`, so a killed run
resumes, a last line cut short dropped and any other line that does not
read refused; a mirror pair is solved once where the conditions keep the
reflection; each unique set of the smallest size is a hunt directory under
`DIR` that `verify`, `render` and `links` read, its grid the one the set's
own solve found. A set that reached the time
limit is named and the minimum is then not called proven (#33: settling
one needs a new directory). `test_ubahn_fewest_markings_e2e.py` is spec
#29 end to end. The 4x4 answer
and the 7x7 run of record: the decision log, § Hybrid: the fewest Battenberg
markings.
`hybrid_finder.py render DIR` (the driver's, on `HybridFinder.render`) draws each example of a hunt as a picture,
`DIR/renders/<seed>.png` (`hybrid_render.py`, #791): the board with its
outside numbers and network, chocolate in one colour and a tint per banana,
a heavy ring in a second colour on a circle that is a condition and no ring
on any other valid circle (#31), and a small checkerboard symbol at the centre
of every checkerboard window, heavier and in the second colour on a window
that is a Battenberg marking of the hunt (#23); `--seed N --png FILE` draws one example and
`--blank-strip` the fifth strip.
`time_engines.py run --engine E --progress FILE` times one engine on
Chris's six cases and `time_engines.py report FILE...` prints the table and
the reading against the 2-times bar (#786; by hand, outside both gates),
read against `cpsat` (retired; its 2026-10-11 records still read) unless
`--against ENGINE` names another (#223). The
run of record and its progress files:
`docs/research/2026-10-10-u-bahn-optimization-queue.md`, § The three hybrid
engines, timed.
`time_bananas.py run --progress FILE` times one grid per seed for each
`--min-bananas N` and `time_bananas.py report FILE` prints the table (#792;
by hand, outside both gates). The run of record is in the decision log,
§ Hybrid: at least N banana regions, and its rows in
`docs/research/2026-10-11-u-bahn-min-bananas-timing/`.
`ubahn_finder.py links DIR [--blank-number]` writes a Penpa+ link per verified example
(the driver's `links DIR`, on the finder's `link_text`, which a finder with
Penpa+ links supplies instead of `link_document`)
to `DIR/links/<seed>.txt` (`penpa.py`, #774; wire format
`docs/research/2026-10-10-u-bahn-penpa-link.md`). The three links
it is tested against are `finders/ubahn/fixtures/` (`ubahn-*.txt`: ChinStrap's Null-Bahn #0 8x8 with its answer removed, from `docs/research/2026-12-13-ubahn-zero-all-given/`; the empty 6x6 board link of `docs/research/2026-12-16-ubahn-slow-thermo/`; a made-up 10x10 with its answer, drawn by hand as a ring on rows and columns 2-9 with a bar along row 5, a bar down column 5 and a bar down column 7 from row 5 to row 9, then encoded with `penpa.link`).
`hybrid_finder.py links DIR --circles "CELLS" --numbers "CELLS"
[--blank-strip]` writes the hybrid's Penpa+ link per example (#795): only
the circles and the number cells you name are shown, the grid dotted, the
combined rules text, the plain link's lines-only answer check; an invalid
circle is refused by name. `--battenberg "CELLS"` puts Penpa+'s checkerboard
symbol on the centre of each named window and a sentence in the rules, and
`--battenberg-only` a second sentence, that every one is given (#24; the
symbol and its wire form: the link note, § 10); a window that is no
checkerboard window of the example is refused by name. `penpa_decode.py` is the test decoder, shared
by `test_penpa.py` and `test_ubahn_hybrid_links.py`. The browser check takes
the same `--circles`, `--numbers` and `--battenberg` to confirm where they
sit on the page.
`finders/ubahn/penpa-browser-check.mjs LINKFILE` is the real-browser check
(the success dialog, the Line tool, the icons'
order, the centre point); it needs Chromium and the live page, so
it stays out of both gates. It loads Playwright from `finders/penpa_bridge`'s
install (this checkout's, else the primary's), so the one-time setup is the
card test's: `npm ci --prefix finders/penpa_bridge && finders/penpa_bridge/node_modules/.bin/playwright install chromium`.
With no install reachable it exits 3, naming that command, and downloads
nothing. Run: `node finders/ubahn/penpa-browser-check.mjs LINKFILE` (a
`LINKFILE` under `finders/ubahn/fixtures/`, e.g. `ubahn-10x10-made-up.txt`, the one fixture with an `a=` answer, which the check needs).
`zero_all.py` is the zero-given hunt (every 0 given; a puzzle is a network whose zero pattern no other network has) on `finders/hunt/cegar.py` (#248): clingo master and checker over `network.lp` and `zero_all.lp`, with the cut rules `flips` (`zero_all_flips.lp`) and `local`. Each run first matches `brute.zero_given_classes` on 4x4, with every cut on and with each off, and refuses (exit 2) on a mismatch, naming the rule; a pass is cached in `OUT/cegar-audit.json`. It needs `--rounds-estimate N` (stops, exit 2, after 2N rounds with no find; a rerun with a larger N resumes). Its answer conditions are `--all-kinds`, `--asymmetric`, `--no-lame` and `--max-zeros`, the four the oracle can apply; every other flag of the research script is not ported (`argparse` refuses it). Solver-free pattern and symmetry helpers: `zero_pattern.py`.
