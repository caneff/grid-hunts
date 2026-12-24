#!/usr/bin/env bash
# The gate's one listing of suites. A suite is one command (one lint step, one
# test file), and it is its own label. With no flag this runs every suite
# `just check` runs. Test files are found by glob from the tree on disk, so a
# new test needs no edit here; the runner's own test (`tests/test_all_sh.py`),
# the Pants edge check (`tests/test_pants_edges.py`), the lock check
# (`tests/test_pants_lock.py`) and the cache check (`tests/test_pants_cache.py`),
# all named in `suites`, are the exceptions.
# A slow test says so in its own file, by the `slow` pytest marker: a module's
# `pytestmark = pytest.mark.slow` puts the file in the `slow` group, and a
# `@pytest.mark.slow` on some of its tests puts it in both, each group running
# its own part (`-m`).
#
#   bash tests/all.sh [--list] [--group <group>] [--jobs <n>] [--changed <base>] [--force]
#
# A test file runs through `pants test` (label `pants test <file>`), all the
# selected ones in one call, with Pants's result cache on: a suite whose inputs
# (its code, what it imports, its data, the lock) have not changed since a pass
# is reported from the cache and not run, from any worktree on the box. Lint,
# `uv lock --check`, the runner's own test, the edge check, the lock check and
# the cache check run outside Pants, as `uv run`; so do the slow group and the suites in
# `outside_pants` below, each with the reason it cannot run in Pants's sandbox.
#
# `--list` prints the suites the run would cover, one per line, and runs none.
# `--group <group>` runs one group: `lint`, `test`, or `slow` (outside the
# gate, run nightly by CI and by hand through `just test-slow`).
#
# `--jobs <n>` runs n suites at once (default $GATE_JOBS when set, else 1: CI
# sets the variable, so a local run stays one suite at a time on the shared
# box). For the Pants suites n is Pants's own parallelism.
#
# `--force` runs every selected suite afresh, with no cached result (`pants
# test --force`); `just check` passes it, so the nightly backstop never passes
# on a cached result.
#
# `--changed <base>` narrows the run to what the diff `<base>...HEAD` could
# affect, and Pants says what that is (pants.toml, docs/pants.md):
#   - lint, the runner's own test, the edge check and the lock check always
#     run; the cache check (30 s) runs only in a widened run, which is every run
#     whose diff could change what it reads (`tests/`, `pants.toml`, `3rdparty/`);
#   - a test suite runs when Pants lists its file among the dependents, at any
#     distance, of a file the diff changed: one call, `pants dependents
#     --transitive --closed <files>`. Pants infers the imports; each code
#     directory's BUILD file declares its data (the BUILD file among it) and
#     the scripts a file starts, and `docs/research/BUILD` the research folders
#     a suite reads;
#   - a `.md` file outside `docs/research/` and a path under `archive/` change
#     nothing and are not asked about; a file under `docs/research/` is asked
#     about, and one that no target owns changes nothing: a suite Pants runs
#     would have failed in its sandbox on reading it, and the suites in
#     `outside_pants` name the research folders they read in their BUILD edges;
#   - the run widens to every suite of the selected group, and the count line
#     ends `(widened: <why>)`, on: a change to `pyproject.toml`, `uv.lock`,
#     `pants.toml`, `justfile`, `tests/` or `.github/` (named first in diff
#     order); a deleted or renamed-away file (Pants answers from the tree as it
#     is now, where nothing imports it any more); a changed file Pants cannot
#     place, which no target owns (anything under `docs/` but `.md` and the
#     research files above, a loose `finders/*.py`, a top-level dotfile); no
#     `pants` on the PATH; and an answer from Pants that is missing or cannot
#     be read. A path names itself as the why.
# `--list --changed <base>` prints that selection. With no `--changed`, the run
# is the full seam.
#
# One line per suite as it finishes (`PASS <suite>`); a failing suite prints
# `FAIL <suite>` and its whole output. Of the suites run outside Pants no
# further one starts after a failure and the ones already running finish; the
# Pants suites then do not start. Pants runs the suites it was given to the end
# and the run exits 1. The last line states what ran: `N of M suites passed`,
# or `N of M suites passed, K failed: <suites>`, and `, K cached` when Pants
# ran suites. A suite that reports neither pass nor fail (its shell was
# killed) fails the run as well: every suite selected must have passed.
set -uf
# A caller's GIT_DIR or GIT_INDEX_FILE (a git hook sets both) would point every
# suite that calls git at that caller's repository.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd) || exit 1
cd "$root" || exit 1

runner_test="uv run pytest tests/test_all_sh.py -q"
edges_test="uv run pytest tests/test_pants_edges.py -q"
lock_test="uv run pytest tests/test_pants_lock.py -q"
cache_test="uv run pytest tests/test_pants_cache.py -q"

