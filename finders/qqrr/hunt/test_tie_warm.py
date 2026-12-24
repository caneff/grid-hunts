"""The tie finder's warm start (#643): each solve is hinted from the nearest known
grid, read from hunt output directories given as `--warm-from`.

Seams: TieFinder.warm_hits (the order and the forbidden filter), chan_big.build
(the hint the model carries), and the CLI's run.json (which grid it warm-started from).
One CP-SAT worker, a 1 s cap; a few seconds in all.

    uv run pytest finders/qqrr/hunt/test_tie_warm.py
"""

import json
import random
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / "finders" / "hunt"))
import hunt_common as hc

# isort: split
import chan_big
import tie_finder
from cli_checks import run_cli
from sudoku_kit import cpsat

# Found by chan_big.py in the 34-36 hunt (docs/research/2026-09-22-qqrr-tie-r5c1.md).
G_SAME = "436781529/978265134/125394876/217839465/354176982/689452713/763948251/591627348/842513697"  # passes q34
G_CORNER = "654781392/987234516/123956847/218679453/539842761/476513928/745168239/391427685/862395174"  # passes q34
G_WINDOW = "465781329/987432651/123965874/218574936/354196782/679328415/591847263/732659148/846213597"  # fails q34: no 34-36 cell clear of the QR-1 window
G_FAR = "563781429/987425136/124396875/218537964/745169283/396842517/439278651/652913748/871654392"  # passes q34
SEED = hc.HUNTS["r1c5"][2]


def rec(grid, ten, corner, hunt="r1c5"):
    return {"grid": grid, "hunt": hunt, "ten": ten, "corner": corner, "q34": True}


