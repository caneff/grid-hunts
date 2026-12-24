"""The two-stage hunt on the hunt protocol (`isofill_finder.py`): a 5x5 board
with one opener line is hunted, its records name the whole board, `verify DIR`
passes them and rejects a record with its added lines gone, and `summary DIR`
and `links DIR` report them. A link carries the board and no digits.

    uv run pytest finders/isofill_greatest/test_isofill_finder.py
"""

import contextlib
import itertools
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))

# isort: split
import domains
import isofill_finder
import short_link
from board import parse_cell
from cli_checks import read_jsonl, run_cli
from isofill_finder import IsofillFinder, _parser
from joint import pool_and_domains
from model import IsofillModel, RuleCheck

FINDER = HERE / "isofill_finder.py"
N = 5
OPENER = [["r1c1", "r2c1", "r3c1"]]


def cells(lines):
    return [[parse_cell(name) for name in line] for line in lines]


def succeed(*args):
    run = run_cli(FINDER, *args)
    assert run.returncode == 0, f"{args}: {run.stderr[-2000:]}"
    return run.stdout


def check_records(records):
    """Each record is a whole board: opener and added lines make its grid the
    only grid, proved on CP-SAT."""
    assert records, "the hunt found nothing"
    for record in records:
        assert (record["size"], record["opener"]) == (N, OPENER), record
        grid = tuple(tuple(map(int, row)) for row in record["grid"])
        lines = cells(record["opener"] + record["lines"])
        proof = IsofillModel(N, lines).check(60)
        assert (proof.status, proof.first) == ("unique", grid), proof
        assert record["independent"] == "unique", record


def check_verify(out, records):
    succeed("verify", out)
    verdicts = read_jsonl(out / "verified.jsonl")[1:]
    assert [v["ok"] for v in verdicts] == [True] * len(records), verdicts
    # The opener alone does not fix the grid, so a record that lost its added
    # lines is rejected.
    bare = [{**records[0], "lines": []}, *records[1:]]
    saved = (out / "examples.jsonl").read_text()
    (out / "examples.jsonl").write_text("".join(json.dumps(r) + "\n" for r in bare))
    succeed("verify", out)
    first = read_jsonl(out / "verified.jsonl")[1]
    assert not first["ok"] and "not_unique" in first["reason"], first
    # A grid that breaks the rules is rejected by `rules.py`, which names the
    # broken one; a line drawn twice keeps the grid unique and breaks the
    # drawing rules.
    rows = records[0]["grid"]
    other = next(d for d in "01234" if d != rows[0][0])
    broken = {**records[0], "grid": [other + rows[0][1:], *rows[1:]]}
    doubled = {**records[0], "lines": records[0]["lines"] + records[0]["lines"][:1]}
    for record, reason in ((broken, "digit "), (doubled, "drawing rules")):
        (out / "examples.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in [record, *records[1:]])
        )
        succeed("verify", out)
        first = read_jsonl(out / "verified.jsonl")[1]
        assert not first["ok"] and first["reason"].startswith(reason), first
    (out / "examples.jsonl").write_text(saved)
    succeed("verify", out)


def check_timeouts(out, records):
    """The second proof out of time leaves a hit standing on the SAT proof, and says so;
    the SAT proof out of time rejects it."""
    succeed("verify", out, "--check-time-limit", "0")
    verdicts = read_jsonl(out / "verified.jsonl")[1:]
    assert all(v["ok"] and "second proof timed out" in v["reason"] for v in verdicts), (
        verdicts
    )
    succeed("verify", out, "--time-limit", "0")
    verdicts = read_jsonl(out / "verified.jsonl")[1:]
    assert [(v["ok"], v["reason"]) for v in verdicts] == [
        (False, "SAT engine: timeout")
    ] * len(records), verdicts
    succeed("verify", out)


def check_branch_is_drawn():
    """A T is one stroke that steps only between neighbours and visits every
    cell of the line."""
    tee = [(0, 0), (0, 1), (0, 2), (1, 1), (2, 1)]
    finder = IsofillFinder(args=_parser().parse_args([]))
    doc = finder.link_document({"size": N, "opener": [tee], "lines": []})
    (drawn,) = [c for c in doc["puzzle"]["constraints"] if c["type"] == 2000]
    points = [(int(p["y"]), int(p["x"])) for p in drawn["lines"][0]]
    assert set(points) == set(tee), points
    for a, b in itertools.pairwise(points):
        assert abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1, points


