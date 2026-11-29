# finders/halver_between/AGENTS.md

Moved word for word from `finders/AGENTS.md` (2026-11-29); the rules
every finder shares stay there.

`finders/halver_between/` is the halver + between-line rule check (spec #39),
the between line type on `finders/halver/`:
`rules.py` the between pieces of the CP-SAT model, `brute.py` the between
narrowing of the backtracking check, `report.py` the status of Chris's board and his marks;
facts to build on: `docs/research/2026-10-16-halver-between-truths.md`.
`hunt.py` is its hunt on the hunt protocol (#41), on the shared
`halver_hunt.py`: the target-grid loop adds
lines from `candidates.py` (Chris's shape rules and the separating-line
walk) until the board is unique, `verify` re-reads each hit with `brute.py`,
and `hunt.py summary DIR` reports verified hits or "none found", and a
`--no-verify` hunt's candidates as unchecked or rejected. Its hunt test is
slow (`just test-slow`); `test_spec_39_e2e.py` is spec #39 end to end in
the gate, on one recorded hit (`hit_fixture.py`). Preflight, choices
and runs: `docs/research/2026-10-16-halver-between-hunt-decision-log.md`.
