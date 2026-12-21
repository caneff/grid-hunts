"""A shared cut loop that will not run an unproven cut rule (#248).

A hunt that refines a master solve with cuts (counterexample-guided: the
master proposes a candidate, a checker looks for a counterexample, and cuts
bar what the counterexample shows cannot be an answer) hands this module its
master, checker and named cut rules as plain callables behind `Engine`, so
any solver fits. A cut rule that bans one answer too many is invisible in the
run, and two U-Bahn results were withdrawn for it; so a run does not start
until each cut rule has passed a brute-force comparison on a small board.

    run(hunt, out, config, search)   -- the entry a hunt's CLI calls
    drive(engine, ...)               -- the loop itself, one pass of rounds
    audit(hunt, seconds, cache)      -- the comparison alone

`run` takes the preflight gate (`driver.preflight_gate`: a long run with no
`preflight.md` in `out` is stopped, as the driver stops one), the run lock and
the resumable JSONL log (`hunt_files.run_log`), then the soundness check, and
only then hands the log to the hunt's own `search`. The check, on the board
size and oracle the hunt names, lists every answer of the small board and
compares it with the oracle: with every cut rule on, and again with each rule
switched off in turn. A mismatch refuses the run (exit 2), naming the cut
rule and a board it wrongly bans. A pass is cached in `out/cegar-audit.json`,
keyed by a hash of the rules' code and the rule set, so an unchanged rule is
not checked again and any change checks it again. The oracle has a time limit
(`--audit-seconds`, `SECONDS` by default); one that does not finish in it is
refused with that reason, never compared on a partial list. A checker that
times out inside the check is refused the same way.

A hunt also states how many rounds it expects (`--rounds-estimate`, a required
positive integer: `run` refuses a launch without it, exit 2) and `search`
passes the `RoundBudget` it is handed to `drive`. The loop prints the estimate
at launch and each round's seconds, the cuts it added and the running total,
and logs one `{"round", "seconds", "cuts", "found"}` record per round. Once
twice the estimate of rounds have run since the run's start or its last find,
the run stops (exit 2, naming the estimate and the rounds run). A rerun with a
raised estimate resumes: the round count and the rounds since the last find
are read back from the log (the hunt resumes its own search state).
"""

import contextlib
import hashlib
import inspect
import json
import sys
import time
from collections.abc import Callable, Hashable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hunt_files
from driver import PreflightRefused, preflight_gate

SECONDS = 60
CACHE_NAME = "cegar-audit.json"
LOG_NAME = "cegar.jsonl"
BASE_RULE = "(master or checker)"


class AuditTimeout(Exception):
    """An oracle raises this when `expired()` turns true before it finishes."""


class Engine(Protocol):
    """One master solve with its checker, for one board.

    `propose()`: the next candidate, or None when the master has none left.
    `counter(candidate)`: a counterexample (any non-None value), or None when
    the candidate is an answer; raises TimeoutError when the checker could not
    decide in time. `cut(candidate, counter)`: bar from the master what the
    round shows, on every cut rule that is on (`counter` is None for an
    answer), and return how many cuts it added. `klass(candidate)`: the answer's class, a hashable that the
    oracle's list uses too (symmetric answers share one)."""

    def propose(self): ...
    def counter(self, candidate): ...
    def cut(self, candidate, counter) -> int: ...
    def klass(self, candidate) -> Hashable: ...


@dataclass(frozen=True)
class CutRule:
    """A named cut rule. `code` is what defines it: each item is text, a
    `Path` (its file's text) or a callable or class (its source). The audit's
    cache key hashes it, so changing the rule changes the key."""

    name: str
    code: tuple = ()


@dataclass(frozen=True)
class Audit:
    """What the soundness check compares on a small board: `oracle(size,
    expired)` lists the wanted classes by brute force (raising `AuditTimeout`
    when `expired()` turns true), and `rule_set` is every condition the loop
    runs under, JSON-able, as part of the cache key."""

    size: int
    oracle: Callable[[int, Callable[[], bool]], Iterable[Hashable]]
    rule_set: Mapping = field(default_factory=dict)


@dataclass(frozen=True)
class CutHunt:
    """What a hunt hands the loop. `build(size, off)` makes an `Engine` for a
    board of `size` with the cut rules named in `off` switched off, bound to
    list every answer. `shared_code` is the engine's own code that is not one
    rule's (hashed with the rules); `show(klass)` words a class for a
    refusal."""

    name: str
    rules: tuple
    build: Callable[[int, frozenset], Engine]
    audit: Audit
    shared_code: tuple = ()
    show: Callable[[Hashable], str] = repr


@dataclass(frozen=True)
class Refusal:
    """The check's mismatch: the rule (or `BASE_RULE`), a board it wrongly
    bans or wrongly lists, and why."""

    rule: str
    board: Hashable
    why: str