# A test file `pants test` cannot run in its sandbox keeps `uv run pytest`,
# one `path<TAB>reason` per line.
outside_pants() {
  printf '%b\n' \
    'finders/counting_shaded/test_counting_shaded.py\tits build directory `target/` holds a tracked `.gitignore` of `*`, which Pants ignores with the directory' \
    'finders/hunt/test_spec_118_e2e.py\treads `archive/` and runs `tests/all.sh --list`, neither of which Pants puts in a sandbox' \
    'finders/penpa_bridge/test_bridge_server.py\tcopies the checkout, `node_modules` and the Playwright browser, which Pants ignores' \
    'finders/penpa_bridge/test_card.py\tcalls `git` on the checkout and loads `node_modules`, neither in a sandbox'
}

suite_file() { local w; for w in $1; do case $w in *.py) echo "$w" ;; esac; done; }
is_outside() { case $'\n'"$outside"$'\n' in *$'\n'"$1"$'\t'*) return 0 ;; esac; return 1; }
placed() { case $'\n'"$affected" in *$'\n'"$1:"*) return 0 ;; esac; return 1; }

suites() {
  local f
  printf 'lint\t%s\n' \
    "uv run ruff check finders tests docs/research" \
    "uv run ruff format --check finders tests docs/research" "uv lock --check"
  printf 'test\t%s\n' "$runner_test" "$edges_test" "$lock_test" "$cache_test"
  for f in finders/**/test_*.py; do
    local mixed=0
    if grep -q '^pytestmark = pytest\.mark\.slow' "$f"; then
      printf 'slow\tuv run pytest %s -q\n' "$f"
      continue
    elif grep -q '^ *@pytest\.mark\.slow' "$f"; then
      printf 'slow\tuv run pytest %s -q -m slow\n' "$f"
      mixed=1
    fi
    if ! is_outside "$f"; then
      printf 'test\tpants test %s\n' "$f"
    elif [ $mixed = 1 ]; then
      # `not(slow)`: a suite command is split on spaces.
      printf 'test\tuv run pytest %s -q -m not(slow)\n' "$f"
    else
      printf 'test\tuv run pytest %s -q\n' "$f"
    fi
  done
}

usage() {
  echo "tests/all.sh: $1" >&2
  echo "usage: tests/all.sh [--list] [--group <group>] [--jobs <n>] [--changed <base>] [--force]" >&2
  exit 2
}

list_only=0 group="" jobs=${GATE_JOBS:-1} base="" force=0
while [ $# -gt 0 ]; do
  case $1 in
    --list) list_only=1; shift ;;
    --force) force=1; shift ;;
    --group)
      [ $# -ge 2 ] || usage "$1 needs a value"
      group=$2; shift 2 ;;
    --jobs)
      [ $# -ge 2 ] || usage "$1 needs a value"
      jobs=$2; shift 2 ;;
    --changed)
      [ $# -ge 2 ] || usage "$1 needs a value"
      base=$2; shift 2 ;;
    *) usage "no flag named $1" ;;
  esac
done

case $jobs in '' | *[!0-9]* | 0) usage "--jobs needs a positive integer, not '$jobs'" ;; esac

state=$(mktemp -d) || exit 1
trap 'rm -rf "$state"' EXIT

# The tree is globbed here and nowhere else; `set -f` holds everywhere else so
# a suite command is word-split without its path being expanded.
outside=$(outside_pants)
set +f; shopt -s nullglob globstar
all=$(suites)
set -f

if [ -n "$group" ]; then
  case $group in lint | test | slow) ;; *) usage "no group named $group" ;; esac
  all=$(awk -F'\t' -v group="$group" '$1 == group' <<<"$all")
  note=" (group: $group)"
else
  all=$(awk -F'\t' '$1 != "slow"' <<<"$all")
  note=""
fi

ask_pants() {
  local f must=() maybe=() seen=0
  for f in "$@"; do
    if [ "$f" = -- ]; then seen=1; elif [ $seen = 0 ]; then must+=("$f"); else maybe+=("$f"); fi
  done
  set -- "${must[@]}" "${maybe[@]}"
  command -v pants >/dev/null || {
    echo "tests/all.sh: no \`pants\` on the PATH, so the run is not narrowed." >&2
    widened="no \`pants\` on the PATH"; return; }
  # Pants writes its work directory into the tree it runs in unless told.
  affected=$(PANTS_WORKDIR=$state/pants pants dependents --transitive --closed "$@" </dev/null) || {
    widened="Pants gave no answer"; return; }
  while IFS= read -r f; do
    case $f in "" | *:*) ;; *) widened="Pants's answer cannot be read: $f"; return ;; esac
  done <<<"$affected"
  for f in "${must[@]}"; do placed "$f" || { widened=$f; return; }; done
}

