"""One suite over every U-Bahn engine (spec #117, #138).

Every entry of `hybrid_engines.ENGINES` answers the same 4x4 cases through
both of its calls, a grid for a seed and a classification, and the answers
are judged by the solver-free rules: `hybrid.failures` for a grid, and for a
classification the decision log's word (§ Hybrid, the 4x4 answers) or, on a
row the log has no answer for, the word its comment in `CASES` sources. A rule
change that one engine misses fails here and names that engine. Each engine
declares the conditions it takes (`TAKES`); a case that asks for a field an
engine does not take is an expected refusal for it, not a skipped row. `brute.py` stays out of this: it
is independent of `network` (`.audit-ignore.md`), and the oracle here is the
rule reader.

One CaDiCaL thread; a few seconds.

    uv run pytest finders/ubahn/test_ubahn_engine_conformance.py
"""

import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "hunt"))
import hybrid
import hybrid_engines
import network

TIME_LIMIT = 10.0
SEEDS = range(4)
VARIETY = 8
REFUSAL = "does not take {}"


def cells(*names):
    return frozenset(hybrid.parse_cell(name) for name in names)


def cond(
    circles=(), exactly=None, marks=(), only=False, strip=False, bananas=0, numbers=0
):
    return hybrid.Conditions(
        4,
        4,
        cells(*circles),
        exactly,
        strip,
        battenberg=hybrid.parse_windows(" ".join(marks), 4, 4),
        battenberg_only=only,
        min_bananas=bananas,
        number_circles=numbers,
    )


def refused(call):
    """The refusal's text when the call raises `ValueError`, else None."""
    try:
        call()
    except ValueError as e:
        return str(e)
    return None


def judged(name, label, conditions, found):
    """Whether a grid the engine gave passes the rule reader."""
    why = hybrid.failures(found, conditions)
    assert not why, f"{name}, {label}: the grid passes the rule reader ({why})"


def conform(name, engine, label, conditions, word):
    """One case through one engine's two calls."""

    def classify():
        return engine.classify(conditions, time_limit=TIME_LIMIT, workers=1)

    def grid(seed):
        return engine.grid(conditions, random.Random(seed), time_limit=TIME_LIMIT)

    missing = conditions.not_taken(engine.TAKES)
    if missing:
        reason = REFUSAL.format(", ".join(missing))
        for what, call in (("classify", classify), ("grid", lambda: grid(0))):
            text = refused(call)
            assert text is not None and reason in text, (
                f"{name}, {label}: {what} is refused, naming the field ({text!r})"
            )
        return
    got = classify()
    assert got.status == word, f"{name}, {label}: classified {word} (got {got.status})"
    if got.network is not None:
        judged(name, f"{label}, classification's grid", conditions, got.network)
    else:
        assert word == "infeasible", (
            f"{name}, {label}: no grid given only when none is ({got.status})"
        )
    sampled = [grid(seed) for seed in SEEDS]
    want = "infeasible" if word == "infeasible" else "found"
    assert all(s.status == want for s in sampled), (
        f"{name}, {label}: a grid for a seed reads {want} "
        f"({[s.status for s in sampled]})"
    )
    for s in sampled:
        if s.network is not None:
            judged(name, f"{label}, a grid for a seed", conditions, s.network)
    if word == "unique":
        assert len({s.network for s in sampled} | {got.network}) == 1, (
            f"{name}, {label}: every seed and the classification give the one grid"
        )


def seeded(name, engine):
    """One seed gives one grid on every run, and the seeds between them give
    more than one grid of the no-condition 4x4, which has many. Each of
    `VARIETY` seeds is run twice: two seeds can share a grid, so a lone pair
    lets an engine that ignores its seed pass about one run in ten."""
    plain = cond()

    def run(seed):
        return engine.grid(plain, random.Random(seed), time_limit=TIME_LIMIT)

    pairs = [(run(seed), run(seed)) for seed in range(VARIETY)]
    assert all(a.status == "found" and a.network == b.network for a, b in pairs), (
        f"{name}: each of {VARIETY} seeds gives the same grid twice"
    )
    grids = {a.network for a, _ in pairs}
    assert len(grids) > 1, (
        f"{name}: {VARIETY} seeds give more than one grid ({len(grids)})"
    )


