"""The zero-given U-Bahn hunt on the shared cut loop (#248).

The loop is `finders/hunt/cegar.py`, which will not start until each cut rule
has matched `brute.zero_given_classes` on a 4x4 board. A cut that bans one
answer too many is planted here (`superset_cut`) and must be refused by name.
The hunt's classes are compared with the research script's
(`docs/research/2026-12-13-ubahn-zero-all-given/zero_all.py`), which stays as
it was.
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
# isort: split
import brute
import cegar
import network
import zero_all
from cli_checks import check_refusal, read_jsonl, run_cli
from zero_pattern import Conditions, canon, nonzero

SCRIPT = HERE / "zero_all.py"
REFERENCE = ROOT / "docs/research/2026-12-13-ubahn-zero-all-given/zero_all.py"
NARROW = ["--all-kinds", "--no-lame", "--max-zeros", "1"]
# The 4x4 conditions the checks run under: a few hundred classes, so a check
# takes seconds, not the minute the unconditioned board's 1568 classes take.
SMALL = Conditions(no_lame=True, max_zeros=2)
SMALL_FLAGS = ["--no-lame", "--max-zeros", "2"]
# Every run states its expected rounds; this is far past any test's.
ROUNDS = ["--rounds-estimate", "1000000"]


def superset_cut(master, net, other, n):
    """Unsound, in the family of `a6dd931`'s cut (which banned puzzles whose
    answer is N'): with a second network, bar every network whose nonzero set
    holds N's, which includes puzzles with fewer 0s than N."""
    pattern = nonzero(net, n)
    if pattern <= set(master.has):
        master.forbid([master.has[p] for p in pattern])


def classes_of(records, n):
    return {
        canon(network.from_drawing(r["drawing"]), n)
        for r in records
        if r.get("verdict") == "found"
    }


def test_a_planted_unsound_cut_refuses_the_run_naming_the_rule(capsys):
    hunt = zero_all.make_hunt(SMALL, {"superset": superset_cut})
    with tempfile.TemporaryDirectory() as d:
        started = []
        code = cegar.run(
            hunt, d, {}, lambda log, budget: started.append(log), rounds_estimate=5
        )
    err = capsys.readouterr().err
    assert code == 2 and not started, "the run did not start"
    assert 'cut rule "superset"' in err and "size-4 check on board" in err, err


def test_the_audit_blames_the_planted_rule_and_a_board_it_bans():
    hunt = zero_all.make_hunt(SMALL, {"superset": superset_cut})
    report = cegar.audit(hunt, 120)
    assert report.refusal.rule == "superset"
    assert report.refusal.board in brute.zero_given_classes(4, SMALL)


def test_the_sound_cuts_pass_at_4x4_and_a_second_run_skips_the_check():
    with tempfile.TemporaryDirectory() as d:
        cache = Path(d) / "audit.json"
        hunt = zero_all.make_hunt(SMALL)
        first = cegar.audit(hunt, 120, cache)
        assert first.refusal is None and first.reason is None and not first.cached
        wanted = brute.zero_given_classes(4, SMALL)
        assert all(run.classes == wanted for run in first.runs.values())
        assert cegar.audit(hunt, 120, cache).cached, "the same rules skip the check"


def test_switching_a_cut_rule_off_changes_the_model():
    hunt = zero_all.make_hunt(SMALL)
    engines = {}
    for off in (frozenset(), frozenset({"flips"}), frozenset({"local"})):
        engines[off] = hunt.build(4, off)
        assert cegar.drive(engines[off])[0] == "done"
    on, no_flips, no_local = engines.values()
    atoms = [len(list(e.master.ctl.symbolic_atoms)) for e in engines.values()]
    assert atoms[1] < atoms[0], "the flip rules left the program"
    assert on.local_cuts > 0 and no_local.local_cuts == 0
    assert no_flips.local_cuts > 0


def test_the_cli_refuses_a_planted_unsound_cut_and_searches_nothing(capsys):
    with tempfile.TemporaryDirectory() as d:
        code = zero_all.main(
            ["--n", "4", "--out", d, *SMALL_FLAGS, *ROUNDS], {"superset": superset_cut}
        )
        err = capsys.readouterr().err
        assert code == 2 and 'cut rule "superset"' in err, err
        records = read_jsonl(Path(d) / "cegar.jsonl")
        assert not any("verdict" in x for x in records)


def test_every_switch_of_the_engine_is_an_audited_rule():
    hunt = zero_all.make_hunt(SMALL)
    assert [rule.name for rule in hunt.rules] == list(zero_all.SWITCHES)
    with pytest.raises(ValueError, match="no cut rule named"):
        hunt.build(4, frozenset({"nope"}))


def test_the_real_oracle_gives_up_at_the_limit_with_the_audit_timeout():
    hunt = zero_all.make_hunt(SMALL)
    with pytest.raises(cegar.AuditTimeout):
        hunt.audit.oracle(4, lambda: True)
    assert "did not finish" in cegar.audit(hunt, 0).reason


def test_the_hunts_cli_lists_the_oracles_classes_on_4x4():
    with tempfile.TemporaryDirectory() as d:
        r = run_cli(SCRIPT, "--n", 4, "--out", d, *SMALL_FLAGS, *ROUNDS)
        assert r.returncode == 0, r.stderr
        records = read_jsonl(Path(d) / "cegar.jsonl")
        assert records[-1]["verdict"] == "done"
        assert classes_of(records, 4) == brute.zero_given_classes(4, SMALL)


