# U-Bahn hybrid: `clingo` timed against `pysat-lazy` (2026-12-10, #223)

**Verdict: clingo wins at both 8x8 and 10x10** (#218, Q2: the default moves
only on a win at both sizes). Its median is 43.5 ms against 55.5 ms at 8x8
(1.28 times faster) and 97.8 ms against 123.0 ms at 10x10 (1.26 times).
`DEFAULT_ENGINE` is still `pysat-lazy`; Chris rules on it from this note.

## What ran

`time_engines.py` as squash-merged in `d15cb73` (run on the slice branch at
`c92adba`, whose file is the same), clingo 5.8.3, the two bar cases (a grid
for a seed with no condition), seeds 0:100, a 60 s limit, one engine at a time, one
process and one core each, `pysat-lazy` first:

    for engine in pysat-lazy clingo; do
      uv run finders/ubahn/time_engines.py run --engine $engine \
        --progress docs/research/2026-12-10-ubahn-clingo-timing/$engine.jsonl \
        --case 8x8 --case 10x10 --seeds 0:100 --timeout 60
    done
    uv run finders/ubahn/time_engines.py report --against pysat-lazy \
      docs/research/2026-12-10-ubahn-clingo-timing/pysat-lazy.jsonl \
      docs/research/2026-12-10-ubahn-clingo-timing/clingo.jsonl

## Load

A 32-core box with no other job of this run's beside it. The 1, 5 and 15
minute load averages:

| Engine | Start (EST) | Load at start | End | Load at end |
| --- | --- | --- | --- | --- |
| `pysat-lazy` | 13:33:27 | 0.60, 1.26, 2.01 | 13:33:47 | 0.72, 1.24, 1.98 |
| `clingo` | 13:33:47 | 0.72, 1.24, 1.98 | 13:34:03 | 0.86, 1.25, 1.97 |

## Times

| Case | Engine | Seeds | Found | Proven impossible | Timed out | Solves timed | Median ms | Mean ms | 90th ms | Max ms | Cuts | Conflicts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 8x8 | pysat-lazy | 100 | 100 | 0 | 0 | 100 | 55.5 | 63.5 | 85.8 | 120.6 | 86 | 0 |
| 10x10 | pysat-lazy | 100 | 100 | 0 | 0 | 100 | 123.0 | 138.0 | 195.8 | 325.1 | 86 | 0 |
| 8x8 | clingo | 100 | 100 | 0 | 0 | 100 | 43.5 | 44.7 | 52.2 | 73.9 | - | - |
| 10x10 | clingo | 100 | 100 | 0 | 0 | 100 | 97.8 | 104.5 | 143.5 | 167.9 | - | - |

| Case | Engine | `pysat-lazy` median ms | Engine median ms | Times faster than `pysat-lazy` |
| --- | --- | --- | --- | --- |
| 8x8 | clingo | 55.5 | 43.5 | 1.28 |
| 10x10 | clingo | 123.0 | 97.8 | 1.26 |

The report also prints "`clingo` is at least 2 times faster than `pysat-lazy`
at 8x8 and 10x10: no". That 2-times factor is #786's bar for taking the default
from CP-SAT; #218 asks only for a win, so it does not decide this one.

`pysat-lazy`'s medians here (55.5 and 123.0 ms) are close to the earlier 55 and
116 ms (`2026-10-10-u-bahn-optimization-queue.md`).

## What this does not cover

- One session and one run of 100 seeds per cell.
- A seed does not name the same grid on both engines, so each is timed on "a
  valid grid for this seed".
- Grid sampling with no condition only: no `classify`, no circles, no
  Battenberg markings.
