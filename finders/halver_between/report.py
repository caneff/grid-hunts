"""Report on Chris's board: the uniqueness status of its lines, and whether
each of his marks holds in every solution.

    uv run finders/halver_between/report.py [--marks FILE] [--time-limit S]

The lines are `board.json`'s. The marks (`marks.json` unless `--marks`) are
deductions to check, never constraints on the board. Output is
`halver_report.report`'s; `TIMEOUT` (60 s unless `--time-limit`) is never
read as held. Exits 0 when every mark held, 1 otherwise or when the board has
no solution or no verdict, 2 with the reason on a board or marks file it
cannot read.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rules

# isort: split
from halver_query import load_marks
from halver_report import report

HERE = Path(__file__).resolve().parent


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--marks", type=Path, default=HERE / "marks.json")
    parser.add_argument("--time-limit", type=float, default=60.0)
    args = parser.parse_args(argv)
    try:
        try:
            # load_lines names the path in its own ValueError.
            lines = rules.load_lines(HERE / "board.json")
        except OSError as error:  # its text already names the file
            raise ValueError(str(error)) from error
        except KeyError as error:
            raise ValueError(f"{HERE / 'board.json'}: {error}") from error
        board = rules.RuleModel(lines)
        marks = load_marks(args.marks, board.n)
    except ValueError as error:
        print(f"report.py: {error}", file=sys.stderr)
        return 2
    return report(board, marks, args.time_limit)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
