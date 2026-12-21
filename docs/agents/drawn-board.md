# Checking a board Chris drew

Chris draws a board and asks whether it holds. Answer that question, not a
nearby one. In the weekly verify pass of 2026-11-08, sessions answered a
different question four times in one hunt.

## As drawn

- **Hold everything he drew**: every mark, pink and green colour, digit,
  pencil mark, outside clue and corner set. Never drop one to make the board
  feasible.
- **Use the rule set he names and no other.** The **negative constraint**
  (`GLOSSARY.md`; he says "negative") is on only when he says so. Never
  toggle it to see what changes, and never add it back after a first answer.
- **Marks alone means marks alone.** Do not add digit logic when he asked
  about the marks. `nr_check.py` has no marks-only mode: write a board JSON
  that holds only his `marks` (and `outside`, if he named it) and run that.
  On a file that also holds digits, only the first output line
  (`marks alone feasible:`) leaves them out; the grid, status map and digit
  table after it do not.
- Here `marks` are the drawn marks of the Numbered Rooms board, not the
  glossary's **mark** (a pencilled deduction).

## Input shape

When Chris sends a picture of a drawn board, **ask him for the SudokuMaker
link** and run `nr_check.py` on it: it decodes the link (full or short, or a
file holding one), builds the board from it and prints that board first, so the
answer is checked against what was drawn and nobody retypes it:

```
uv run docs/research/2026-11-04-numbered-rooms-pro-battenburg/nr_check.py LINK_OR_FILE [negative] [pink=N] [green=N]
```

The reader is `finders/nr_link/nr_link.py`. It places the marks (`▚` symbols),
digits, centre pencil marks, outside clues and cell colours, and refuses with a
message naming anything else (an unknown constraint, corner pencil marks, a
colour that is neither pink nor green). A link holds colours as palette
indices, not colours: index 1 is read as pink and 5 as green (the app's default
palette), and `pink=N` / `green=N` change that. The output says which indices
it read.

A hand-written board JSON is the fallback only when no link exists, and the
reply says so. The JSON is the board `nr_check.py` reads (keys `marks`, `pink`,
`green`, `digits`, `pencils`, `outside`, `corners`; its docstring is the
source for them), and `board34.json` in the same folder is an example:

```
uv run docs/research/2026-11-04-numbered-rooms-pro-battenburg/nr_check.py BOARD_JSON [negative]
```

A link holds corner pencil marks per cell, not the `corners` sets (a digit in
one of several cells): `nr_check.py` refuses a link with corner pencil marks,
naming the cell, and a board with a corner set is the JSON fallback.
