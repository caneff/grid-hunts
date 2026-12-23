"""`summary DIR`, `links DIR` and the finish hook of the shared driver (#121).

Black-box on `toy_summary_finder.py`: the seed span, outcome counts and hits
`summary DIR` prints are checked against progress.jsonl, the link files
`links DIR` writes against the verified hits, and the finish hook's mark
against a completed hunt and a SIGKILLed one.

    uv run pytest finders/hunt/test_summary_links.py
"""

import fcntl
import os
import signal
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import short_link
import toy_summary_finder
from cli_checks import check_refusal, read_jsonl, run_cli
from subprocess_env import pin_idle_load, success_env

pin_idle_load()

HERE = Path(__file__).resolve().parent
TOY = HERE / "toy_summary_finder.py"
PLAIN = HERE / "toy_finder.py"
EMPTY = {"TOY_EMPTY": "timeout:2,infeasible:4"}


def test_the_hunt_completes_stderr():
    with tempfile.TemporaryDirectory() as tmp, short_link.fake_mint() as fake:
        out = Path(tmp) / "hunt"
        hunt = run_cli(TOY, "--out", out, "--seeds", "0:12", env=EMPTY)
        assert hunt.returncode == 0, (
            f"the hunt completes (stderr: {hunt.stderr[-200:]})"
        )

        events = read_jsonl(out / "progress.jsonl")
        outcome = Counter(e["outcome"] for e in events)
        assert outcome["empty"] == 2, "the scripted empties ran"

        # summary: span, counts, hits
        result = run_cli(TOY, "summary", out)
        assert result.returncode == 0, (
            f"summary exits 0 (stderr: {result.stderr[-200:]})"
        )
        text = result.stdout
        assert "12 seeds (0..11)" in text, "summary names the seed span"
        assert (
            f"found {outcome['example']}, empty 1, timed out 1, "
            f"duplicate {outcome['duplicate']}, rejected {outcome['rejected']}" in text
        ), "summary counts found, empty, timed out, duplicate and rejected"
        examples = read_jsonl(out / "examples.jsonl")
        assert len(examples) >= 2, "the hunt has hits to report"
        for record in examples:
            assert f"hit, {sum(record['grid'])} shaded: {record['grid']}" in text, (
                f"summary lists the hit {record['grid']} in the finder's wording"
            )
        assert text.count("hit, ") == len(examples), "summary lists exactly the hits"

        # links: one file per verified hit, minted from the finder's document
        stale = out / "links" / "stale.txt"
        stale.parent.mkdir()
        stale.write_text("old\n")
        result = run_cli(TOY, "links", out)
        assert result.returncode == 0, f"links exits 0 (stderr: {result.stderr[-200:]})"
        seeds = [e["seed"] for e in events if e["outcome"] == "example"]
        files = sorted(p.name for p in (out / "links").iterdir())
        assert files == sorted(f"{s}.txt" for s in seeds), (
            f"links writes one file per hit and drops a stale one ({files})"
        )
        for seed, record in zip(seeds, examples, strict=True):
            link = (out / "links" / f"{seed}.txt").read_text().strip()
            assert short_link.fake_doc(fake, link) == toy_summary_finder.link_doc(
                record["grid"]
            ), f"seed {seed}'s link holds the toy's document"

        assert (
            result.stdout.strip()
            == f"minted {len(seeds)}, kept 0 links in {out / 'links'}"
        ), "links says how many it minted and kept"

        # a finder that words its own summary replaces the driver's lines whole
        result = run_cli(TOY, "summary", out, env={"TOY_OWN_SUMMARY": "1"})
        assert result.returncode == 0 and result.stdout == "own wording for hunt\n", (
            f"a summary_lines hook words summary DIR ({result.stdout!r})"
        )

        # a held lock refuses, and links/ stays as it was
        before = sorted(p.name for p in (out / "links").iterdir())
        lock = os.open(out / ".lock", os.O_RDWR)
        fcntl.flock(lock, fcntl.LOCK_EX)
        result = run_cli(TOY, "links", out)
        os.close(lock)
        check_refusal("links on a locked directory", result, "is locked")
        assert sorted(p.name for p in (out / "links").iterdir()) == before, (
            "a refused links changes nothing"
        )

        # a --no-verify hunt has no verified hit: links writes none until `verify`
        raw = Path(tmp) / "raw"
        run_cli(TOY, "--out", raw, "--seeds", "0:12", "--no-verify")
        result = run_cli(TOY, "links", raw)
        assert result.returncode == 0 and not list((raw / "links").iterdir()), (
            "links on an unverified hunt writes no link"
        )
        run_cli(TOY, "verify", raw)
        result = run_cli(TOY, "links", raw)
        assert result.returncode == 0 and len(list((raw / "links").iterdir())) >= 1, (
            "after verify, links writes the hits"
        )

        # a finder with link_text: its own wording is written, nothing is minted,
        # and a refusal names the seed and leaves links/ as it was
        own = Path(tmp) / "own"
        run_cli(
            TOY, "--out", own, "--seeds", "0:12", env={**EMPTY, "TOY_LINK_TEXT": "1"}
        )
        result = run_cli(TOY, "links", own, env={"TOY_LINK_TEXT": "1"})
        own_hits = read_jsonl(own / "examples.jsonl")
        assert result.returncode == 0, (
            f"link_text links exits 0 (stderr: {result.stderr[-200:]})"
        )
        assert all(
            (own / "links" / f"{e['seed']}.txt").read_text()
            == "own-link:" + "".join(map(str, r["grid"])) + "\n"
            for e, r in zip(
                [
                    e
                    for e in read_jsonl(own / "progress.jsonl")
                    if e["outcome"] == "example"
                ],
                own_hits,
                strict=True,
            )
        ), "links writes the finder's own text for each hit, no minted link"
        full = Path(tmp) / "full"
        full.mkdir()
        (full / "run.json").write_text((own / "run.json").read_text())
        (full / "examples.jsonl").write_text(
            '{"grid": [1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1]}\n'
        )
        (full / "progress.jsonl").write_text('{"seed": 5, "outcome": "example"}\n')
        check_refusal(
            "a link_text refusal names the seed",
            run_cli(TOY, "links", full, env={"TOY_LINK_TEXT": "1"}),
            "seed 5: every cell shaded",
        )

        # refusals
        check_refusal(
            "summary on a directory with no hunt",
            run_cli(TOY, "summary", tmp),
            "no run.json",
        )
        result = run_cli(PLAIN, "links", out)
        check_refusal("a finder without link_document", result, "link_document")
        plain = Path(tmp) / "plain"
        run_cli(PLAIN, "--out", plain, "--seeds", "0:4")
        result = run_cli(PLAIN, "summary", plain)
        assert result.returncode == 0 and "4 seeds (0..3)" in result.stdout, (
            "a finder without describe_hit still summarises"
        )

        # finish hook: marks a completed hunt, not a killed one
        assert (out / "finished.txt").exists(), "a completed hunt is marked"
        assert not (plain / "finished.txt").exists(), (
            "a plain finder without the hook is unmarked"
        )
        killed = Path(tmp) / "killed"
        proc = subprocess.Popen(
            [sys.executable, str(TOY), "--out", str(killed), "--seeds", "0:6"],
            env=success_env({"TOY_STALL_CALL": "3"}),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.time() + 30
        while time.time() < deadline and (
            not (killed / "progress.jsonl").exists()
            or len(read_jsonl(killed / "progress.jsonl")) < 2
        ):
            time.sleep(0.05)
        proc.send_signal(signal.SIGKILL)
        proc.wait()
        assert len(read_jsonl(killed / "progress.jsonl")) >= 2, (
            "the killed hunt got seeds in"
        )
        assert not (killed / "finished.txt").exists(), "a killed hunt is not marked"
        resumed = run_cli(TOY, "--out", killed, "--seeds", "0:6")
        assert resumed.returncode == 0, "the resume completes"
        assert (killed / "finished.txt").exists(), (
            "the resumed, completed hunt is marked"
        )


def _links_hunt(tmp):
    out = Path(tmp) / "hunt"
    hunt = run_cli(TOY, "--out", out, "--seeds", "0:12", env=EMPTY)
    assert hunt.returncode == 0, hunt.stderr[-200:]
    hits = [
        e["seed"]
        for e in read_jsonl(out / "progress.jsonl")
        if e["outcome"] == "example"
    ]
    assert len(hits) >= 3, "the toy hunt has enough hits to fail partway"
    return out, hits


def _link_bytes(out):
    return {p.name: p.read_bytes() for p in (out / "links").iterdir()}


def test_links_reuses_saved_links_and_keeps_them_on_failure():
    with tempfile.TemporaryDirectory() as tmp, short_link.fake_mint():
        out, hits = _links_hunt(tmp)
        env = {short_link.FAKE_FAIL_AT_ENV: "3"}

        # a file of a non-hit is there before the failing run
        (out / "links").mkdir()
        stale = out / "links" / "stale.txt"
        stale.write_text("old\n")

        # the 3rd mint fails: the first two files stay, the message names the seed
        result = run_cli(TOY, "links", out, env=env)
        saved = _link_bytes(out)
        assert stale.exists(), "a failed run leaves the file of a non-hit"
        saved.pop("stale.txt")
        assert sorted(saved) == sorted(f"{s}.txt" for s in hits[:2]), (
            f"the links minted before the failure are on disk ({sorted(saved)})"
        )
        check_refusal(f"links failing at seed {hits[2]}", result, f"seed {hits[2]}")
        assert f"2 of {len(hits)} saved" in result.stderr, result.stderr

        # the rerun mints exactly the rest
        result = run_cli(TOY, "links", out)
        assert result.returncode == 0, result.stderr[-200:]
        assert result.stdout.strip().startswith(f"minted {len(hits) - 2}, kept 2"), (
            result.stdout
        )
        assert not stale.exists(), "a file for a non-hit goes after a full run"
        after = _link_bytes(out)
        assert sorted(after) == sorted(f"{s}.txt" for s in hits)
        for name, data in saved.items():
            assert after[name] == data, f"{name} was kept, not minted again"

        # a second run on an unchanged hunt mints nothing and rewrites nothing
        result = run_cli(TOY, "links", out, env={short_link.FAKE_FAIL_AT_ENV: "1"})
        assert result.returncode == 0, "nothing is minted, so the failing mint is idle"
        assert result.stdout.strip().startswith(f"minted 0, kept {len(hits)}")
        assert _link_bytes(out) == after

        # an empty file, or one with no short link, is minted again
        (out / "links" / f"{hits[0]}.txt").write_text("")
        (out / "links" / f"{hits[1]}.txt").write_text("not a link\n")
        (out / "links" / f"{hits[2]}.txt").write_text("https://sudokumaker.app/p/\n")
        result = run_cli(TOY, "links", out)
        assert result.stdout.strip().startswith(f"minted 3, kept {len(hits) - 3}")
        assert _link_bytes(out) == after, "the same hit mints the same link again"
