# Uniqueness proofs: CP-SAT flow against PySAT lazy cuts (#19)

One uniqueness proof per fixture, timed on two engines: the CP-SAT flow models
of `caneff/sudokumaker-custom-constraints` (`examples/fillomino/generate.py`,
`examples/isofill/verify.py`) and PySAT with CaDiCaL and lazy connectivity cuts
(`finders/engine_timing/`). Fixtures are in `fixtures/`, one JSON row per run
in `timings/`, and `run.sh` is the run of record.

## Answer

- **Fillomino: PySAT lazy cuts is faster**, by a median of 118.8x over 44
  fixtures (9x9, both finished on every one; the range is 29.5x to 2785.9x).
- **Isofill: PySAT lazy cuts is faster**, 9.0x on `gen.json` (15.3 s against
  1.7 s) and 135.8x on `gen_24g.json` (304.9 s against 2.2 s). Two fixtures
  are too few for a median: the factor grows with how hard CP-SAT finds the
  board.
- Both engines' verdicts agree on every fixture where both finished (`report`
  refuses otherwise), and each engine's uniqueness call is checked against
  brute force on small boards (fillomino 3x3: 38 grids) by the suites in
  `finders/engine_timing/`.

## How it was run

- One worker per engine (`reproducible` CP-SAT: one worker, seed 0; PySAT is
  single-threaded). The box has 32 logical cores and was shared: the `load1`
  column is the 1-minute load average read when the row ran, the larger of the
  pair's two. It ran 4 to 8 on the rows below, never idle.
- Limit 600 s. For CP-SAT it applies to **each of its two solves** (find one
  grid, then exclude it), so a `unique` row can read more than 600 s in total;
  the PySAT limit covers both its solves together. A run that hits its limit
  is a `timeout` and is never a verdict.
- Fillomino CP-SAT rows were timed on `sudokumaker-custom-constraints` at
  `71a42f6`. That repo's fillomino model has not changed since (the later
  commits generalise the board to a width and a height; the region-id bound
  `side*side-1` became `len(cells)-1`, the same number on a square), so they
  were not re-timed.
- The isofill CP-SAT rows were **re-timed** at `59f43e30`: the model changed
  after the first run (the region's root is pinned to the digit's first cell).
  The first run on the old model read `unique` at 660.9 s on `gen.json` and a
  timeout on `gen_24g.json`; the table below is the run on the current model.
  The adapter was also updated to that repo's `Board.of` signatures.
- PySAT rows were not re-timed: the PySAT engines do not read the other repo.
  Their `load1` is the 1-minute load of the run.

## Tables

These are the output of
`uv run finders/engine_timing/time_uniqueness.py report timings/*.jsonl`,
checked by `test_readme_tables_are_the_report_of_the_committed_rows`.

### fillomino

CP-SAT models at: 71a42f6.

