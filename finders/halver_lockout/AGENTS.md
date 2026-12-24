# finders/halver_lockout/AGENTS.md

Moved word for word from `finders/AGENTS.md` (2026-11-29); the rules
every finder shares stay there.

`finders/halver_lockout/` is the halver + lockout-line rule check (spec
#52, #54), the lockout line type on `finders/halver/`: `rules.py` the
lockout pieces of the CP-SAT model (diamonds at least 4 apart in value,
each body cell below the smaller or above the larger) and the reader of
SudokuMaker's type-407 lines, `brute.py` the lockout narrowing of the
backtracking check, `candidates.py` the lockout rules for the shared
separating-line walk (#55, #126): every legal line that holds in a target
and fails in a second solution.
`hunt.py` is its hunt (#56), on the shared `halver_hunt.py`, from an
empty 9x9 with no givens: the target-grid loop adds lockout lines until
the board is unique, `verify` re-reads each hit with `brute.py` (a search
past `--verify-seconds` refuses the hit), `record` writes the line table
and the solution, `links DIR` mints a SudokuMaker link of the lines as type 407 with
`"solverIgnored": true`, and `hunt.py summary DIR` reports verified hits
or "none found" with each seed's reason:

    uv run finders/halver_lockout/hunt.py --out DIR --seeds 0:3
    uv run finders/halver_lockout/hunt.py verify DIR
    uv run finders/halver_lockout/hunt.py summary DIR

Its full hunt test, `test_hunt.py`, is slow (`just test-slow`).
Preflight, choices and runs:
`docs/research/2026-10-19-halver-lockout-hunt-decision-log.md`.
`check.py BOARD [--marks FILE]` prints a lockout
board's status and each mark's verdict in `halver_between`'s report
format. `fixtures/` holds the 9x9 test boards (infeasible, unique, not
unique, the four-diamond board, and the 23-line board that
`test_unique_23.py` checks in `just test-slow`), test cases and not hits.
