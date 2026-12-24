"""Check a lockout + halver board: the uniqueness status of its lines, and
whether each mark holds in every solution.

    uv run finders/halver_lockout/check.py BOARD [--marks FILE] [--time-limit S]

BOARD is a decoded 9x9 SudokuMaker document; its lockout lines are its type
407 lines, diamonds first and last. Any other constraint beside types 0 and 1,
or a cell marked `"given": true`, is refused rather than left unchecked
(spec #52); digits entered, never given, are not read. Marks, in
`halver_between`'s `marks.json` format, are deductions to check, never
constraints. Output is `halver_report.report`'s; `TIMEOUT` (60 s unless
`--time-limit`) is never read as held. Exits 0 when every mark held, 1
otherwise or when the board has no solution or no verdict, 2 on a board or
marks file that cannot be read, so a malformed input never exits like a
verdict.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rules

# isort: split
from halver_query import load_marks
from halver_report import report


def read_board(path):
    """The board's lockout lines; a ValueError naming what is wrong."""
    return rules.lines_alone(json.loads(path.read_text()))


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("board", type=Path)
    parser.add_argument("--marks", type=Path)
    parser.add_argument("--time-limit", type=float, default=60.0)
    args = parser.parse_args(argv)
    try:
        try:
            lines = read_board(args.board)
            board = rules.RuleModel(lines)
        except (OSError, ValueError, KeyError) as error:
            raise ValueError(f"{args.board}: {error}") from error
        marks = load_marks(args.marks, board.n) if args.marks else []
    except ValueError as error:
        print(f"check.py: {error}", file=sys.stderr)
        return 2
    return report(board, marks, args.time_limit)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