| fixture | CP-SAT flow | PySAT lazy cuts | cuts | PySAT faster by | load1 |
| --- | --- | --- | --- | --- | --- |
| fillomino-baseline-9x9-cap12-seed10 | unique 1.007 s | unique 0.023 s | 193 | 43.8x | 4.4 |
| fillomino-baseline-9x9-cap12-seed11 | unique 3.548 s | unique 0.051 s | 477 | 69.6x | 4.4 |
| fillomino-baseline-9x9-cap12-seed13 | unique 35.129 s | unique 0.041 s | 428 | 856.8x | 4.4 |
| fillomino-baseline-9x9-cap12-seed14 | unique 5.045 s | unique 0.024 s | 348 | 210.2x | 4.4 |
| fillomino-baseline-9x9-cap12-seed16 | unique 1.138 s | unique 0.024 s | 298 | 47.4x | 4.4 |
| fillomino-baseline-9x9-cap12-seed17 | unique 2.288 s | unique 0.051 s | 628 | 44.9x | 4.4 |
| fillomino-baseline-9x9-cap12-seed18 | unique 4.087 s | unique 0.071 s | 744 | 57.6x | 4.4 |
| fillomino-baseline-9x9-cap12-seed20 | unique 1.827 s | unique 0.035 s | 317 | 52.2x | 4.4 |
| fillomino-baseline-9x9-cap12-seed3 | unique 2.024 s | unique 0.037 s | 372 | 54.7x | 4.4 |
| fillomino-baseline-9x9-cap12-seed4 | unique 3.472 s | unique 0.051 s | 551 | 68.1x | 4.5 |
| fillomino-baseline-9x9-cap12-seed5 | unique 3.178 s | unique 0.046 s | 462 | 69.1x | 4.5 |
| fillomino-baseline-9x9-cap12-seed8 | unique 1.631 s | unique 0.042 s | 469 | 38.8x | 4.8 |
| fillomino-baseline-9x9-cap12-seed9 | unique 5.727 s | unique 0.037 s | 442 | 154.8x | 4.8 |
| fillomino-baseline-9x9-cap9-seed1 | unique 2.634 s | unique 0.018 s | 300 | 146.3x | 5.1 |
| fillomino-baseline-9x9-cap9-seed10 | unique 4.247 s | unique 0.02 s | 207 | 212.3x | 5.1 |
| fillomino-baseline-9x9-cap9-seed18 | unique 0.767 s | unique 0.026 s | 318 | 29.5x | 5.1 |
| fillomino-baseline-9x9-cap9-seed20 | unique 0.693 s | unique 0.014 s | 144 | 49.5x | 5.1 |
| fillomino-baseline-9x9-cap9-seed3 | unique 4.037 s | unique 0.022 s | 414 | 183.5x | 5.1 |
| fillomino-baseline-9x9-cap9-seed5 | unique 58.503 s | unique 0.021 s | 200 | 2785.9x | 5.1 |
| fillomino-seed03 | unique 6.761 s | unique 0.03 s | 352 | 225.4x | 5.5 |
| fillomino-seed03-drop1 | not_unique 2.245 s | not_unique 0.025 s | 294 | 89.8x | 5.5 |
| fillomino-seed04 | unique 16.724 s | unique 0.139 s | 1379 | 120.3x | 7.2 |
| fillomino-seed04-drop1 | not_unique 26.544 s | not_unique 0.132 s | 1655 | 201.1x | 5.5 |
| fillomino-seed05 | unique 1.999 s | unique 0.029 s | 310 | 68.9x | 6.6 |
| fillomino-seed05-drop1 | not_unique 2.446 s | not_unique 0.014 s | 137 | 174.7x | 6.7 |
| fillomino-seed06 | unique 3.667 s | unique 0.025 s | 365 | 146.7x | 6.4 |
| fillomino-seed06-drop1 | not_unique 3.703 s | not_unique 0.034 s | 473 | 108.9x | 6.6 |
| fillomino-seed07 | unique 2.112 s | unique 0.018 s | 301 | 117.3x | 6.3 |
| fillomino-seed07-drop1 | not_unique 2.385 s | not_unique 0.016 s | 233 | 149.1x | 6.4 |
| fillomino-seed08 | unique 0.838 s | unique 0.018 s | 243 | 46.6x | 5.9 |
| fillomino-seed08-drop1 | not_unique 7.266 s | not_unique 0.011 s | 115 | 660.5x | 6.3 |
| fillomino-seed09 | unique 2.372 s | unique 0.033 s | 383 | 71.9x | 5.7 |
| fillomino-seed09-drop1 | not_unique 4.043 s | not_unique 0.042 s | 512 | 96.3x | 5.9 |
| fillomino-seed10 | unique 19.948 s | unique 0.015 s | 261 | 1329.9x | 5.0 |
| fillomino-seed10-drop1 | not_unique 26.63 s | not_unique 0.012 s | 194 | 2219.2x | 5.7 |
| fillomino-seed11 | unique 3.138 s | unique 0.022 s | 379 | 142.6x | 4.4 |
| fillomino-seed11-drop1 | not_unique 5.05 s | not_unique 0.027 s | 415 | 187.0x | 4.5 |
| fillomino-seed12 | unique 1.351 s | unique 0.016 s | 160 | 84.4x | 4.4 |
| fillomino-seed12-drop1 | not_unique 2.027 s | not_unique 0.008 s | 64 | 253.4x | 4.4 |
| fillomino-seed13 | unique 3.177 s | unique 0.014 s | 222 | 226.9x | 4.4 |
| fillomino-seed13-drop1 | not_unique 5.171 s | not_unique 0.028 s | 274 | 184.7x | 4.4 |
| fillomino-seed14 | unique 1.533 s | unique 0.03 s | 365 | 51.1x | 4.4 |
| fillomino-seed14-drop1 | not_unique 2.118 s | not_unique 0.022 s | 309 | 96.3x | 4.4 |
| fillomino-shipped-gen | unique 3.646 s | unique 0.018 s | 303 | 202.6x | 4.4 |

median 118.8x over 44 fixtures where both engines finished.

### isofill

CP-SAT models at: 59f43e30.

| fixture | CP-SAT flow | PySAT lazy cuts | cuts | PySAT faster by | load1 |
| --- | --- | --- | --- | --- | --- |
| isofill-gen | unique 15.289 s | unique 1.697 s | 2312 | 9.0x | 8.2 |
| isofill-gen_24g | unique 304.864 s | unique 2.245 s | 2455 | 135.8x | 8.0 |

median 72.4x over 2 fixtures where both engines finished.
