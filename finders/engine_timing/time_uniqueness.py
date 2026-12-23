"""Time one uniqueness proof on two engines: CP-SAT flow and PySAT with lazy
connectivity cuts (#19). Run by hand, one engine at a time; no gate runs it
(its test, `test_time_uniqueness.py`, covers the recording and the reading).

    uv run finders/engine_timing/time_uniqueness.py run --puzzle fillomino \\
        --engine pysat-lazy --progress OUT.jsonl [--limit 600] FIXTURE.json...
    uv run finders/engine_timing/time_uniqueness.py report OUT.jsonl...

`run` proves each fixture on one engine, one process and one worker, and
appends one JSON line per proof to the progress file as it ends, so a kill
loses nothing; run again with the same file, it skips the fixtures the file
already holds. `report` reads the progress files and prints the tables, and
refuses (exit 1, naming the fixture) when two engines that both finished
disagree on a verdict or on the first grid.

The CP-SAT engine is the models in `caneff/sudokumaker-custom-constraints`,
loaded from a checkout of it (`--source`, default
`~/src/sudokumaker-custom-constraints`): `examples/fillomino/generate.py`
and `examples/isofill/verify.py`, on the reproducible one-worker
configuration `sudoku_kit.cpsat.solver(limit)` gives. Its limit applies to
each of its two solves; the PySAT engine's applies to both together.

A fixture: the JSON the other repo's `gen.json` files hold, `{"grid": ...,
"clues": [[r, c], ...]}` plus `"cap"` (fillomino, default the side) or
`"minDigit"` (isofill, default 0). Statuses: `unique`, `not_unique`,
`infeasible`, and `timeout`, which is no verdict.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# isort: split
import fillomino_sat
import isofill_sat
from lazy_search import Proof

DEFAULT_LIMIT = 600.0
PUZZLES = ("fillomino", "isofill")
MODEL_FILES = ("examples/fillomino/generate.py", "examples/isofill/verify.py")
# Not timed themselves, but the isofill model lives in the one `verify.py` imports.
MODEL_DEPENDENCIES = ("examples/_shared/isofill_model.py",)
ENGINE_NAMES = ("cpsat", "pysat-lazy")


class Fixture(NamedTuple):
    """One board and its givens. `low` is the lowest digit and `cap` the
    highest of a fillomino (None for an isofill, whose digits run `low` ..
    `low + size - 1`)."""

    puzzle: str
    name: str
    size: int
    low: int
    cap: int | None
    givens: dict


class Disagreement(Exception):
    """The rows cannot be read as one comparison: two finished engines
    disagree, or one run has two rows."""


def default_source():
    return Path.home() / "src" / "sudokumaker-custom-constraints"


def fixture_digest(fixture):
    """What the problem is, whatever the file is called: a resumed row is
    reused only when this is the same."""
    text = json.dumps(
        [
            fixture.puzzle,
            fixture.size,
            fixture.low,
            fixture.cap,
            sorted(fixture.givens.items()),
        ]
    )
    return hashlib.sha1(text.encode()).hexdigest()[:16]


def source_commit(source):
    """The checkout's HEAD, with `+dirty` when a model file differs from it.
    Refuses a checkout git cannot read: a row with no source is no record."""

    def git(*args):
        done = subprocess.run(
            ["git", "-C", str(source), *args], capture_output=True, text=True
        )
        if done.returncode:
            raise RuntimeError(
                f"git {' '.join(args)} in {source}: {done.stderr.strip()}"
            )
        return done.stdout.strip()

    head = git("rev-parse", "--short", "HEAD")
    dirty = git("status", "--porcelain", "--", *MODEL_FILES, *MODEL_DEPENDENCIES)
    return f"{head}+dirty" if dirty else head


def read_fixture(puzzle, path):
    path = Path(path)
    doc = json.loads(path.read_text())
    size = len(doc["grid"])
    givens = {(r, c): int(doc["grid"][r][c]) for r, c in doc["clues"]}
    if puzzle == "fillomino":
        return Fixture(puzzle, path.stem, size, 1, doc.get("cap", size), givens)
    return Fixture(puzzle, path.stem, size, doc.get("minDigit", 0), None, givens)


def _pysat_fillomino(fixture, limit):
    return fillomino_sat.uniqueness(
        fixture.size, fixture.cap, fixture.givens, time_limit=limit
    )


def _pysat_isofill(fixture, limit):
    return isofill_sat.uniqueness(
        fixture.size, fixture.low, fixture.givens, time_limit=limit
    )


def load_module(source, name, relative):
    """A module of a sudokumaker-custom-constraints checkout, loaded by
    path. Refuses a checkout that lacks it."""
    path = Path(source) / relative
    if not path.is_file():
        raise FileNotFoundError(f"{path} is not there; pass --source")
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    # The checkout's examples import `isofill_model` from examples/_shared,
    # which that repo puts on the path with an editable install.
    shared = str(Path(source) / "examples" / "_shared")
    sys.path.insert(0, shared)
    try:
        spec.loader.exec_module(loaded)
    finally:
        sys.path.remove(shared)
    return loaded


def cpsat_adapters(generate, verify, cpsat):
    """`{puzzle: call}` over the other repo's fillomino and isofill modules
    and `sudoku_kit.cpsat`, each call the very solves those models' own
    `unique` makes, with the grid kept."""

    def fillomino(fixture, limit):
        board = generate.Board.of(fixture.size, cap=fixture.cap)
        try:
            found = generate.solutions(board, fixture.givens, most=2, limit=limit)
        except TimeoutError:
            return Proof("timeout", None, None)
        if not found:
            return Proof("infeasible", None, None)
        grid = tuple(tuple(row) for row in found[0])
        return Proof("unique" if len(found) == 1 else "not_unique", grid, None)

    def isofill(fixture, limit):
        board = verify.Board.of(fixture.size, lo=fixture.low)
        m, x = verify.model(board, fixture.givens)
        try:
            first, is_unique = cpsat.solve_unique(m, x, limit, reproducible=True)
        except TimeoutError:
            return Proof("timeout", None, None)
        if first is None:
            return Proof("infeasible", None, None)
        grid = tuple(
            tuple(first[r, c] for c in range(fixture.size)) for r in range(fixture.size)
        )
        return Proof("unique" if is_unique else "not_unique", grid, None)

    return {"fillomino": fillomino, "isofill": isofill}


def load_cpsat(source):
    """The CP-SAT adapters over the models in a checkout of
    sudokumaker-custom-constraints."""
    from sudoku_kit import cpsat

    generate = load_module(source, "sm_fillomino_generate", MODEL_FILES[0])
    verify = load_module(source, "sm_isofill_verify", MODEL_FILES[1])
    return cpsat_adapters(generate, verify, cpsat)


ENGINES = {"pysat-lazy": {"fillomino": _pysat_fillomino, "isofill": _pysat_isofill}}


def run(engine, call, fixtures, limit, *, source, done=(), progress=None):
    """One engine on every fixture: a row per fixture, in order. A row in
    `done` is kept, and its fixture not proved again, only when it is the
    same engine, limit, problem (`fixture_digest`) and model `source`;
    `progress` is called with each new row."""
    rows = []
    for fixture in fixtures:
        digest = fixture_digest(fixture)
        same = [
            r
            for r in done
            if (r["fixture"], r["engine"], r["limit"], r["digest"], r["source"])
            == (fixture.name, engine, limit, digest, source)
        ]
        if same:
            rows.append(same[-1])
            continue
        load = os.getloadavg()[0]
        started = time.perf_counter()
        result = call(fixture, limit)
        seconds = time.perf_counter() - started
        rows.append(
            {
                "puzzle": fixture.puzzle,
                "fixture": fixture.name,
                "digest": digest,
                "engine": engine,
                "source": source,
                "status": result.status,
                "seconds": round(seconds, 3),
                "limit": limit,
                "grid": result.grid,
                "cuts": result.cuts,
                "load1": load,
            }
        )
        if progress:
            progress(rows[-1])
    return rows


def _by_fixture(rows):
    table = {}
    for row in rows:
        pair = table.setdefault(row["puzzle"], {}).setdefault(row["fixture"], {})
        if row["engine"] in pair:
            raise Disagreement(
                f"{row['puzzle']} {row['fixture']}: {row['engine']} is in the rows "
                f"twice (limits {pair[row['engine']]['limit']:g} and "
                f"{row['limit']:g}); keep one"
            )
        pair[row["engine"]] = row
    return table


def _cell(row):
    if row is None:
        return "not run"
    if row["status"] == "timeout":
        return f"timeout at {row['limit']:g} s"
    return f"{row['status']} {row['seconds']:g} s"


def _check(puzzle, name, pair):
    a, b = (pair.get(e) for e in ENGINE_NAMES)
    if a is None or b is None or "timeout" in (a["status"], b["status"]):
        return
    if a["digest"] != b["digest"]:
        raise Disagreement(
            f"{puzzle} {name}: the engines timed different problems "
            f"(digests {a['digest']} and {b['digest']}); time one again"
        )
    if a["status"] != b["status"]:
        raise Disagreement(
            f"{puzzle} {name}: cpsat says {a['status']}, pysat-lazy says {b['status']}"
        )
    # Two grids of a not-unique board are whichever each engine met first.
    if a["status"] == "unique" and json.dumps(a["grid"]) != json.dumps(b["grid"]):
        raise Disagreement(f"{puzzle} {name}: the first grids differ")


def _factor(pair):
    """`(text, number)`: how many times faster PySAT is, a lower bound when
    CP-SAT timed out, nothing when PySAT did."""
    a, b = (pair.get(e) for e in ENGINE_NAMES)
    if a is None or b is None or b["status"] == "timeout":
        return "-", None
    seconds = max(b["seconds"], 0.001)
    if a["status"] == "timeout":
        return f"> {a['limit'] / seconds:.0f}x", None
    ratio = a["seconds"] / seconds
    return f"{ratio:.1f}x", ratio


def report(rows):
    """The Markdown tables for a set of rows. Raises Disagreement before
    printing anything when two finished engines disagree."""
    table = _by_fixture(rows)
    for puzzle, fixtures in table.items():
        for name, pair in fixtures.items():
            _check(puzzle, name, pair)
    out = []
    for puzzle, fixtures in sorted(table.items()):
        sources = sorted(
            {r["source"] for p in fixtures.values() for r in p.values() if r["source"]}
        )
        out += [
            f"### {puzzle}",
            "",
            f"CP-SAT models at: {', '.join(sources) or 'not recorded'}.",
            "",
            "| fixture | CP-SAT flow | PySAT lazy cuts | cuts | PySAT faster by | load1 |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        numbers = []
        for name, pair in sorted(fixtures.items()):
            text, number = _factor(pair)
            if number is not None:
                numbers.append(number)
            sat = pair.get("pysat-lazy")
            loads = [r["load1"] for r in pair.values()]
            out.append(
                f"| {name} | {_cell(pair.get('cpsat'))} | {_cell(sat)} "
                f"| {sat['cuts'] if sat else '-'} | {text} | {max(loads):.1f} |"
            )
        out.append("")
        if numbers:
            plural = "" if len(numbers) == 1 else "s"
            out.append(
                f"median {statistics.median(numbers):.1f}x over {len(numbers)} "
                f"fixture{plural} where both engines finished."
            )
        else:
            out.append("no fixture where both engines finished.")
        out.append("")
    return "\n".join(out)


def _read_rows(paths):
    rows = []
    for path in paths:
        for number, line in enumerate(Path(path).read_text().splitlines(), 1):
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError as e:
                    raise SystemExit(f"{path}:{number}: not a JSON line: {e}") from e
    return rows


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    runp = sub.add_parser("run")
    runp.add_argument("--puzzle", choices=PUZZLES, required=True)
    runp.add_argument("--engine", choices=ENGINE_NAMES, required=True)
    runp.add_argument("--progress", type=Path, required=True)
    runp.add_argument("--limit", type=float, default=DEFAULT_LIMIT)
    runp.add_argument("--source", type=Path, default=default_source())
    runp.add_argument("fixtures", nargs="+", type=Path)
    rep = sub.add_parser("report")
    rep.add_argument("progress", nargs="+", type=Path)
    args = parser.parse_args(argv)

    if args.cmd == "report":
        try:
            print(report(_read_rows(args.progress)))
        except Disagreement as e:
            print(f"DISAGREEMENT: {e}", file=sys.stderr)
            return 1
        return 0

    source = None
    if args.engine == "cpsat":
        source = source_commit(args.source)
        calls = load_cpsat(args.source)
    else:
        calls = ENGINES[args.engine]
    fixtures = [read_fixture(args.puzzle, p) for p in args.fixtures]
    done = _read_rows([args.progress]) if args.progress.exists() else []

    def write(row):
        with args.progress.open("a") as out:
            out.write(json.dumps(row) + "\n")
        print(f"{row['fixture']}: {_cell(row)}", flush=True)

    run(
        args.engine,
        calls[args.puzzle],
        fixtures,
        args.limit,
        source=source,
        done=done,
        progress=write,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