if [ -n "$base" ]; then
  files=$(git -c core.quotepath=off diff --name-only --no-renames "$base...HEAD" 2>&1) || usage "git cannot diff $base...HEAD: $files"
  widened="" ask=() maybe=() affected=""
  while IFS= read -r f; do
    case $f in
      '' | archive/*) ;;
      pyproject.toml | uv.lock | pants.toml | justfile | tests/* | .github/*) widened=${widened:-$f} ;;
      # A research file a suite reads is in `docs/research/BUILD`; one that is
      # not changes nothing.
      docs/research/*)
        if [ -e "$f" ] || [ -L "$f" ]; then maybe+=("$f"); else widened=${widened:-$f}; fi ;;
      *.md) ;;
      *) if [ -e "$f" ] || [ -L "$f" ]; then ask+=("$f"); else widened=${widened:-$f}; fi ;;
    esac
  done <<<"$files"
  if [ -z "$widened" ] && [ $((${#ask[@]} + ${#maybe[@]})) -gt 0 ]; then
    ask_pants "${ask[@]}" -- "${maybe[@]}"
  fi
  if [ -z "$widened" ]; then
    narrowed=""
    while IFS=$'\t' read -r g c; do
      [ -n "$c" ] || continue
      if [ "$g" = lint ] || [ "$c" = "$runner_test" ] || [ "$c" = "$edges_test" ] ||
        [ "$c" = "$lock_test" ] || placed "$(suite_file "$c")"; then
        narrowed="$narrowed$g"$'\t'"$c"$'\n'
      fi
    done <<<"$all"
    all=${narrowed%$'\n'}
  else
    note="$note (widened: $widened)"
  fi
fi
selected=$(cut -f2 <<<"$all")

if [ "$list_only" = 1 ]; then [ -z "$selected" ] || printf '%s\n' "$selected"; exit 0; fi

total=$(grep -c . <<<"$selected")

run_suite() {
  local out
  if out=$($1 2>&1 </dev/null); then
    echo "PASS $1"
    echo "$1" >>"$state/passed"
  else
    echo "$1" >>"$state/failed"
    printf 'FAIL %s\n%s\n' "$1" "$out"
  fi
}

# Every selected `pants test <file>` suite, in one Pants call. Pants prints one
# line per suite (`✓ <file>:tests succeeded in 3s.`, `(cached locally)` when it
# did not run it, `✕ <file>:tests failed`) and, above a failure, that suite's
# output; those lines are the result of each suite.
run_pants() {
  local files=() flags=() s f line rc out="$state/pants.out"
  [ "$force" = 1 ] && flags+=(--force)
  for s in $1; do case $s in *.py) files+=("$s") ;; esac; done
  command -v pants >/dev/null || {
    echo "tests/all.sh: no \`pants\` on the PATH: the test suites run through it" >&2
    for s in "${files[@]}"; do echo "pants test $s" >>"$state/failed"; done
    pants_ran=0; return; }
  PANTS_WORKDIR=$state/pants PANTS_PROCESS_EXECUTION_LOCAL_PARALLELISM=$jobs \
    pants test "${flags[@]}" "${files[@]}" -- -m 'not slow' >"$out" 2>&1 </dev/null
  rc=$?
  while IFS= read -r line; do
    case $line in
      "✓ "*) f=${line#"✓ "}; f=${f%%:*}
        echo "PASS pants test $f"; echo "pants test $f" >>"$state/passed"
        case $line in *"(cached"*) echo "$f" >>"$state/cached" ;; esac ;;
      "✕ "*) f=${line#"✕ "}; f=${f%%:*}
        echo "FAIL pants test $f"; echo "pants test $f" >>"$state/failed" ;;
    esac
  done <"$out"
  if [ "$rc" -ne 0 ]; then
    # Above the result lines: each failed suite's output, or Pants's own error.
    grep -v '^[0-9:.]* \[INFO\]' "$out"
    # Pants's own error is a failed run; a Pants that was killed reported nothing.
    [ -s "$state/failed" ] || [ "$rc" -ge 128 ] || echo "pants test" >>"$state/failed"
  fi
}

touch "$state/passed" "$state/failed" "$state/cached"
pants_ran=1
plain="" pants_suites=""
while IFS= read -r suite; do
  [ -n "$suite" ] || continue
  case $suite in "pants test "*) pants_suites="$pants_suites${suite#pants test } " ;; *) plain="$plain$suite"$'\n' ;; esac
done <<<"$selected"
while IFS= read -r suite; do
  [ -n "$suite" ] || continue
  while [ "$(jobs -rp | wc -l)" -ge "$jobs" ]; do wait -n; done
  [ -s "$state/failed" ] && break
  run_suite "$suite" &
done <<<"$plain"
wait
[ -s "$state/failed" ] || [ -z "$pants_suites" ] || run_pants "$pants_suites"

passed=$(grep -c . "$state/passed")
failed=$(grep -c . "$state/failed")
cached=""
[ -z "$pants_suites" ] || [ "$pants_ran" = 0 ] || cached=", $(grep -c . "$state/cached") cached"
if [ "$failed" -gt 0 ]; then
  echo "$passed of $total suites passed, $failed failed: $(paste -sd';' "$state/failed")$cached$note"
  exit 1
fi
# Every suite must have said pass or fail; one that said neither was killed.
if [ "$passed" -ne "$total" ]; then
  echo "$passed of $total suites passed, the rest reported nothing$cached$note"
  exit 1
fi
echo "$passed of $total suites passed$cached$note"
