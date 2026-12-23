"""The two-stage isofill + greatest-line hunt on the hunt protocol
(`finders/hunt/protocol.py`).

    uv run finders/isofill_greatest/isofill_finder.py --board BOARD \\
        --out DIR --seeds START:END
    uv run finders/isofill_greatest/isofill_finder.py verify DIR
    uv run finders/isofill_greatest/isofill_finder.py summary DIR
    uv run finders/isofill_greatest/isofill_finder.py links DIR

BOARD is the opener (`board.py`). Each seed finds a target the opener plus
pool lines can make unique with the drawing rules relaxed (`joint.search`,
overlap `any`, first phases from the seed), then a minimal legal set of pool
lines for that target (`pack.pack`, `--overlap` `none` or `ends`).
`--trades`, `--min-lines` and `--triangle` steer which target stage 1 finds;
`--max-short` also caps the lines stage 2 records. A hunt starts by
computing the board's domain map (`domains.py`), which every solve of both
stages takes; `--domains FILE` reads a saved one instead.

A record names its whole board: `size`, the `opener` lines, the added
`lines`, the `grid`. `verify` and `links` read nothing else.

`verify` checks the grid on `rules.py` and the lines against the drawing
rules (a shared cell an end of both, each line crossed at most once), then
proves the board unique twice: a
fresh SAT solve holding the domain map of the record's opener (always
computed, never a `--domains` file), and the second proof
(`second_proof.py`, PySAT lazy cuts), which shares no code with the finder and
takes no domain map. A second proof that times out leaves the hit standing on
the SAT proof, and the record's `independent` field (`unique` or `timeout`;
absent under `--no-verify`) says which. Any other timeout rejects.

A link is `sm_template.json`, the SudokuMaker document with the isofill and
greatest-line components (from `examples/isofill` and
`examples/greatest-line` of sudokumaker-custom-constraints), with this
board's lines and size and no digits.
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))

# isort: split
from board import (
    board_doc,
    cell_name,
    check_sharing,
    connected,
    drawn,
    neighbours,
    parse_cell,
    read_board,
)
from dedupe import IDENTITY
from domains import board_domains
from driver import run
from joint import Joint, add_pool_args, pool_and_domains, search, seed_phases, steer
from line_pool import crossed_twice
from pack import pack
from protocol import Empty, Verdict
from rules import violations
from sat_model import SatIsofill
from second_proof import check as second_proof

TEMPLATE = HERE / "sm_template.json"
RULES = (
    "ISOFILL: Divide the grid into {n} regions, each with {n} orthogonally "
    "connected cells. Every cell in a region should contain the same digit. All "
    "of the digits 0-{top} must appear in the grid.\n"
    "GREATEST LINE: Along each line, exactly one cell is greater than the sum "
    "of any two other cells on that line."
)


def _names(lines):
    return [[cell_name(c) for c in line] for line in lines]


def _opener_key(n, opener):
    return n, tuple(tuple(line) for line in opener)


def _stroke(line):
    """The cells one pen stroke visits to draw `line`: along it, going back
    over it to reach a branch."""
    if not connected(line):
        return list(line)
    cells = set(line)
    seen, out, length = set(), [], 0

    def walk(c):
        nonlocal length
        seen.add(c)
        out.append(c)
        length = len(out)
        for q in neighbours(c):
            if q in cells and q not in seen:
                walk(q)
                out.append(c)

    walk(drawn(line)[0])
    return out[:length]


class IsofillFinder:
    # The opener breaks the board's symmetries.
    symmetry = IDENTITY

    def __init__(self, board=None, args=None):
        self.args = args
        self.check_time_limit = args.check_time_limit
        self.time_limit = args.time_limit
        self.config = None
        # Computed domain maps by opener, for `verify`.
        self.opener_domains = {}
        if board is None:
            return
        self.n, self.opener = read_board(board)
        self.pool, self.diag, self.domains = pool_and_domains(args, self.n, self.opener)
        if args.domains is None:
            self.opener_domains[_opener_key(self.n, self.opener)] = self.domains
        # A computed map is not config: a pair timing out would change it and
        # refuse a resume.
        self.config = {
            **board_doc(self.n, self.opener),
            **{k: v for k, v in vars(args).items() if k not in ("board", "domains")},
            "domains": None
            if args.domains is None
            else {cell_name(c): sorted(v) for c, v in sorted(self.domains.items())},
        }

    def _log(self, record):
        print(json.dumps(record)[:300], file=sys.stderr, flush=True)

    def propose(self, rng):
        a = self.args
        first = Joint(self.n, self.opener, self.pool, self.diag, "any", self.domains)
        steer(first, a.min_lines, a.max_short, a.triangle)
        seed_phases(first, rng)
        end = search(
            first,
            self.opener,
            rounds=a.rounds,
            time_limit=self.time_limit,
            log=self._log,
            trade_cuts=a.trades,
            shrink=False,
        )
        if end.status == "none":
            return Empty("no target: no lines from the pool make any grid unique")
        if end.status != "hit":
            return _empty(end, "stage 1")
        packed = pack(
            self.n,
            self.opener,
            self.pool,
            self.diag,
            end.grid,
            overlap=a.overlap,
            domains=self.domains,
            max_short=a.max_short,
            rounds=a.rounds,
            time_limit=self.time_limit,
            log=self._log,
        )
        if packed.status == "none":
            return Empty("no legal set of lines for the target")
        if packed.status != "hit":
            return _empty(packed, "stage 2")
        return {
            "size": self.n,
            "opener": self.opener,
            "lines": list(packed.lines),
            "grid": packed.grid,
        }

    def verify(self, candidate):
        n, grid = candidate["size"], candidate["grid"]
        lines = [*candidate["opener"], *candidate["lines"]]
        broken = violations(grid, lines)
        if broken:
            return Verdict(False, broken[0])
        try:
            check_sharing(lines)
        except ValueError as e:
            return Verdict(False, f"drawing rules: {e}")
        crossed = crossed_twice(lines)
        if crossed:
            return Verdict(
                False,
                f"drawing rules: the line from {cell_name(crossed[0])} is crossed twice",
            )
        key = _opener_key(n, candidate["opener"])
        if key not in self.opener_domains:
            self.opener_domains[key] = board_domains(n, candidate["opener"])
        board = SatIsofill(n, lines, self.opener_domains[key])
        sat = board.second_to(grid, self.time_limit).status
        if sat != "unique":
            return Verdict(False, f"SAT engine: {sat}")
        proof = second_proof(n, lines, self.check_time_limit)
        if proof.status == "timeout":
            candidate["independent"] = "timeout"
            return Verdict(
                True,
                "second proof timed out: uniqueness rests on the SAT engine alone",
            )
        if proof.status != "unique":
            return Verdict(False, f"second proof: {proof.status}")
        if proof.first != grid:
            return Verdict(False, "second proof: its grid is not the hit's")
        candidate["independent"] = "unique"
        return Verdict(True)

    def record(self, candidate):
        record = {
            "size": candidate["size"],
            "opener": _names(candidate["opener"]),
            "lines": _names(candidate["lines"]),
            "grid": ["".join(map(str, row)) for row in candidate["grid"]],
        }
        if "independent" in candidate:
            record["independent"] = candidate["independent"]
        return record

    def candidate_from_record(self, record):
        return {
            "size": record["size"],
            **{
                part: [
                    tuple(parse_cell(name) for name in line) for line in record[part]
                ]
                for part in ("opener", "lines")
            },
            "grid": tuple(tuple(map(int, row)) for row in record["grid"]),
        }

    def key(self, candidate):
        return tuple(v for row in candidate["grid"] for v in row)

    def describe_hit(self, record):
        n = record["size"]
        added = " ".join("-".join(line) for line in record["lines"])
        proof = {
            "unique": "proved on the second proof too",
            "timeout": "SAT engine only, second proof timed out",
        }.get(record.get("independent"), "second proof not run")
        return (
            f"{n}x{n}, {len(record['opener'])} opener lines +"
            f" {len(record['lines'])} added ({added}); {proof}"
        )

    def link_document(self, candidate):
        n = candidate["size"]
        lines = [*candidate["opener"], *candidate["lines"]]
        doc = json.loads(TEMPLATE.read_text())
        puzzle = doc["puzzle"]
        puzzle.update(
            name=f"Isofill greatest lines {n}x{n}",
            comment=RULES.format(n=n, top=n - 1),
            width=n,
            height=n,
            maxDigit=n - 1,
            cells=[{} for _ in range(n * n)],
        )
        _, _, greatest, cosmetic = puzzle["constraints"]
        greatest["input"]["groups"] = [
            {"cells": [r * n + c for r, c in line], "value": ""} for line in lines
        ]
        cosmetic["lines"] = [
            [{"x": c + 0.5, "y": r + 0.5} for r, c in _stroke(line)] for line in lines
        ]
        return doc


def _empty(end, stage):
    """The Empty of a stage that ran out: `end` is an `Outcome` or `Packed`
    of status `timeout` or `rounds`."""
    if end.status == "timeout":
        return Empty(f"timeout: {stage}, {end.what}")
    return Empty(f"budget: {stage} used all its rounds")


def main(argv):
    if argv[:1] in (["summary"], ["links"]):
        return run(IsofillFinder(args=_parser().parse_args([])), argv)
    own, rest = _parser().parse_known_args(argv)
    if own.overlap == "any":
        print(
            "isofill_finder: --overlap any draws lines the rules forbid",
            file=sys.stderr,
        )
        return 2
    if rest[:1] == ["verify"]:
        return run(IsofillFinder(args=own), rest)
    if own.board is None:
        print("isofill_finder: a hunt needs --board", file=sys.stderr)
        return 2
    return run(IsofillFinder(own.board, own), rest)


def _parser():
    p = argparse.ArgumentParser(prog="isofill_finder", add_help=False)
    p.add_argument("--board", type=Path)
    add_pool_args(p)
    p.add_argument("--trades", action="store_true")
    p.add_argument("--min-lines", type=int)
    p.add_argument("--max-short", type=int)
    p.add_argument("--triangle", type=int)
    p.add_argument("--rounds", type=int, default=100000)
    p.add_argument("--time-limit", type=float, default=600.0)
    p.add_argument("--check-time-limit", type=float, default=600.0)
    return p


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
