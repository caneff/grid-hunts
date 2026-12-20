"""The backtracking check settles the 23-line board of #54's note (#59): the
target-grid loop's 23 lines, `fixtures/unique_23.json`, the unique fixture
without the 30 three-cell lines #54 added. Within the lockout hunt's own
verify budget (`hunt.DEFAULTS["verify_seconds"]`) on one worker it returns
the one solution the CP-SAT check finds. #54's run did not apply the drawing
rules (4 of the lines cross an earlier one diagonally), so the board times
the search; it is not a hit. Slow (about 200 s), so it runs in `just test-slow`, not the gate.

    uv run pytest finders/halver_lockout/test_unique_23.py
"""

import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import brute
import hunt
import rules
from halver_query import uniqueness

BUDGET = hunt.DEFAULTS["verify_seconds"]

pytestmark = pytest.mark.slow


def test_unique_23():

    lines = rules.load_lines(HERE / "fixtures" / "unique_23.json")
    assert len(lines) == 23, len(lines)
    answer = uniqueness(rules.RuleModel(lines), time_limit=120)
    assert answer.status == "unique", answer.status

    started = time.monotonic()
    found = brute.solutions(lines, 9, (3, 3), limit=2, deadline=started + BUDGET)
    assert found == [(answer.first.digits, answer.first.halvers)], found