def check_refuses_overlap_any(board, out):
    run = run_cli(
        FINDER, "--board", board, "--out", out, "--seeds", "0:1", "--overlap", "any"
    )
    assert run.returncode == 2 and "--overlap any" in run.stderr, run.stderr[-500:]
    assert not out.exists()


def check_summary(out, records):
    text = succeed("summary", out)
    for record in records:
        added = " ".join("-".join(line) for line in record["lines"])
        assert added in text, (added, text)
    assert text.count("proved on the second proof too") == len(records), text
    assert f"{N}x{N}, 1 opener lines" in text, text


def check_summary_follows_verify(tmp, board, out, records):
    """`summary DIR` reads what the latest `verify DIR` learned, in both
    directions, and `examples.jsonl` is never rewritten (#316)."""
    proved, timed_out = "proved on the second proof too", "second proof timed out"
    examples = (out / "examples.jsonl").read_bytes()
    succeed("verify", out, "--check-time-limit", "0")
    verdicts = read_jsonl(out / "verified.jsonl")[1:]
    assert [v["verified_record"]["independent"] for v in verdicts] == ["timeout"] * len(
        records
    ), verdicts
    text = succeed("summary", out)
    assert text.count(timed_out) == len(records) and proved not in text, text
    succeed("verify", out)
    text = succeed("summary", out)
    assert text.count(proved) == len(records) and timed_out not in text, text
    assert (out / "examples.jsonl").read_bytes() == examples
    # A verified.jsonl from before the change still gives a summary.
    lines = read_jsonl(out / "verified.jsonl")
    old = [lines[0]] + [
        {k: v for k, v in line.items() if k != "verified_record"} for line in lines[1:]
    ]
    (out / "verified.jsonl").write_text("".join(json.dumps(x) + "\n" for x in old))
    text = succeed("summary", out)
    assert text.count(proved) == len(records), text  # examples' own record
    succeed("verify", out)
    # A `--no-verify` hunt, then `verify DIR`; and a hunt with the second proof
    # timed out as it ran, then `verify DIR` at the default limit.
    for name, extra in (
        ("late", ["--no-verify"]),
        ("slow", ["--check-time-limit", "0"]),
    ):
        other = Path(tmp) / name
        succeed("--board", board, "--out", other, "--seeds", "0:2", *extra)
        text = succeed("summary", other)
        assert proved not in text, text
        succeed("verify", other)
        text = succeed("summary", other)
        assert proved in text and "second proof not run" not in text, text
        assert timed_out not in text, text
        verdicts = read_jsonl(other / "verified.jsonl")[1:]
        assert all(v["verified_record"]["independent"] == "unique" for v in verdicts)


def check_links(out, records, fake):
    succeed("links", out)
    links = sorted((out / "links").glob("*.txt"))
    assert len(links) == len(records), links
    docs = [
        short_link.fake_doc(fake, link.read_text().strip())["puzzle"] for link in links
    ]
    boards = []
    for doc in docs:
        assert (doc["width"], doc["height"], doc["maxDigit"]) == (N, N, N - 1), doc
        assert doc["cells"] == [{}] * N * N, "a link must carry no digits"
        names = [
            c["name"]
            for constraint in doc["constraints"]
            for c in constraint.get("definition", {}).get("components", [])
        ]
        assert names == ["IsofillComponent", "GreatestLineComponent"], names
        (greatest,) = [c for c in doc["constraints"] if "groups" in c.get("input", {})]
        (drawn,) = [c for c in doc["constraints"] if c["type"] == 2000]
        groups = [sorted(g["cells"]) for g in greatest["input"]["groups"]]
        strokes = [
            sorted({int(p["y"]) * N + int(p["x"]) for p in line})
            for line in drawn["lines"]
        ]
        assert strokes == groups, (strokes, groups)
        boards.append(groups)
    wanted = [
        [sorted(r * N + c for r, c in line) for line in cells(x["opener"] + x["lines"])]
        for x in records
    ]
    assert sorted(boards) == sorted(wanted), (boards, wanted)


