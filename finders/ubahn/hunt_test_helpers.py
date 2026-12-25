"""Pieces the U-Bahn hunt tests share: running a hunt and reading back what it
wrote, the seed-accounting check, the brute force's expected answer under
circles, the board's reflections and the solve-under-assumptions check.

A test file puts its own folder and `finders/hunt` on `sys.path` before it
imports this one.
"""

import json
from pathlib import Path
from typing import NamedTuple

import brute
import hybrid
import hybrid_engines
import hybrid_sat
import network
from cli_checks import read_jsonl, run_cli
from pysat.solvers import Cadical195


class Hunt(NamedTuple):
    """What a finished hunt left in its `--out` directory."""

    examples: list
    summary: dict
    progress: list
    config: dict | None

    @property
    def empty_reasons(self):
        return [
            e.get("empty_reason") for e in self.progress if e.get("outcome") == "empty"
        ]


def hunt(finder, out, label, *args, seeds=40):
    """Run `finder` over seeds 0..seeds-1 on one worker into `out`, assert it
    exits 0, and read back its files."""
    r = run_cli(
        finder, *args, "--out", str(out), f"--seeds=0:{seeds}", "--workers", "1"
    )
    assert r.returncode == 0, f"{label}: the hunt exits 0 (stderr: {r.stderr[-500:]})"
    out = Path(out)
    return Hunt(
        read_jsonl(out / "examples.jsonl"),
        json.loads((out / "summary.json").read_text()),
        read_jsonl(out / "progress.jsonl"),
        json.loads((out / "run.json").read_text()).get("config"),
    )


def assert_seeds_accounted(label, summary, seeds=40):
    assert (
        summary.get("seeds_done") == seeds
        and summary["examples"] + summary["duplicates"] + summary["empty"] == seeds
        and summary["rejected"] == 0
    ), f"{label}: every seed is accounted for, none rejected by verify"


def transposed(net):
    """The grid reflected in the main diagonal, the board's one symmetry."""
    return frozenset(hybrid_engines.mirror(edge) for edge in net)


def mirrored(net, cols=4):
    """The grid reflected left to right."""
    return frozenset(
        tuple(sorted(((r, cols - 1 - c), (r2, cols - 1 - c2))))
        for (r, c), (r2, c2) in net
    )


def meeting(names, exactly=None):
    """The brute force's 4x4 grids that pass the rule reader with `names`
    circled and, if given, `exactly` holding."""
    circles = [hybrid.parse_cell(name) for name in names]
    return {
        net
        for net in brute.hybrid_grids(4, 4)
        if not hybrid.why_not_hybrid(
            net, hybrid.Conditions(4, 4, circles=frozenset(circles))
        )
        and (exactly is None or network.Exactly.parse(exactly).holds(net, 4, 4))
    }


def takes(conditions, net):
    """Whether `hybrid_sat.rules(conditions)` accepts exactly the edges `net`."""
    clauses, edge, _ = hybrid_sat.rules(conditions)
    with Cadical195(bootstrap_with=clauses) as solver:
        return solver.solve(
            assumptions=[var if e in net else -var for e, var in edge.items()]
        )
