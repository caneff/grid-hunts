"""The U-Bahn baseline measurement (#777), black-box on a 4x4 board.

`measure` must account for every seed exactly once, agree seed by seed with
the finder's own `propose` (so the measured step is the finder's step, not a
copy of it), and dedupe the way the hunt driver does. `report` must label a
count a timeout stopped as capped. A few seconds in all.

    uv run pytest finders/ubahn/test_ubahn_measure.py
"""

import contextlib
import io
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import measure_baseline
from dedupe import canonical_key
from protocol import Empty
from ubahn_finder import UbahnFinder

# Seeds 0:60 on 4x4 reach every cause the board can: unique, one duplicate
# and one not unique.
SEEDS = range(60)

# A tally, not a measurement: the report's own words.
Outcome = measure_baseline.Outcome


def raises(fn, error):
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            fn()
    except error:
        return True
    return False


real_prove, real_sample = UbahnFinder.prove, UbahnFinder.sample


def test_one_outcome_per_seed_in_order():

    outcomes = measure_baseline.measure(4, 4, SEEDS, timeout=60.0)
    assert [o.seed for o in outcomes] == list(SEEDS), "one outcome per seed, in order"
    assert {"unique", "duplicate", "not_unique"} <= {o.cause for o in outcomes}, (
        "seeds reach unique, duplicate and not_unique"
    )
    assert {o.cause for o in outcomes} <= set(measure_baseline.CAUSES), (
        "every cause is a known one"
    )
    assert all(
        (o.prove_s is not None) == (o.cause != "timeout sampling") for o in outcomes
    ), "a proof is timed exactly when one ran"

    finder = UbahnFinder(4, 4, None, 60.0)
    seen = set()
    for o in outcomes:
        proposed = finder.propose(random.Random(o.seed))
        if isinstance(proposed, Empty):
            expected = {
                "not unique": "not_unique",
                "timeout proving uniqueness": "timeout proving",
                "timeout sampling a network": "timeout sampling",
            }.get(proposed.reason)
            assert o.cause == expected, (
                f"seed {o.seed}: propose said {proposed.reason!r}"
            )
            continue
        key = canonical_key(finder.key(proposed), finder.symmetry)
        want = "duplicate" if key in seen else "unique"
        seen.add(key)
        assert o.cause == want, f"seed {o.seed}: propose gave a network, {want}"


def test_report_names_the_sample_size_and_who_reached_a_verdict():
    rows = [
        Outcome(0, "unique", 0.010, 0.020),
        Outcome(1, "unique", 0.010, 0.020),
        Outcome(2, "not_unique", 0.030, 0.040),
        Outcome(3, "duplicate", 0.050, 0.060),
        Outcome(4, "timeout proving", 0.070, 60.0),
        Outcome(5, "timeout sampling", 60.0, None),
    ]
    text = measure_baseline.report("6x6", rows, timeout=60.0)
    assert "6 seeds, 5 sampled a network, 4 of those proved to a verdict" in text, (
        "report names the sample size and who reached a verdict"
    )
    assert "3 of 4 decided" in text, "report shares unique over the decided only"
    for row in (
        "| unique | 2 |",
        "| duplicate | 1 |",
        "| not_unique | 1 |",
        "| timeout sampling (capped) | 1 |",
        "| timeout proving (capped) | 1 |",
    ):
        assert row in text, f"report row {row}"
    assert "are capped counts" in text, "report explains the capped counts"
    assert "| Uniqueness proof | 4 |" in text, (
        "proof times leave the timed-out proof out"
    )
    assert "| Sampling a network | 5 |" in text, (
        "sample times leave the timed-out sample out"
    )
    clean = measure_baseline.report("6x6", rows[:4], timeout=60.0)
    assert "capped" not in clean, "report has no capped word when nothing timed out"
    assert "| timeout proving | 0 |" in clean, "report still lists a zero timeout row"


def test_an_unexpected_proof_status_stops_the_run():
    try:
        UbahnFinder.prove = lambda self, found: "infeasible"
        assert raises(
            lambda: measure_baseline.measure(4, 4, [0], timeout=60.0),
            RuntimeError,
        ), "an unexpected proof status stops the run"
        UbahnFinder.sample = lambda self, rng: Empty("infeasible: no network")
        assert raises(
            lambda: measure_baseline.measure(4, 4, [0], timeout=60.0),
            RuntimeError,
        ), "an empty sample that is not a timeout stops the run"
        UbahnFinder.sample = lambda self, rng: Empty("timeout sampling a network")
        timed_out = measure_baseline.measure(4, 4, [0], timeout=60.0)
        assert [(o.cause, o.prove_s) for o in timed_out] == [
            ("timeout sampling", None)
        ], "a sampling timeout is its own cause"
    finally:
        UbahnFinder.prove, UbahnFinder.sample = real_prove, real_sample


def test_seeds_is_refused():

    for seeds in ("5:5", "7:3", "x:3", "3"):
        assert raises(
            lambda seeds=seeds: measure_baseline.main(
                [
                    "--rows",
                    "4",
                    "--cols",
                    "4",
                    "--seeds",
                    seeds,
                ]
            ),
            SystemExit,
        ), f"--seeds {seeds} is refused"
