"""The cut loop refuses an unsound cut rule and keeps what it proved (#248).

The toy hunt (`toy_cegar_hunt.py`) has one sound cut rule, `twin`, and `--bad`
plants `greedy`, which drops numbers that may be answers. The U-Bahn hunt's
own checks are `finders/ubahn/test_zero_all.py`.
"""

import dataclasses
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cegar
import toy_cegar_hunt as toy
from cli_checks import check_refusal, read_jsonl, run_cli

TOY = Path(toy.__file__)
ANSWERS = [2, 3, 4]  # the numbers 0..6 whose remainder mod 5 no other has


def test_a_planted_unsound_rule_refuses_the_run_naming_it_and_a_board():
    with tempfile.TemporaryDirectory() as d:
        r = run_cli(TOY, "--out", d, "--bad")
        check_refusal("an unsound cut rule", r, 'cut rule "greedy"')
        assert "on board 2:" in r.stderr, r.stderr  # a number the rule drops
        records = read_jsonl(Path(d) / "cegar.jsonl")
        assert not any("verdict" in x for x in records), "nothing was searched"


def test_sound_rules_pass_search_and_list_the_oracles_answers():
    with tempfile.TemporaryDirectory() as d:
        r = run_cli(TOY, "--out", d)
        assert r.returncode == 0, r.stderr
        records = read_jsonl(Path(d) / "cegar.jsonl")
        found = [x["number"] for x in records if x.get("verdict") == "found"]
        assert found == ANSWERS and records[-1] == {"verdict": "done"}


def test_a_pass_is_cached_and_changing_a_rules_code_checks_again():
    with tempfile.TemporaryDirectory() as d:
        cache = Path(d) / "cache.json"
        hunt = toy.hunt()
        first = cegar.audit(hunt, 60, cache)
        assert first.refusal is None and not first.cached
        assert cegar.audit(hunt, 60, cache).cached, "same rules: skipped"
        changed = dataclasses.replace(
            hunt, rules=(cegar.CutRule("twin", ("a different rule",)),)
        )
        again = cegar.audit(changed, 60, cache)
        assert not again.cached and again.refusal is None, "changed code: checked"
        wider = dataclasses.replace(
            hunt, audit=dataclasses.replace(hunt.audit, rule_set={"keys": 6})
        )
        assert not cegar.audit(wider, 60, cache).cached, "changed rule set: checked"


def test_a_refusal_is_not_cached():
    with tempfile.TemporaryDirectory() as d:
        cache = Path(d) / "cache.json"
        bad = toy.hunt(bad=True)
        assert cegar.audit(bad, 60, cache).refusal.rule == "greedy"
        assert not cegar.audit(bad, 60, cache).cached


def test_switching_a_rule_off_changes_the_loop_the_check_runs():
    report = cegar.audit(toy.hunt(), 60)
    on, off = report.runs[None], report.runs["twin"]
    assert off.classes == on.classes == frozenset(ANSWERS)
    assert off.rounds > on.rounds, "twin off needs more rounds, so it was off"


def test_an_oracle_that_cannot_finish_in_the_limit_is_refused_with_that_reason():
    def slow(size, expired):
        while not expired():
            time.sleep(0.01)
        raise cegar.AuditTimeout

    base = toy.hunt()
    hunt = dataclasses.replace(base, audit=dataclasses.replace(base.audit, oracle=slow))
    report = cegar.audit(hunt, 0.05)
    assert report.refusal is None and "did not finish in 0.05 s" in report.reason
    assert not report.runs, "the loop never started"


def test_the_time_limit_flag_reaches_the_check():
    with tempfile.TemporaryDirectory() as d:
        r = run_cli(TOY, "--out", d, "--audit-seconds", "0")
        check_refusal("a zero limit", r, "did not finish in 0 s")


def test_drive_stops_when_the_checker_times_out():
    class Stuck(toy.Toy):
        def counter(self, number):
            raise TimeoutError

    status, rounds = cegar.drive(Stuck(7, frozenset(), False))
    assert (status, rounds) == ("timeout", 1)


def test_a_long_run_with_no_preflight_is_stopped_as_the_driver_stops_one():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        short = {"HUNT_PREFLIGHT_SECONDS": "1"}
        r = run_cli(TOY, "--out", out, "--delay", "5", env=short)
        check_refusal("no preflight", r, "the run passed")
        assert (out / "preflight.needed").exists()
        r = run_cli(TOY, "--out", out, env=short)
        check_refusal("the next launch", r, str(out.resolve() / "preflight.md"))
        (out / "preflight.md").write_text("answered\n")
        assert run_cli(TOY, "--out", out, env=short).returncode == 0


def test_a_rerun_under_another_config_is_refused():
    with tempfile.TemporaryDirectory() as d:
        assert run_cli(TOY, "--out", d).returncode == 0
        r = run_cli(TOY, "--out", d, "--size", "9")
        check_refusal("another config", r, "another config")


def test_a_rule_off_that_lists_the_wrong_answers_is_refused_as_a_control():
    class Liar(toy.Toy):
        def klass(self, number):
            return number + 100 if "twin" in self.off else number

    base = toy.hunt()
    hunt = dataclasses.replace(base, build=lambda size, off: Liar(size, off, False))
    refusal = cegar.audit(hunt, 60).refusal
    assert refusal.rule == "twin" and "the control must match too" in refusal.why


def test_a_checker_that_times_out_in_the_check_is_refused_with_that_reason():
    class Stuck(toy.Toy):
        def counter(self, number):
            raise TimeoutError

    base = toy.hunt()
    hunt = dataclasses.replace(base, build=lambda size, off: Stuck(size, off, False))
    report = cegar.audit(hunt, 60)
    assert report.refusal is None and "checker call timed out" in report.reason