@contextlib.contextmanager
def domain_runs(answer):
    """`cell_domains` replaced by `answer(n, lines)`, yielding the boards it
    was asked about."""
    real, asked = domains.cell_domains, []

    def fake(n, lines, *args, **kwargs):
        asked.append((n, [list(line) for line in lines]))
        return answer(n, lines), []

    domains.cell_domains = fake
    try:
        yield asked
    finally:
        domains.cell_domains = real


def check_map_by_default(tmp):
    """Without `--domains` the map is computed from the board; with it, the
    file is read and nothing is computed."""
    opener = cells(OPENER)
    only_zero = {(0, 0): {0}}
    with domain_runs(lambda n, lines: only_zero) as asked:
        _, _, got = pool_and_domains(_parser().parse_args([]), N, opener)
        assert (got, asked) == (only_zero, [(N, opener)]), (got, asked)
        path = Path(tmp) / "map.json"
        path.write_text(json.dumps({"domains": {"r1c1": [1]}}))
        args = _parser().parse_args(["--domains", str(path)])
        _, _, got = pool_and_domains(args, N, opener)
        assert (got, len(asked)) == ({(0, 0): {1}}, 1), (got, asked)


def check_hunt_reuses_its_map(board, record):
    """A hunt computes its map once: `verify` of its own opener takes it."""
    args = _parser().parse_args([])
    with domain_runs(lambda n, lines: {}) as asked:
        finder = IsofillFinder(board, args)
        verdict = finder.verify(finder.candidate_from_record(record))
    assert verdict.ok and len(asked) == 1, (verdict, asked)


def check_verify_takes_the_map(record, tmp):
    """`verify`'s SAT proof holds the map of the record's opener (not of its
    added lines, and not a `--domains` file). A map that pins every cell to the
    grid makes SAT call a bare opener unique, so the second proof, which takes no map,
    is what rejects it."""
    grid = record["grid"]
    pinned = {(r, c): {int(v)} for r, row in enumerate(grid) for c, v in enumerate(row)}
    bare = {**record, "lines": []}
    stray = Path(tmp) / "stray.json"
    stray.write_text(json.dumps({"domains": {"r1c1": []}}))
    for flags in ([], ["--domains", str(stray)]):
        finder = IsofillFinder(args=_parser().parse_args(flags))
        with domain_runs(lambda n, lines: pinned) as asked:
            verdicts = [
                finder.verify(finder.candidate_from_record(r)) for r in (record, bare)
            ]
        assert asked == [(N, cells(OPENER))], asked
        assert [v.reason for v in verdicts] == ["", "second proof: not_unique"], (
            verdicts
        )


def check_witness_must_be_the_hit(record):
    """A second proof that calls the board unique with another grid rejects
    the hit: the two engines disagree about which grid it is."""
    other = tuple(tuple(map(int, row)) for row in reversed(record["grid"]))
    real = isofill_finder.second_proof
    isofill_finder.second_proof = lambda n, lines, limit: RuleCheck("unique", other)
    try:
        finder = IsofillFinder(args=_parser().parse_args([]))
        verdict = finder.verify(finder.candidate_from_record(record))
    finally:
        isofill_finder.second_proof = real
    assert not verdict.ok and "not the hit's" in verdict.reason, verdict


def test_isofill_finder():
    check_branch_is_drawn()
    with tempfile.TemporaryDirectory() as tmp, short_link.fake_mint() as fake:
        board = Path(tmp) / "board.json"
        board.write_text(json.dumps({"size": N, "lines": OPENER}))
        out = Path(tmp) / "hunt"
        check_refuses_overlap_any(board, out)
        succeed("--board", board, "--out", out, "--seeds", "0:4")
        records = read_jsonl(out / "examples.jsonl")
        check_records(records)
        # A computed map is not part of the config a resume must match.
        config = json.loads((out / "run.json").read_text())["config"]
        assert config["domains"] is None, config
        check_map_by_default(tmp)
        check_verify_takes_the_map(records[0], tmp)
        check_hunt_reuses_its_map(board, records[0])
        check_witness_must_be_the_hit(records[0])
        check_verify(out, records)
        check_timeouts(out, records)
        check_summary(out, records)
        check_summary_follows_verify(tmp, board, out, records)
        check_links(out, records, fake)
