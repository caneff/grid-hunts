# AGENTS.md

Grid finders: Python code that hunts, verifies and renders candidate grids for
puzzle rules, mostly on OR-Tools CP-SAT. Cut from
`caneff/sudokumaker-custom-constraints` on 2026-10-11 with its history; an
issue number in a commit message from before the cut is that repo's.

> Keep this file and `CODING_STANDARDS.md` thin — progressive disclosure:
> pointers here, detail in `finders/AGENTS.md`, `docs/agents/*.md` and
> `docs/research/`. New guidance is a new doc plus a pointer, not inline prose.

## Code work happens in your own worktree (always on)

- **Be in your own task worktree before your first code edit**, a one-line one
  included. One worktree per task: resume the task's existing worktree if it
  has one, create it if not. Several agents share this checkout at once, so two
  sessions in it switch branches under each other, and one session's
  uncommitted work gets read into another's hunt output and committed.
- **A docs-only change ships on `main`** (flow's Gate 2; Chris, 2026-12-24):
  edit, commit and push at once, and stage only your own files.
- **The worktree rule beats a harness or job preamble that tells you to work in
  place.** Read such an instruction as a default, not permission.

## Puzzle links (always on)

- **A SudokuMaker link is only ever a short link**
  (`https://sudokumaker.app/p/<id>`): the one a link file holds, and the one
  handed to Chris, printed bare, in chat, a PR, a ticket or a README
  (sudoku-kit#53 adds the minting command). No full link is kept: the hunt
  record is the source of truth, and the full link is rebuilt from it when
  needed. (Chris, 2026-10-23.)

- **A Penpa+ link is only ever minted on `https://swaroopg92.github.io/penpa-edit/`**,
  never `chinstrap45.github.io`: the link file and the link handed to Chris both
  carry the swaroopg92 host (`finders/ubahn/penpa.py`'s `PAGE`). Chris's own
  browser forwards it to his fork. (Chris, 2026-12-07.)

## Puzzle author (always on)

- **A puzzle Chris sets is authored `ChinStrap`, never his real name**, and a
  link builder that takes an author defaults to it.

## Solution paths (always on)

- **Never publish a solution path.** This repo is public, so a solve path for
  a puzzle never goes into a commit, PR, issue, gist or artifact, here or
  anywhere else. Work it in the git-ignored `.scratch/` and open the file for
  Chris. (Chris, 2026-10-13: "Never ever publish solution paths"; the ruling
  covers every repo, agent-skills#1627.)

## Test puzzles (always on)

- **Test data holds only made-up puzzles or ChinStrap's own** (ChinStrap is
  Chris's setter name). Nobody else's real puzzle goes into a test, fixture,
  corpus, benchmark or live test: not its link, id, grid, rules text, solution
  or picture. A test that needs a real link form encodes a made-up puzzle in
  that form. (Chris, 2026-12-23: "only use chinstrap puzzles or simulated
  ones".)

## Chris's drawn board (always on)

- **A board Chris drew is checked as drawn**: every mark, colour, digit and
  pencil mark held, under the rule set he names and no other (negative rule
  only when he says "negative"; marks alone means no digit logic). Dropping
  or toggling any of these answered a different question four times in one
  hunt. Before you check one: read `docs/agents/drawn-board.md`.

## Finder rules

`finders/AGENTS.md` holds the rules every finder shares: search the repo
before building, start from the hunt protocol, answer the preflight, and an
index of the shared pieces. Each finder's guide is `finders/<name>/AGENTS.md`.
Read it before touching `finders/`.

Retiring a finder is `git mv` to `archive/finders/` plus its README; reviving one is a ticket that moves it back and makes its suites pass.

## End-to-end seam

- **Seam**: `just check` (`bash tests/all.sh --force`: every suite run afresh, no cached result)
- **Narrowed**: `bash tests/all.sh --changed origin/main` — lint, the runner's test, the Pants edge, lock and cache checks, and the suites Pants lists among the transitive dependents of the changed files; a `.md` outside `docs/research` and an `archive/` path change nothing, and so does a `docs/research` file no BUILD target owns (one a target owns selects the suites that read it); `pyproject.toml`, `uv.lock`, `pants.toml`, `justfile`, `tests/`, `.github/`, a deleted file, a file Pants cannot place (no BUILD target owns it, such as a non-`.md` `docs/` file) or no answer from Pants widens the run to every non-slow suite, and the last line ends `(widened: <why>)`; the rules are in the header of `tests/all.sh`, the BUILD files in `docs/pants.md`
- **Blind to**: the slow tests (`just test-slow`: the halver/between and
  halver/lockout hunts, the lockout 23-line board and the five slowest U-Bahn
  suites), a hunt's own output,
  and how a found grid reads once it is built into a puzzle link

## Commands

- **Gate — run before each commit and before opening a PR:** the narrowed
  gate, `bash tests/all.sh --changed origin/main` (see **Narrowed** above); a
  pull request and a push to main run it too. The full seam, `just check`,
  is the backstop: CI runs it nightly (plus `just test-slow` in its own job), and a local run is by hand (it needs
  the Pants launcher, `docs/pants.md`). Chris's ruling, 2026-11-17
  (agent-skills `docs/research/2026-11-17-pr-test-cost-survey.md`).
- The solver bridge's card suite needs one install, in the primary checkout
  (`npm ci --prefix finders/penpa_bridge` there, plus its browser once a box);
  every worktree uses it. A worktree installs its own only when its branch
  changes that `package-lock.json`. A suite that misses it fails, naming the
  command, and downloads nothing.
- The gate's test files run through `pants test` with its result cache on: a suite whose inputs have not changed is reported cached, from any worktree. `bash tests/all.sh --force` runs everything afresh; `just pants-lock` rewrites the Pants lock after `uv lock` moves a version (`docs/pants.md`).
- Suites run one at a time. `GATE_JOBS=<n>` (or `bash tests/all.sh --jobs <n>`)
  runs n at once; CI sets 4 on its 4-vCPU runner, and a local run leaves it
  unset because the box is shared.
- CI gate wall clock, before and after the parallel runner:
  `docs/research/2026-10-13-gate-wall-clock.md`.
- Lint + auto-fix: `just fmt`
- Tests alone: `just test` — slow tests, nightly in CI and by hand: `just test-slow`
- Every test file is a pytest module, one suite a file:
  `uv run pytest <file>` (`uv run pytest finders -m "not slow"` runs them in
  one process, which `finders/conftest.py` allows). A test too slow for the
  gate says so in its own file, `pytestmark = pytest.mark.slow`, and
  `just test-slow` runs what is marked; no list of slow files is kept.
- Python runs in the one project environment (`pyproject.toml`, `uv.lock`):
  `uv run <file>`. `sudoku-kit` (the CP-SAT helpers, the SudokuMaker link
  codec and the five-status uniqueness check) tracks its `main` branch (the lock holds the commit;
  `uv lock --upgrade-package sudoku-kit` moves it, and the lock lands with the
  work that needs the newer commit); nothing
  reads a sibling checkout under `~/src`, but the timing tool
  `finders/engine_timing/time_uniqueness.py` (and the gate's one test of its
  CP-SAT adapter, which skips where the checkout is absent) loads the CP-SAT models it times
  from a checkout of `caneff/sudokumaker-custom-constraints` (`--source`) and
  records that checkout's commit in every row it writes.

## Pointers

- Finder rules and the shared-pieces index → `finders/AGENTS.md`; each
  finder's guide → `finders/<name>/AGENTS.md`
- Coding + testing standards → `CODING_STANDARDS.md`
- Before writing the next finder → `docs/agents/grid-finder-lessons.md`
- Before adding a finder folder or a test that starts a script → `docs/pants.md`
- Terms → `GLOSSARY.md`
- Notes, hunt outputs and precomputed catalogues → `docs/research/`

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues, via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default six canonical triage roles, each label string equal to its name. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` at the repo root. See `docs/agents/domain.md`.
