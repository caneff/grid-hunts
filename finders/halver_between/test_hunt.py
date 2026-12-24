"""The hunt end to end, through the hunt-protocol driver (spec #39 seam 1): a
one-seed hunt on Chris's board, its hit's link and `verify`, and a seed that
finds nothing, summarised as "none found", never as a proof.

A slow test, outside the gate: `just test-slow` runs it (its `slow` mark),
since a full 9x9 hunt and its backtracking verify depend on the box's load.
Its time on one core is in the decision log. The gate's
`test_spec_39_e2e.py` covers the same hit's record, link and `verify` on a
recorded hit, without a hunt.
"""

import sys
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))

# isort: split
import hunt
import rules
import short_link
from cli_checks import read_jsonl, run_cli

SCRIPT = HERE / "hunt.py"


def run(*argv):
    return run_cli(SCRIPT, *argv)


pytestmark = pytest.mark.slow


def test_the_hunt_records_unique_boards():
    with short_link.fake_mint() as fake, tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hits"
        out.mkdir()
        # A loaded box can push the hunt past the driver's no-preflight limit (#224).
        (out / "preflight.md").write_text("A test run.\n")
        result = run("--out", str(out), "--seeds", "0:1")
        assert result.returncode == 0, result.stderr
        for name in ("run.json", "summary.json", "progress.jsonl", "examples.jsonl"):
            assert (out / name).exists(), name
        (event,) = read_jsonl(out / "progress.jsonl")
        assert event["outcome"] == "example", event
        (record,) = read_jsonl(out / "examples.jsonl")

        finder = hunt.HalverBetweenFinder(**hunt.DEFAULTS)
        hit = finder.candidate_from_record(record)
        assert hit.added, record
        assert "link" not in record, record
        succeed_links = run("links", str(out))
        assert succeed_links.returncode == 0, succeed_links.stderr
        link = (out / "links" / "0.txt").read_text().strip()
        doc = short_link.fake_doc(fake, link)
        assert rules.lines_from_doc(doc) == hunt.BOARD + list(hit.added)
        assert all(cell == {} for cell in doc["puzzle"]["cells"]), "entered marks kept"
        (group,) = [
            c
            for c in doc["puzzle"]["constraints"]
            if c.get("type") == rules.BETWEEN_LINE
        ]
        (board_group,) = [
            c
            for c in hunt.BOARD_DOC["puzzle"]["constraints"]
            if c.get("type") == rules.BETWEEN_LINE
        ]
        assert group["style"] == board_group["style"], group["style"]
        assert record["table"] == [
            f"L{i} | {rules.line_name(line)}"
            for i, line in enumerate(hit.added, start=7)
        ]

        assert all(
            rules.line_holds(hit.solution, line)
            for line in hunt.BOARD + list(hit.added)
        )
        short = hunt.Hit(hit.added[:-1], hit.solution)
        verdict = finder.verify(short)
        assert not verdict.ok and "2 solutions" in verdict.reason, verdict

        summary = run("summary", str(out))
        assert summary.returncode == 0, summary.stderr
        assert summary.stdout.startswith("1 hits in 1 seeds (0..0)"), summary.stdout
        assert link in summary.stdout

        none = Path(tmp) / "none"
        result = run("--out", str(none), "--seeds", "0:2", "--time-limit", "1e-6")
        assert result.returncode == 0, result.stderr
        events = read_jsonl(none / "progress.jsonl")
        assert [e["outcome"] for e in events] == ["empty", "empty"], events
        assert all(e["empty_reason"].startswith("timeout") for e in events), events
        summary = run("summary", str(none))
        assert summary.returncode == 0, summary.stderr
        first = summary.stdout.splitlines()[0]
        assert first.startswith("none found in 2 seeds (0..1), wall clock"), first
        assert "not a proof" in first, first
        assert "seed 1: timeout" in summary.stdout, summary.stdout

        missing = run("summary", str(Path(tmp) / "nothing"))
        assert missing.returncode == 2, missing
        assert "holds no hunt" in missing.stderr, missing.stderr
