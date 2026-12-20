"""Pins a finder's `config`: run.json records it, the finder receives it, a resume under another config refuses, and `Empty()` needs a reason."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cli_checks import check_refusal, read_jsonl, run_cli

HERE = Path(__file__).resolve().parent
CONFIG_FINDER = HERE / "toy_config_finder.py"


def config_hunt(out, seeds, *extra):
    return run_cli(CONFIG_FINDER, "--out", out, f"--seeds={seeds}", *extra)


from protocol import Empty


def test_fresh_hunt_with_a_finder_config_exits_0():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        r = config_hunt(out, "0:40", "--parity", "odd")
        assert r.returncode == 0, "fresh hunt with a finder config exits 0"
        run_json = json.loads((out / "run.json").read_text())
        assert run_json.get("config") == {"parity": "odd"}, (
            "run.json records the finder's config"
        )
        examples = read_jsonl(out / "examples.jsonl")
        assert examples and all(sum(e["grid"]) % 2 == 1 for e in examples), (
            "the config reached the finder (every example has an odd count)"
        )

        # Every resume that goes ahead rewrites summary.json, even over a range
        # already done, so its absence afterwards is what shows nothing ran.
        (out / "summary.json").unlink()
        before = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
        r = config_hunt(out, "0:40", "--parity", "even")
        check_refusal(
            "resume under a different config refuses", r, "finder config differs"
        )
        after = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
        assert before == after, "a refused resume writes nothing"

        r = config_hunt(out, "0:40", "--parity", "odd")
        assert r.returncode == 0, "resume under the same config exits 0"


def test_empty_seeds_are_logged_with_their_reason():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        config_hunt(out, "0:40", "--parity", "odd")
        events = read_jsonl(out / "progress.jsonl")
        empties = [e for e in events if e["outcome"] == "empty"]
        assert len(empties) > 0, "some seeds come back empty"
        assert all(
            e.get("empty_reason") == "toy: nothing this seed" for e in empties
        ), "an empty seed's reason lands on its progress event"
        summary = json.loads((out / "summary.json").read_text())
        assert summary["empty"] == len(empties), "summary.json counts empty seeds"
        others = [e for e in events if e["outcome"] != "empty"]
        assert others and not any("empty_reason" in e for e in others), (
            "a non-empty seed carries no empty_reason"
        )


def test_empty_with_no_reason_is_refused():
    try:
        Empty()
        reasonless = True
    except TypeError:
        reasonless = False
    assert not reasonless, "Empty() with no reason is refused"