def source(root, name, records):
    d = Path(root) / name
    d.mkdir()
    (d / "examples.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    return str(d)


def test_a_grid_of_another_hunt_is_never_a_hint():
    with tempfile.TemporaryDirectory() as tmp:
        a = source(
            tmp,
            "a",
            [
                rec(G_FAR, "r6c6", "bl"),
                rec(G_WINDOW, "r7c7", "bl"),
                rec(G_CORNER, "r1c1", "tr"),
                rec(G_SAME, "r7c7", "tr"),
                rec(SEED, "r7c7", "tr", hunt="r5c1"),
            ],
        )
        # a second directory is read too
        b = source(tmp, "b", [rec(G_FAR, "r6c6", "bl")])

        f = tie_finder.TieFinder("r1c5", "r7c7", "tr", 1, True, [a, b])
        got = [h[2] for h in f.warm_hits()]
        assert SEED not in got, "a grid of another hunt is never a hint"
        assert got[0] == G_SAME, "the same window and corner comes first"
        assert got[-1] == G_WINDOW, (
            "the grid that fails the criterion comes after every passing one"
        )
        assert got == [G_SAME, G_CORNER, G_FAR, G_FAR, G_WINDOW], (
            "then nearer before farther among those that pass"
        )

        f.found.append(G_SAME.replace("/", ""))
        got = [h[2] for h in f.warm_hits()]
        assert G_SAME not in got, "a grid the run forbids is never the hint"
        assert got[0] == G_CORNER, "the next nearest takes its place"

        # propose builds the model and solves it. A solver that gives up at once
        # hands back the model propose built; the grid that model is hinted with is
        # what propose asked build to warm-start from, read off the hint by cell.
        def proposed_hint(finder):
            models = []

            class GivesUp:
                parameters = types.SimpleNamespace(num_workers=None)

                def Solve(self, m):
                    models.append(m)
                    return cpsat.UNKNOWN

            real, cpsat.solver = cpsat.solver, lambda *a, **kw: GivesUp()
            try:
                finder.workers = 1  # the driver sets it
                finder.propose(random.Random(0))
            finally:
                cpsat.solver = real
            (m,) = models
            proto = m.Proto()
            hinted = {
                proto.variables[i].name: v
                for i, v in zip(
                    proto.solution_hint.vars, proto.solution_hint.values, strict=True
                )
            }
            return "/".join(
                "".join(str(hinted[f"x{r}{c}"]) for c in range(9)) for r in range(9)
            )

        g = tie_finder.TieFinder("r1c5", "r7c7", "tr", 1, True, [a])
        assert proposed_hint(g) == G_SAME, (
            "propose hints the model with the nearest grid"
        )
        g.found.append(G_SAME.replace("/", ""))
        assert proposed_hint(g) == G_CORNER, (
            "after a find, propose hints with the nearest grid the run does not forbid"
        )
        assert (
            proposed_hint(tie_finder.TieFinder("r1c5", "r7c7", "tr", 1, True)) == SEED
        ), "without --warm-from, propose hints with the hunt's seed grid"

        q, warm_from, _ = chan_big.build(
            "r1c5",
            "r7c7",
            "tr",
            {"tables", "hint", "warm", "criteria=q34"},
            hits=f.warm_hits(),
        )
        assert warm_from[2] == G_CORNER, (
            "build's warm_from is the first hit it was given"
        )
        hinted = dict(
            zip(
                q.m.Proto().solution_hint.vars,
                q.m.Proto().solution_hint.values,
                strict=True,
            )
        )
        want = {
            q.x[r][c].Index(): int(d)
            for r, row in enumerate(G_CORNER.split("/"))
            for c, d in enumerate(row)
        }
        assert all(hinted.get(i) == d for i, d in want.items()), (
            "the model's hint is that grid"
        )

        q, warm_from, _ = chan_big.build("r1c5", "r7c7", "tr", {"tables", "hint"})
        assert warm_from is None, "without warm hits build reports no warm start"
        seed_hint = dict(
            zip(
                q.m.Proto().solution_hint.vars,
                q.m.Proto().solution_hint.values,
                strict=True,
            )
        )
        assert all(
            seed_hint.get(q.x[r][c].Index()) == int(d)
            for r, row in enumerate(SEED.split("/"))
            for c, d in enumerate(row)
        ), "... and the hint is the hunt's seed grid"

        f = tie_finder.TieFinder("r1c5", "r7c7", "tr", 1, True, [a])
        cand = tie_finder.Candidate(
            tuple(int(d) for d in G_SAME if d != "/"),
            "r1c5",
            "r7c7",
            "tr",
            True,
            G_CORNER,
        )
        saved = f.record(cand)
        assert saved["warm"] == G_CORNER, (
            "an example records the grid its solve was hinted with"
        )
        assert f.candidate_from_record(saved).warm == G_CORNER, "... and reads it back"
        assert {k: v for k, v in f.config["warm_from"].items() if k != "order"} == {
            "dirs": [a],
            "grid": G_SAME,
            "ten": "r7c7",
            "corner": "tr",
        }, "config names the sources and the starting grid"
        assert (
            "warm_from"
            not in tie_finder.TieFinder("r1c5", "r7c7", "tr", 1, True).config
        ), "without a source the config has no warm_from key"

        def cli(*args):
            return run_cli(HERE / "tie_finder.py", *args)

        base = [
            "--seeds=0:1",
            "--workers",
            "1",
            "--hunt",
            "r1c5",
            "--ten",
            "r7c7",
            "--corner",
            "tr",
            "--timeout",
            "1",
            "--q34",
        ]
        out = Path(tmp) / "hunt"
        r = cli("--out", str(out), *base, "--warm-from", a, b)
        assert r.returncode == 0, "a warm hunt exits 0"
        cfg = json.loads((out / "run.json").read_text())["config"]
        assert cfg["warm_from"]["grid"] == G_SAME, (
            "run.json records the grid it warm-started from"
        )

        out2 = Path(tmp) / "plain"
        cli("--out", str(out2), *base)
        assert (
            "warm_from" not in json.loads((out2 / "run.json").read_text())["config"]
        ), "without --warm-from, run.json has no warm_from"

        empty = source(tmp, "empty", [rec(G_SAME, "r7c7", "tr", hunt="r5c1")])
        r = cli("--out", str(Path(tmp) / "none"), *base, "--warm-from", empty)
        assert r.returncode == 2, "a source with no grid for this hunt refuses (exit 2)"
        assert "holds no r1c5 grid" in r.stderr, "... saying it holds no r1c5 grid"
        r = cli(
            "--out",
            str(Path(tmp) / "gone"),
            *base,
            "--warm-from",
            str(Path(tmp) / "missing"),
        )
        assert r.returncode == 2, (
            "a source that is not a hunt directory refuses (exit 2)"
        )
        assert "has no examples.jsonl" in r.stderr, (
            "... saying it has no examples.jsonl"
        )