@dataclass(frozen=True)
class Pass:
    """One comparison's run: the classes listed, and the rounds it took."""

    classes: frozenset
    rounds: int


@dataclass(frozen=True)
class Report:
    """The check's answer: `refusal` is None on a pass. `runs` maps `None`
    (every rule on) and each rule's name (that rule off) to its run; it is
    empty when the pass came from the cache."""

    refusal: Refusal | None = None
    cached: bool = False
    runs: Mapping = field(default_factory=dict)
    reason: str | None = None  # set when the check could not finish


class BudgetExceeded(Exception):
    """Twice the estimated rounds have run since the start or the last find."""


class RoundBudget:
    """The run's round count against its estimate. `check` raises
    `BudgetExceeded` once twice the estimate of rounds have run since the
    start or the last find; `after_round` prints and logs a round. The count
    is read back from `log.lines`, so a rerun continues it (and one whose
    budget is spent stops before it runs a round)."""

    def __init__(self, estimate, log):
        self.estimate = estimate
        self.stop_after = 2 * estimate
        self.log = log
        self.rounds = 0
        self.since_find = 0
        self.cuts = 0
        for line in log.lines:
            if "round" in line:
                self._count(line["found"], line["cuts"])

    def _count(self, found, cuts):
        self.rounds += 1
        self.since_find = 0 if found else self.since_find + 1
        self.cuts += cuts

    def announce(self):
        resumed = f", resuming after round {self.rounds}" if self.rounds else ""
        print(
            f"hunt: expects {self.estimate} rounds; stops after {self.stop_after} "
            f"rounds with no find{resumed}",
            flush=True,
        )

    def check(self):
        if self.since_find >= self.stop_after:
            raise BudgetExceeded(
                f"round budget: {self.since_find} rounds with no find "
                f"({self.rounds} run) reached twice the estimate of "
                f"{self.estimate}; if the hunt needs more, raise "
                f"--rounds-estimate and rerun (it resumes from the log)"
            )

    def after_round(self, seconds, cuts, found):
        self._count(found, cuts)
        self.log.append(
            {
                "round": self.rounds,
                "seconds": round(seconds, 3),
                "cuts": cuts,
                "found": found,
            }
        )
        print(
            f"round {self.rounds}: {seconds:.2f} s, +{cuts} cuts "
            f"({self.cuts} total){' found' if found else ''}",
            flush=True,
        )
        self.check()


def drive(engine, *, deadline=None, on_found=None, budget=None):
    """Rounds until the master has no candidate left: "done"; or "timeout"
    past `deadline` (a `time.monotonic` value) or when the checker times out.
    Returns `(status, rounds)`. `on_found(candidate)` is called for each
    answer, after its cut. With a `RoundBudget`, each round (its master solve
    included) is timed, printed and logged, and `BudgetExceeded` is raised
    when it is spent, before a round that would run past it."""
    rounds = 0
    while True:
        if deadline is not None and time.monotonic() >= deadline:
            return "timeout", rounds
        if budget is not None:
            budget.check()
        began = time.monotonic()
        candidate = engine.propose()
        if candidate is None:
            return "done", rounds
        rounds += 1
        try:
            counter = engine.counter(candidate)
        except TimeoutError:
            return "timeout", rounds
        cuts = engine.cut(candidate, counter)
        if counter is None and on_found is not None:
            on_found(candidate)
        if budget is not None:
            budget.after_round(time.monotonic() - began, cuts, counter is None)


def _source(item):
    if isinstance(item, str):
        return item
    if isinstance(item, Path):
        return item.read_text()
    return inspect.getsource(item)


def audit_key(hunt):
    """The hash a pass is cached under: every rule's name and code, the
    engine's shared code, the rule set, the size and the oracle's code."""
    text = json.dumps(
        {
            "hunt": hunt.name,
            "rules": [
                [rule.name, [_source(item) for item in rule.code]]
                for rule in hunt.rules
            ],
            "shared": [_source(item) for item in hunt.shared_code],
            "rule_set": hunt.audit.rule_set,
            "size": hunt.audit.size,
            "oracle": _source(hunt.audit.oracle),
        },
        sort_keys=True,
    )
    return hashlib.sha256(text.encode()).hexdigest()


def _pick(classes):
    """One class of `classes`, the same one each time."""
    return min(classes, key=repr)


def _listed(hunt, off):
    """The run with the rules in `off` switched off, or None when the checker
    timed out."""
    found = set()
    engine = hunt.build(hunt.audit.size, off)
    status, rounds = drive(engine, on_found=lambda c: found.add(engine.klass(c)))
    if status != "done":
        return None
    return Pass(frozenset(found), rounds)