def test_a_run_with_no_preflight_is_stopped_and_a_rerun_under_another_config_refused():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        short = {"HUNT_PREFLIGHT_SECONDS": "1"}
        r = run_cli(SCRIPT, "--n", 6, "--out", out, *SMALL_FLAGS, *ROUNDS, env=short)
        check_refusal("no preflight", r, "the run passed")
        (out / "preflight.md").write_text("answered\n")
        r = run_cli(SCRIPT, "--n", 4, "--out", out, "--to", 4, *ROUNDS, env=short)
        check_refusal("another config", r, "another config")


def test_a_rerun_with_the_same_flags_resumes_and_skips_the_check_from_the_cache():
    with tempfile.TemporaryDirectory() as d:
        flags = ["--n", 4, "--out", d, *NARROW, "--to", 20, *ROUNDS]
        first = run_cli(SCRIPT, *flags, "--minutes", 0)
        assert first.returncode == 0, first.stderr
        assert read_jsonl(Path(d) / "cegar.jsonl")[-1]["verdict"] == "timeout"
        # A check that ran again would refuse at once: no oracle finishes in 0 s.
        second = run_cli(SCRIPT, *flags, "--audit-seconds", 0)
        assert second.returncode == 0, second.stderr
        records = read_jsonl(Path(d) / "cegar.jsonl")
        assert records[-1]["verdict"] == "done"
        assert classes_of(records, 4) == brute.zero_given_classes(
            4, Conditions(all_kinds=True, no_lame=True, max_zeros=1)
        )


def research_classes(n, to, *flags):
    with tempfile.TemporaryDirectory() as d:
        log = Path(d) / "log.jsonl"
        run_cli(
            REFERENCE, "--n", n, "--to", to, "--log", log, "--minutes", 5, *flags
        ).check_returncode()
        recs = [json.loads(x) for x in log.read_text().splitlines()]
    assert recs[-1]["verdict"] == "done"
    return classes_of(recs, n)


@pytest.mark.parametrize(
    ("n", "to", "flags"),
    [(4, 32, [*SMALL_FLAGS, "--asymmetric"]), (5, 12, NARROW), (6, 4, SMALL_FLAGS)],
    ids=["4x4", "5x5-narrow", "6x6-none-up-to-4"],
)
def test_the_hunt_lists_the_same_classes_as_the_research_script(n, to, flags):
    with tempfile.TemporaryDirectory() as d:
        r = run_cli(SCRIPT, "--n", n, "--to", to, "--out", d, *flags, *ROUNDS)
        assert r.returncode == 0, r.stderr
        records = read_jsonl(Path(d) / "cegar.jsonl")
    assert records[-1]["verdict"] == "done"
    mine = classes_of(records, n)
    assert mine == research_classes(n, to, *flags)
    if n == 5:
        assert len(mine) > 50, "a comparison of two empty lists proves nothing"


def test_the_hunt_states_its_rounds_and_stops_past_twice_the_estimate():
    with tempfile.TemporaryDirectory() as d:
        r = run_cli(SCRIPT, "--n", 4, "--out", d, *SMALL_FLAGS)
        check_refusal("no estimate", r, "--rounds-estimate")
        r = run_cli(SCRIPT, "--n", 4, "--out", d, *SMALL_FLAGS, "--rounds-estimate", 1)
        check_refusal("a spent budget", r, "estimate of 1")
        rounds = [x for x in read_jsonl(Path(d) / "cegar.jsonl") if "round" in x]
        assert rounds and all(x["cuts"] > 0 and x["seconds"] > 0 for x in rounds)
        assert "round 1:" in r.stdout and "cuts" in r.stdout


class ListLog:
    """What `zero_all.search` reads of a run's log: its records and path."""

    path = "run.jsonl"

    def __init__(self):
        self.lines = []

    def append(self, record):
        self.lines.append(record)


def search_args(max_found):
    return argparse.Namespace(
        n=4,
        lo=0,
        to=32,
        minutes=5,
        nearest_seconds=zero_all.NEAREST_SECONDS,
        max_found=max_found,
    )


def test_a_resumed_search_replays_its_finds_and_a_finished_run_does_nothing(capsys):
    log = ListLog()
    zero_all.search(log, None, search_args(1), SMALL, {})
    first = [r for r in log.lines if r.get("verdict") == "found"]
    assert len(first) == 1 and log.lines[-1]["verdict"] == "max-found"
    # The same cap again: the find is already listed, so nothing is searched.
    zero_all.search(log, None, search_args(1), SMALL, {})
    assert [r["verdict"] for r in log.lines].count("found") == 1
    assert log.lines[-1]["verdict"] == "max-found"
    # A higher cap resumes: the first find is cut again, so it is not found twice.
    zero_all.search(log, None, search_args(2), SMALL, {})
    found = [r for r in log.lines if r.get("verdict") == "found"]
    assert len(found) == 2
    assert len(classes_of(found, 4)) == 2
    # A log that ends done is a finished run.
    done = ListLog()
    done.lines = [*log.lines, {"verdict": "done"}]
    capsys.readouterr()
    zero_all.search(done, None, search_args(5), SMALL, {})
    assert "this run is done" in capsys.readouterr().out
    assert done.lines[-1] == {"verdict": "done"}
