# Pants runs the gate's tests, and remembers what passed

`bash tests/all.sh` hands the gate's test files to `pants test`, in one call,
with Pants's result cache on (`local_cache = true`). A suite whose inputs have
not changed since it passed is reported `(cached locally)` and not run, from
any worktree on the box: the cache is `~/.cache/pants/lmdb_store`, shared by
every checkout, and a result is keyed on the suite's inputs, not on where the
checkout is. The last line of a run says how many were cached
(`N of M suites passed, K cached`). Lint, `uv lock --check`, the runner's own
test and the checks of Pants itself run as `uv run`, outside Pants, and so
does the slow group.

Pants 2.34.0, as `pants.toml` pins it: no daemon, no remote cache (CI restores a saved store, below). Install
the launcher once per box
(https://www.pantsbuild.org/stable/docs/getting-started/installing-pants);
CI installs it with `pantsbuild/actions/init-pants`. The gate needs it, a
local `just check` included: with no `pants` on the PATH a test suite fails the
gate, naming the launcher, and `tests/test_pants_edges.py` fails too.

## CI keeps results between runs (#302)

A CI run on a pull request or a push to `main` restores Pants's result store
(`~/.cache/pants/lmdb_store`) from the GitHub Actions cache and saves it
again: `init-pants` does it with `cache-lmdb-store: "true"` in
`.github/workflows/ci.yml`. A suite that passed on the same inputs is reported
`(cached locally)` and counted in `K cached`, as on a box. The store is saved
under the run's commit and restored from that key, else from the latest commit
on `main`, else the newest store there is. A run that finds no store, or one it
cannot restore, runs every suite.

Why not Pants's remote provider (`experimental-github-actions-cache`)? Tried
first, in the CI runs of #302: Pants 2.34.0 warns on every lookup and write,
`ConfigInvalid ... call HttpTransporter::install_default before using HTTP
service`, so it never reads or writes a result and the run is no faster. It
only warns, so a run does not fail on it. Try it again when Pants moves past
2.34.0.

GitHub scopes the cache by ref: a pull request reads `main`'s stores and its
own, a push to `main` reads `main`'s only. So a merge's push does not reuse the
pull request's results; it reuses the store of the previous `main` push. A
widened run that `just check` makes (the nightly run, and a push whose base
commit is not in the clone) passes `--force`, so it shows no cached suite.

## Run one suite, force a run

- One suite, as the gate runs it: `pants test finders/ubahn/test_ubahn_sat.py -- -m 'not slow'`
  (`uv run pytest <file>` runs a single test by hand, with no cache).
- A run with no cached result: `bash tests/all.sh --force` (or `pants test
  --force <file>`). `just check` passes `--force`, so the nightly backstop
  never passes on a result from an earlier day.
- Show a cached suite's output: `pants test --output=all <file>`.

## When a result is reused

A suite runs again when anything it depends on changed: its own file, a module
it imports (Pants infers the imports), its folder's data files and `BUILD` file,
a script or research folder its `BUILD` file names, `3rdparty/python-default.lock`
(the resolve every suite runs on) or `pants.toml`. Nothing else reruns it: not
a rebase, not another worktree, not a day passing. `tests/test_pants_cache.py`
checks it on a small tree wired with the repo's own prelude: a second worktree
at the same inputs is cached, a changed data file or a changed started script
runs the suite again.

A test that reads a file the BUILD files do not name fails in Pants's sandbox:
the sandbox holds only what the suite depends on. Name it (below).

## The lock

Suites run on `3rdparty/python-default.lock`, which Pants resolves from
`3rdparty/requirements.txt`, a `uv export` of `uv.lock`, so the two hold the
same versions and `sudoku-kit` the same commit. After `uv lock` moves anything,
run `just pants-lock` and commit `3rdparty/`; `tests/test_pants_lock.py` is red
until then, naming the package and the command. Pants resolves with
`[python] resolver = "uv"`, which Pants marks experimental.

## Wiring a code directory

Every directory under `finders/` that holds Python has a `BUILD` file of one
`code_dir(...)` call (`tests/pants_prelude.py`): its sources, its `test_*.py`
files as `python_tests` (`code_dir(tests=False)` when it has none) and, as
`data`, every other file under it but `.md`, the `BUILD` file included. Each
Python file depends on that data, so a fixture or `BUILD` change reruns the
whole directory and everything that imports from it.

A non-Python file a source reads by path (a clingo `.lp` program such as
`finders/isofill_greatest/second_proof.lp`, a `.c` file, a fixture) needs no
line in the `BUILD` file: it is `data` of its folder already, so a change to it
reruns the folder's suites.

A finder imports its neighbours through `sys.path.insert`, which Pants does
not read. `pants.toml`'s `[source] root_patterns` make each such directory a
source root, so `import verified_io` resolves to `finders/hunt/verified_io.py`.
Two roots holding a module of one name resolve to the importer's own root; an
import neither root owns is ambiguous, and `tests/test_pants_edges.py` fails on
it until the BUILD file names the one meant (`finders/ubahn/BUILD` names
`finders/hunt/render.py`).

A new finder folder needs its `BUILD` file before the gate passes: without
one, `pants test` has no target for its suites and the gate fails.

## An edge no import shows

A test that starts a script as a subprocess does not import it, so its
`BUILD` file names it under `edges`:

```python
code_dir(edges={"test_report.py": ["./report.py:py"]})
```

`tests/test_pants_edges.py` reads every finder source for a string naming a
`.py` file and fails on each one the source does not reach in Pants's graph. It
fails the same way on a first-party import no source root resolves and on a test
that does not reach the `conftest.py` beside it. It also holds a table of known
edges, each with the suites a change must and must not select.

A file a suite reads under `docs/research` is declared in
`docs/research/BUILD`, one `files(...)` target per folder, and named as an edge
(`"test_zero_all.py": ["docs/research:zero_all_given"]`). Without it the suite
fails in its sandbox, so a missing declaration is a red gate the first time.

## A suite Pants cannot run

A few suites need what Pants's sandbox does not hold (the checkout's `.git`,
`node_modules` and the Playwright browser, `archive/`, a directory whose own
`.gitignore` is `*`). `tests/all.sh` runs them as `uv run pytest <file>`, listed in
`outside_pants` with the reason beside each. They are not cached. Their BUILD
files still name what they read (a research folder, say), since the gate's
selection reaches them through the same graph and a sandbox failure will not
point out a missing edge.

## What `--changed` does

Pants's result cache decides whether a suite runs; `--changed <base>` narrows
which suites the gate hands over (the header of `tests/all.sh` is the one
statement of when a run narrows and when it widens), asking Pants for the
dependents of the changed files, so a pull request's run starts from the
suites its diff reaches. A research file no target owns changes nothing: a
suite Pants runs would have failed in its sandbox on reading it, and the
suites in `outside_pants` name their research folders in their BUILD edges.
A research folder a target owns is asked about whatever its file type, a
`.md` included; a `.md` anywhere else changes nothing.

## What was measured

`docs/research/2026-10-22-pants-selection.md`: the selection #69's diff gets,
and the time Pants takes to answer. `docs/research/2026-12-20-ubahn-test-layer-timing.md`:
the 20 U-Bahn suites under `uv run`, one pytest process and `pants test`.