def test_classify_past_its_time_limit_says_timeout_got():
    # (label, conditions, the decision log's word), § Hybrid and § Hybrid:
    # Battenberg markings, the 4x4 answers. The `min_bananas` and `number_circles`
    # rows carry the PySAT engines' word (#219), their grids read by the rules.
    CASES = (
        ("no condition", cond(), "not_unique"),
        ("circles r2c2", cond(("r2c2",)), "not_unique"),
        ("circles c1:turn r2c4", cond(("c1:turn", "r2c4")), "unique"),
        ("circles r1:turn r4c2", cond(("r1:turn", "r4c2")), "unique"),
        ("circles r2c2 r2c4", cond(("r2c2", "r2c4")), "infeasible"),
        ("circles c4:turn r4:turn", cond(("c4:turn", "r4:turn")), "infeasible"),
        ("circles r1c1", cond(("r1c1",)), "infeasible"),
        (
            "2 crosses in r2, circles c1:turn c4:turn",
            cond(("c1:turn", "c4:turn"), network.Exactly.parse("2:cross:r2")),
            "not_unique",
        ),
        # Not in the decision log: 1 of brute.py's 18 grids of the 4x4 passes
        # `hybrid.failures` under it (2026-12-10, spec #218's review).
        ("1 straight in r1", cond(exactly=network.Exactly.parse("1:straight:r1")), "unique"),
        *(
            (f"marking {mark}", cond(marks=(mark,)), "unique")
            for mark in ("c1:turn", "c2:turn", "r3c1", "r1:turn", "r2:turn", "r1c3")
        ),
        ("marking r1c1", cond(marks=("r1c1",)), "infeasible"),
        ("blank strip", cond(strip=True), "not_unique"),
        ("blank strip, negative constraint", cond(only=True, strip=True), "not_unique"),
        (
            "markings c1:turn c2:turn r3c1, negative constraint",
            cond(marks=("c1:turn", "c2:turn", "r3c1"), only=True),
            "unique",
        ),
        (
            "markings r1:turn r2:turn r1c3, negative constraint",
            cond(marks=("r1:turn", "r2:turn", "r1c3"), only=True),
            "unique",
        ),
        ("negative constraint", cond(only=True), "not_unique"),
        ("negative constraint, marking c1:turn", cond(marks=("c1:turn",), only=True), "infeasible"),
        ("markings c1:turn r1:turn", cond(marks=("c1:turn", "r1:turn")), "infeasible"),
        ("at least 2 bananas", cond(bananas=2), "not_unique"),
        ("at least 3 bananas", cond(bananas=3), "infeasible"),
        ("circles r2c4, at least 2 bananas", cond(("r2c4",), bananas=2), "unique"),
        ("at least 2 number circles", cond(numbers=2), "not_unique"),
        ("at least 3 number circles", cond(numbers=3), "infeasible"),
        (
            "circles c1:turn r2c4, at least 2 number circles",
            cond(("c1:turn", "r2c4"), numbers=2),
            "unique",
        ),
    )  # fmt: skip

    # A 14x14 board with six of one grid's valid circles circled: no engine
    # classifies it in a second, and clingo grounds it in a tenth of one, so its
    # limit is reached in the solve itself (2026-12-10, clingo past 60 s).
    HARD = hybrid.Conditions(
        14,
        14,
        cells("c1:branch", "c14:branch", "r3:branch", "r9c11", "r9c13", "r12:straight"),
    )

    def timed_out(name, engine):
        """A classification past its time limit says "timeout", never a
        verdict."""
        got = engine.classify(HARD, time_limit=1.0, workers=1)
        assert got.status == "timeout", (
            f"{name}: classify past its time limit says timeout (got {got.status})"
        )

    for name, engine in hybrid_engines.ENGINES.items():
        for label, conditions, word in CASES:
            conform(name, engine, label, conditions, word)
        seeded(name, engine)
        timed_out(name, engine)
