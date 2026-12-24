"""The lockout hunt end to end, through the hunt-protocol driver (spec #52,
#56): a one-seed hunt from the empty board writes its output directory, its
hit's link decodes back to exactly the hit's lines as type 407 with
`solverIgnored` and nothing entered, and the hit passed `verify` (the driver
writes no example that failed it). `verify` refuses the same hit with its
last line taken away. A hunt whose seeds find nothing records each `Empty`
reason and is summarised as "none found", never as a proof.

A slow test, outside the gate: `just test-slow` runs it (its `slow`
mark), since a full 9x9 hunt and its backtracking verify run for
minutes and depend on the box's load. Its time is in the decision log.

    uv run pytest finders/halver_lockout/test_hunt.py
"""

import json
import re
import subprocess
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
from subprocess_env import success_env

SCRIPT = HERE / "hunt.py"


def run(*argv):
    return subprocess.run(
        ["uv", "run", str(SCRIPT), *argv],
        capture_output=True,
        text=True,
        env=success_env(),
    )


pytestmark = pytest.mark.slow


def test_the_hunt_records_unique_boards():
    with short_link.fake_mint() as fake, tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "hits"
        out.mkdir()
        # The hunt can pass the driver's no-preflight limit (#224).
        (out / "preflight.md").write_text("A test run.\n")
        result = run("--out", str(out), "--seeds", "0:1")
        assert result.returncode == 0, result.stderr
        (event,) = [json.loads(line) for line in (out / "progress.jsonl").open()]
        assert event["outcome"] == "example", event
        (record,) = [json.loads(line) for line in (out / "examples.jsonl").open()]

        finder = hunt.HalverLockoutFinder(**hunt.DEFAULTS)
        hit = finder.candidate_from_record(record)
        assert hit.added, record
        assert "link" not in record, record
        succeed_links = run("links", str(out))
        assert succeed_links.returncode == 0, succeed_links.stderr
        link = (out / "links" / "0.txt").read_text().strip()
        doc = short_link.fake_doc(fake, link)
        assert rules.lines_from_doc(doc) == list(hit.added)
        (group,) = [c for c in doc["puzzle"]["constraints"] if c.get("type") == 407]
        assert group["solverIgnored"] is True, group
        assert all(cell == {} for cell in doc["puzzle"]["cells"]), "entered marks kept"
        assert all(rules.line_holds(hit.solution, line) for line in hit.added)

        short = hunt.Hit(hit.added[:-1], hit.solution)
        verdict = finder.verify(short)
        assert not verdict.ok and "2 solutions" in verdict.reason, verdict

        summary = run("summary", str(out))
        assert summary.returncode == 0, summary.stderr
        assert summary.stdout.startswith("1 hits in 1 seeds (0..0)"), summary.stdout
        assert link in summary.stdout

        # No time to sample a target: each seed is Empty with its reason, and the
        # summary says "none found" with the seeds and time, not a proof.
        none = Path(tmp) / "none"
        result = run("--out", str(none), "--seeds", "0:2", "--time-limit", "1e-6")
        assert result.returncode == 0, result.stderr
        summary = run("summary", str(none))
        assert summary.returncode == 0, summary.stderr
        first = summary.stdout.splitlines()[0]
        assert re.match(
            r"none found in 2 seeds \(0\.\.1\), wall clock \d+ s: ", first
        ), first
        assert "not a proof" in first, first
        assert "seed 1: timeout" in summary.stdout, summary.stdout
