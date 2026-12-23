# finders/query/AGENTS.md

Moved word for word from `finders/AGENTS.md` (2026-11-29); the rules
every finder shares stay there.

`finders/query/` is the board-question driver (spec #65), CP-SAT only:
`query.py FINDER BOARD QUESTION... --out DIR`, run under `job-run`, asks
a fixed board `feasible`, `unique`, `forced` (whether a mark holds in
every solution, from `--condition FILE` or `--marks marks.json`),
`enumerate`, `max` or `drop-one` (which clues it stays unique without,
drawn in a second colour) and writes
each answer as it is found, a line of `DIR/answers.jsonl` labelled
`complete` or `capped`, a picture and the finder's short links. Its
docstring states the finder contract (`build(clues)`, `cell_of`, `draw`,
optional `link`, `mark` and `counts`, the named counts `--max` climbs); `conditions.py` is the shared helper that
compiles a condition onto any CP-SAT model; `toy_finder.py` is the worked
example its suite runs on. `finders/halver/halver_query.py` is
the halver finders' adapter, and each halver finder's `query_finder.py`
its entry.
