# banabner (retired)

Retired 2026-10-16 (issue #45, Chris's ruling): a finished one-off hunt, moved
here from `finders/banabner/` with `git mv` so it stops costing gate time.

- **Last passed the gate at:** `3456ca6` (the push-to-main CI run on it
  succeeded; this folder is unchanged since `cf80af5`).
- **Results:** `docs/research/banabner/` (decision log, checked grids, lineup record). It imports `renbanana_*.py`, now in `archive/finders/`.
- **Untested from here on.** `tests/all.sh` does not list anything under
  `archive/`, so imports of `finders/hunt/` or of other loose modules, and
  any `Path(__file__).parents[n]` lookup, may have drifted.
- **Reviving** is a ticket that moves this folder back to `finders/banabner/`
  and makes its suites pass.

## Terms

Dutch Chocolate Banabner is a sudoku with a chocolate and banana shading
(spec #9; rules read by `archive/finders/renbanana_verify.py` at difference 4 with
the nabner rule). **Chocolate**, **banana** and **circle** in `GLOSSARY.md` are the
U-Bahn hybrid's; here they mean the following.

- **group** — a maximal orthogonally connected set of cells of one shading.
  A **chocolate group** is a rectangle; a **banana group** is not one.
- **Dutch Chocolate** — the chocolate rule: two orthogonally adjacent
  chocolate cells hold digits at least 4 apart. Renbanana's German Chocolate
  asks for 5.
- **nabner** — the banana rule: no two digits of one banana group are equal
  or consecutive. The reverse of Renbanana's renban, where a group's digits
  are a run. A nabner group holds at most five cells, and a 5-cell one holds
  exactly 1, 3, 5, 7 and 9.
- **circle** — a cell whose digit equals the number of cells in its group,
  chocolate or banana.
- **forced circle** — the circle on the 5 of a 5-cell banana group. Every
  such group has one whatever the shading, so it tells the solver nothing.
- **lineup** — the page that shows every checked grid of a puzzle type as a
  card, with filters and sorts: `archive/finders/banabner/build_lineup.py` builds the
  Banabner Lineup, `archive/finders/renbanana/tools/build_lineup.py` Renbanana's.
- **circle score** — the number a lineup ranks its grids by. On the Banabner
  Lineup it is the number of groups holding a circle, forced circles left
  out.
