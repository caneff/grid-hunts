#!/usr/bin/env bash
# The run of record for the note beside it: every fixture on both engines,
# one process and one worker at a time, a progress file per engine and puzzle
# (a rerun skips the fixtures a file already holds for the same
# engine, limit, problem and, for cpsat, source commit: on another checkout
# commit pass `--source` of the recorded one, or the rows are timed again). From the repo root:
#   job-run --name uniqueness-engine-timing -- bash docs/research/2026-10-13-uniqueness-engine-timing/run.sh
# Check `uptime` first: nothing else should be running a solver.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
fx=$here/fixtures
t=$here/timings
tool=archive/finders/engine_timing/time_uniqueness.py
for engine in pysat-lazy cpsat; do
  uv run $tool run --puzzle isofill --engine $engine --limit 600 \
    --progress "$t/isofill-$engine.jsonl" "$fx"/isofill-*.json
  uv run $tool run --puzzle fillomino --engine $engine --limit 600 \
    --progress "$t/fillomino-$engine.jsonl" "$fx"/fillomino-*.json
done
