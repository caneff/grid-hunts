# Index line opener motifs

Opener ideas for index lines with no other rule, found on 2026-11-30.

**How the counts were made.** Every count is local. A throwaway script
enumerated only the line cells and checked sudoku distinctness among those
cells alone. No count here has been checked on a full 9x9 grid, and no layout
has been tested for uniqueness.

## The rule as a permutation

On a line of k cells, the digit in cell N is the position of the digit N. So
the line holds exactly 1 to k, and its fill is an involution. Each digit either
sits at its own index (a fixed point) or swaps places with one partner. The
fill counts by length are 1, 2, 4, 10, 26, 76, 232, 764 and 2620, the
involution numbers. These match the 764 and 2620 in
`2026-11-02-index-line-2x2-loop-opener.md`.

Two consequences follow:

- **Odd parity.** A line of odd length has an odd number of fixed points, so a
  line of length 3, 5, 7 or 9 always has at least one.
- **Short lines place small digits.** A 2-line is a 1-2 domino, and a 3-line
  holds 1, 2 and 3 with at least one of them fixed.

## Motifs that force something

| Motif | Local fills | What it forces |
|---|---|---|
| Two 5-lines crossing at r5c5, index i on both, i = 2, 3 or 4 | 20 | r5c5 = i |
| Two 5-lines crossing at index 1 on both (or 5 on both) | 102 | r5c5 = 1 (or 5) in 72 of 102; never 2 (or 4) |
| Full row r1 and full column c1, diamond on r1c1 for both | 435600 | r1c1 is never 2 or 3; it is 1 in 292560 |
| Three 3-lines in columns of r1-3, one per box, diamonds on top | 6 | No line is 123; the three lines are 132, 213 and 321 in some order |
| Two 3-lines sharing diamond r3c3, one along r3 and one down c3 | 6 | r3c3 = 1 in 4 of 6 |

**Same-index crossing.** Say the shared cell holds d at index i on both lines.
Then the digit i sits at index d on both lines. Worked case, i = 3 and d = 1:
the other three digits 2, 4 and 5 fill indices 2, 4 and 5 of each line. The
four cells beside r5c5 are indices 2 and 4 of both lines, all in box 5, so
four cells need distinct digits from 2, 4 and 5. Crossings at different
indices force much less: 19 to 96 fills, with every digit possible in r5c5.

**Full row and full column.** The row has 1 at column d, and the column has 1
at row d. For d = 2 or 3, both of those cells are in box 1.

**Three twin lines.** The index-p cells of the three lines share a row, so the
three fills differ at every index. Only 132, 213 and 321 can do that, as a
Latin square.

## Motifs that break

Each of these has 0 local fills, so none of them can be drawn:

- A plus of two 3-lines inside one box that cross at index 2. The centre must
  be 2, and the four ends then hold 1, 3, 1 and 3.
- Two 4-lines inside box 1 that share a diamond.
- A 3-line whose tail is another 3-line's diamond, all inside box 1.

## Global themes

**Lines as digit counters.** A line of length k holds each of 1 to k exactly
once and nothing higher. So for disjoint lines, each line of length at least d
holds exactly one d. If n_d is the number of such lines, the cells on no line
hold the digit d exactly 9 − n_d times. Two consequences:

- Lines that cover every cell without overlapping must be nine 9-lines.
- Nine disjoint 8-lines leave 9 cells, and those cells are the grid's 9s. The
  leftover cells must therefore be one per row, column and box. A ring of 8
  around each box centre fails that, because the centres share rows.

Overlapping lines cap a cell at the length of its shortest line.

**Whole rows as lines.** Checked on full 9x9 grids with a scratch CP-SAT model
(one worker, no repo model exists since #91 was dropped):

- All nine rows as index lines, diamonds on the left: solvable, and every cell
  keeps all 9 candidates. It is a base layer, not an opener.
- All nine rows plus column c1: solvable.
- All nine rows plus all nine columns: infeasible. Row lines make the grid
  symmetric under swapping column and digit, and column lines under swapping
  row and digit. Together they make the grid equal its transpose, and no
  sudoku does: a diagonal box would hold r,c and c,r with the same digit.

## With non-consecutive

Non-consecutive here means no two orthogonal neighbours differ by 1. Local
counts use only the line cells; a scratch script enumerated every orthogonal
path shape of each length.

- **No orthogonal line of length 2, 3 or 4 has a fill,** in any shape: 0 of 4,
  12 and 36 shapes. A short line needs at least one diagonal step. With king
  steps allowed, 4 of 8 two-cell shapes, 28 of 56 three-cell and 188 of 368
  four-cell shapes have a fill.
- **Every orthogonal 5-line is 35142 or 42513.** These are the only two fills
  even for a straight line, and a bend only removes fills. So the middle cell
  is 1 or 5, the 1 and the 5 sit next to each other at indices 2-3 or 3-4,
  and the 3 is on the diamond or the tail.
- **Four 5-line shapes have exactly one fill** (diamond first, up to symmetry):
  `r1c1 r1c2 r2c2 r2c1 r3c1` = 42513, `r1c1 r1c2 r2c2 r2c3 r1c3` = 35142,
  `r1c1 r1c2 r1c3 r2c3 r2c2` = 35142, `r1c2 r1c1 r2c1 r2c2 r2c3` = 42513.
- Straight lines keep 8 of 76 fills at length 6, 22 of 232 at 7, 74 of 764 at
  8 and 256 of 2620 at 9.

Full 9x9 grids with non-consecutive, on the scratch CP-SAT model (one worker):
solvable with a straight 5-line at r1c1-r1c5, with the first one-fill shape at
r1c1, and with a full 9-line on r1 or on r5.
