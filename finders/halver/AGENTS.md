# finders/halver/AGENTS.md

Moved word for word from `finders/AGENTS.md` (2026-11-29); the rules
every finder shares stay there.

`finders/halver/` is the shared halver layer (spec #52), which holds no
suite of its own: `halver_rules.py` the CP-SAT board model (digits, one
halver per house, doubled values), `Line` and cell naming, asking no
question itself: `halver_query.py`'s `uniqueness` and `holds` ask the
board-question driver (#98) and names the counts `query.py max` climbs
(`halvers`, `halvers_1` to `halvers_9`, #109); `halver_brute.py` the independent
backtracking search, which shares no code with the model, and
`halver_brute_c.py` the same search in C (`halver_brute.c`, built with
the system gcc into a git-ignored `target/`), which the lockout check
runs on (#59); `halver_shapes.py` the drawing rules every line type
shares, the cell counts a hunt ranks lines by, and the one separating-line
walk (`separating_paths`, #126), which each finder's `candidates.py` calls
with its line type's `closes` and `extend` rules. A line
type plugs
in through three pieces: a `post` that puts one line on the model, a plain
`line_holds` reading of one line on a solution, and a `narrowing` step for
the search. `halver_report.py` prints a board's status and its marks'
verdicts. `halver_hunt.py` is the target-grid hunt both finders run
(#56): the hooks it gives the shared loop (`finders/hunt/target_loop.py`,
#130), its ranking, `verify` on the line type's backtracking
check, the record, its `summary_lines` wording, the `link_document` and the
`finish` that stamps `ended.json`; the CLI is the driver's; a finder's `hunt.py` names its
line type's modules, its starting board and its link. A change here
runs the suites that import it, both finders' among them (Pants,
`docs/pants.md`).