def _compare(hunt, wanted, runs):
    """The first mismatch of `runs` with `wanted`, or None."""
    names = [rule.name for rule in hunt.rules]
    every = runs[None].classes
    missing, extra = wanted - every, every - wanted
    if missing:
        # The rule whose removal puts every missing board back is the one that
        # bans it; failing that, the one whose removal puts back the most.
        scores = {name: len(missing & runs[name].classes) for name in names}
        best = max(names, key=scores.__getitem__, default=None)
        if best is not None and scores[best]:
            return Refusal(
                best,
                _pick(missing & runs[best].classes),
                "the loop with every cut on misses it, and with this rule off "
                "lists it: the rule bans a board the oracle lists",
            )
        return Refusal(
            BASE_RULE,
            _pick(missing),
            "the loop misses it with every cut on and with any one rule off",
        )
    if extra:
        return Refusal(
            BASE_RULE, _pick(extra), "the loop lists a board the oracle does not"
        )
    for name in names:
        off = runs[name].classes
        if off != wanted:
            board = _pick(off ^ wanted)
            return Refusal(
                name,
                board,
                "with this rule off the loop's list differs from the oracle's "
                "(the control must match too)",
            )
    return None


def audit(hunt, seconds=SECONDS, cache=None):
    """The soundness check (see the module doc). `cache` is the file a pass
    is kept in, or None for no cache. Returns a `Report`."""
    key = audit_key(hunt)
    passed = []
    if cache is not None and Path(cache).is_file():
        passed = hunt_files.read_json(cache)
    if key in passed:
        return Report(cached=True)
    deadline = time.monotonic() + seconds

    def expired():
        return time.monotonic() >= deadline

    size = hunt.audit.size
    try:
        wanted = frozenset(hunt.audit.oracle(size, expired))
    except AuditTimeout:
        return Report(
            reason=f"the oracle for size {size} did not finish in {seconds:g} s "
            "(raise --audit-seconds, or name a smaller size)"
        )
    runs = {}
    for name in (None, *(rule.name for rule in hunt.rules)):
        off = frozenset() if name is None else frozenset({name})
        run = _listed(hunt, off)
        if run is None:
            return Report(
                reason=f"a checker call timed out on size {size} "
                f"({'every cut on' if name is None else name + ' off'}); "
                "raise the checker's time limit"
            )
        runs[name] = run
    refusal = _compare(hunt, wanted, runs)
    if refusal is None and cache is not None:
        hunt_files.write_json_atomic(cache, [*passed, key])
    return Report(refusal=refusal, runs=runs)


def add_audit_args(parser):
    parser.add_argument(
        "--audit-seconds",
        type=float,
        default=SECONDS,
        help="time limit of the cut-soundness check before the run "
        "(default %(default)s)",
    )


def add_round_args(parser):
    parser.add_argument(
        "--rounds-estimate",
        type=int,
        help="how many rounds the hunt is expected to take (required); the run "
        "stops after twice that many with no find",
    )


def _say(message):
    print(f"hunt: refusing to run -- {message}", file=sys.stderr, flush=True)
    return 2


def run(hunt, out, config, search, *, rounds_estimate=None, audit_seconds=SECONDS):
    """Start a run: the preflight gate on `out`, the lock and resumable log
    `out/cegar.jsonl` keyed by `config` (which leaves the estimate out, so a
    rerun may raise it), then the soundness check; `search(log, budget)` is
    called only when it passed (and returns the exit code or None). Exit 2
    on a refusal, naming why, or when the round budget is spent."""
    out = Path(out)
    if (
        not isinstance(rounds_estimate, int)
        or isinstance(rounds_estimate, bool)
        or rounds_estimate < 1
    ):
        return _say(
            f"the hunt states no expected round count (got {rounds_estimate!r}): "
            "pass --rounds-estimate N, a positive integer"
        )
    try:
        with contextlib.ExitStack() as stack:
            stack.enter_context(preflight_gate(out))
            log = stack.enter_context(
                hunt_files.run_log(out / LOG_NAME, {**config, "hunt": hunt.name})
            )
            report = audit(hunt, audit_seconds, out / CACHE_NAME)
            if report.reason:
                return _say(f"cut-soundness check: {report.reason}")
            if report.refusal:
                r = report.refusal
                return _say(
                    f'cut rule "{r.rule}" fails the size-{hunt.audit.size} '
                    f"check on board {hunt.show(r.board)}: {r.why}"
                )
            budget = RoundBudget(rounds_estimate, log)
            budget.announce()
            return search(log, budget) or 0
    except (PreflightRefused, hunt_files.HuntFileError, BudgetExceeded) as error:
        return _say(str(error).removeprefix("hunt: refusing to run -- "))


__all__ = [
    "Audit",
    "AuditTimeout",
    "BudgetExceeded",
    "CutHunt",
    "CutRule",
    "Engine",
    "Report",
    "RoundBudget",
    "add_audit_args",
    "add_round_args",
    "audit",
    "audit_key",
    "drive",
    "run",
]
