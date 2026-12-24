"""hunt.py's own commands, on hand-written hunt directories built from the
recorded hit of `hit_fixture.py`, with no hunt run:

- `summary` calls an example a hit only when `verify` passed it: inline in a
  hunt without `--no-verify`, or in `hunt.py verify`'s verified.jsonl after
  one with it. Until that verify runs, a `--no-verify` hunt's examples are
  unchecked candidates, never hits; one it rejects is reported with its
  reason. A verified.jsonl that does not cover the examples is refused.
- A rejected seed with no reason says so, not a bare comma.
- `--workers` other than 1 is refused by name before any hunt starts.

    uv run pytest finders/halver_between/test_cli.py
"""

import contextlib
import io
import json
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# isort: split
import hit_fixture
import hunt
import rules
import short_link
from halver_query import uniqueness


def call(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        status = hunt.main(list(argv))
    return status, out.getvalue(), err.getvalue()


def hunt_dir(path, argv, records, outcomes):
    path.mkdir()
    run = {"argv": argv, "start_time": datetime.now(UTC).isoformat()}
    (path / "run.json").write_text(json.dumps(run))
    (path / "progress.jsonl").write_text(
        "".join(json.dumps({"event": "seed_done", **e}) + "\n" for e in outcomes)
    )
    (path / "examples.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))


examples = [{"seed": 0, "outcome": "example"}, {"seed": 1, "outcome": "example"}]


def test_the_hunt_command_line():
    finder = hunt.HalverBetweenFinder(
        max_cells=8,
        pool=20,
        time_limit=30.0,
        max_lines=40,
        max_seconds=120.0,
        verify_seconds=600.0,
    )
    solution = uniqueness(
        rules.RuleModel(hunt.BOARD + list(hit_fixture.ADDED)), 60
    ).first
    good = finder.record(hunt.Hit(hit_fixture.ADDED, solution))
    assert "link" not in good, "record() saves the hit; `links DIR` mints (#318)"
    # A second hit with its own link, so a seed's link cannot pass for another's.
    other = finder.record(hunt.Hit(hit_fixture.ADDED[:-1], solution))
    reused = rules.Line((4, 0), ((4, 1),), (3, 1))
    bad = finder.record(hunt.Hit((*hit_fixture.ADDED, reused), solution))

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        inline = tmp / "inline"
        hunt_dir(
            inline, ["--out", str(inline), "--seeds", "0:2"], [good, other], examples
        )
        status, text, err = call("summary", str(inline))
        assert status == 0, err
        assert text.startswith("2 hits in 2 seeds (0..1), wall clock"), text
        assert "hit, 11 added lines: no link yet, run `links DIR`" in text, text
        with short_link.fake_mint():
            status, _, err = call("links", str(inline))
        assert status == 0, err
        links = sorted((inline / "links").glob("*.txt"))
        assert [p.name for p in links] == ["0.txt", "1.txt"], links
        text = call("summary", str(inline))[1]
        assert len({p.read_text() for p in links}) == 2, links
        for path, added in zip(links, (11, 10), strict=True):
            assert f"hit, {added} added lines: {path.read_text().strip()}" in text, text

        deferred = tmp / "deferred"
        argv = ["--out", str(deferred), "--seeds", "0:2", "--no-verify"]
        hunt_dir(deferred, argv, [good, bad], examples)
        status, text, err = call("summary", str(deferred))
        assert status == 0, err
        lines = text.splitlines()
        assert lines[0].startswith("no verified hit in 2 seeds (0..1)"), text
        assert lines[1].startswith("2 candidates unchecked: the hunt ran with"), text
        assert "\nhit," not in text, text
        assert (
            "unchecked candidate, 11 added lines: no link: run `verify DIR` first"
            in text
        ), text

        # A record from before #318 still holds its link, and the summary shows it.
        old = tmp / "old"
        old_argv = ["--out", str(old), "--seeds", "0:1"]
        hunt_dir(old, old_argv, [{**good, "link": "L"}], examples[:1])
        assert "hit, 11 added lines: L" in call("summary", str(old))[1]

        status, _, err = call("verify", str(deferred))
        assert status == 0, err
        status, text, err = call("summary", str(deferred))
        assert status == 0, err
        lines = text.splitlines()
        assert lines[0].startswith("1 hits in 2 seeds (0..1)"), text
        assert lines[1] == "1 candidates rejected by `verify DIR`", text
        assert "hit, 11 added lines: no link yet" in text, text
        assert (
            "rejected candidate, 12 added lines: r5c1 | r5c2 | r4c2: "
            "body cell r5c2 is already on a line"
        ) in text, text
        assert "unchecked" not in text, text

        with (deferred / "examples.jsonl").open("a") as f:
            f.write(json.dumps(good) + "\n")
        with (deferred / "progress.jsonl").open("a") as f:
            f.write(
                json.dumps({"event": "seed_done", "seed": 2, "outcome": "example"})
                + "\n"
            )
        status, text, err = call("summary", str(deferred))
        assert status == 2, (status, text)
        assert "covers 2 examples and examples.jsonl holds 3" in err, err

        rejected = tmp / "rejected"
        argv = ["--out", str(rejected), "--seeds", "0:1"]
        hunt_dir(rejected, argv, [], [{"seed": 0, "outcome": "rejected"}])
        status, text, err = call("summary", str(rejected))
        assert status == 0, err
        assert "seed 0: rejected, no reason given" in text, text

        # A kill cut the last line of each log short: summary reads what a resume
        # reads, no traceback.
        torn = tmp / "torn"
        hunt_dir(torn, ["--out", str(torn), "--seeds", "0:3"], [good, good], examples)
        with (torn / "examples.jsonl").open("a") as f:
            f.write('{"seed": 2, "gr')
        with (torn / "progress.jsonl").open("a") as f:
            f.write('{"event": "seed_done", "seed": 2, "outc')
        status, text, err = call("summary", str(torn))
        assert status == 0, (status, err)
        assert text.startswith("2 hits in 2 seeds (0..1)"), text

        # An unreadable line that is not the last is refused by name.
        broken = tmp / "broken"
        hunt_dir(
            broken, ["--out", str(broken), "--seeds", "0:2"], [good, good], examples
        )
        lines = (broken / "examples.jsonl").read_text().splitlines()
        (broken / "examples.jsonl").write_text("\n".join(["{bad", *lines]) + "\n")
        status, text, err = call("summary", str(broken))
        assert status == 2, (status, text)
        assert "examples.jsonl line 1" in err, err

        refused = tmp / "refused"
        status, text, err = call(
            "--out", str(refused), "--seeds", "0:1", "--workers", "3"
        )
        assert status == 2, (status, text)
        assert "refusing to run -- --workers 3: every seed runs on one" in err, err
        assert not refused.exists()
