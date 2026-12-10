"""A long hunt needs DIR/preflight.md (#224). Black-box on the toy finder that
sleeps per seed, with the limit shortened through HUNT_PREFLIGHT_SECONDS."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cli_checks import check, check_refusal, finish, read_jsonl, run_cli

HERE = Path(__file__).resolve().parent
SLOW_FINDER = HERE / "toy_slow_finder.py"
SEEDS = "0:300"  # 300 sleeps of 0.01 s: at least 3 s, past the 1 s limit
SHORT = {"HUNT_PREFLIGHT_SECONDS": "1"}


def hunt(out, seeds=SEEDS):
    return run_cli(SLOW_FINDER, "--out", out, "--seeds", seeds, env=SHORT)


def seeds_done(out):
    return len(read_jsonl(out / "progress.jsonl", missing_ok=True))


with tempfile.TemporaryDirectory() as d:
    out = Path(d) / "hunt"
    wanted = str(out.resolve() / "preflight.md")

    r = hunt(out)
    check_refusal("a long run with no preflight is stopped", r, wanted)
    stopped_at = seeds_done(out)
    check(f"it stopped before the last seed ({stopped_at} of 300)", stopped_at < 300)

    r = hunt(out)
    check_refusal("the next launch is refused", r, wanted)
    check("a refused launch runs no seed", seeds_done(out) == stopped_at)

    (out / "preflight.md").write_text("  \n")
    check_refusal("a blank preflight does not count", hunt(out), wanted)

    (out / "preflight.md").write_text("1. Bounds: none apply to a 4x4 toy.\n")
    r = hunt(out)
    check(f"with a preflight the hunt resumes and completes ({r.stderr})", r.returncode == 0)
    check("every seed is done", seeds_done(out) == 300)

with tempfile.TemporaryDirectory() as d:
    out = Path(d) / "hunt"
    r = hunt(out, "0:3")
    check(f"a short run needs no preflight ({r.stderr})", r.returncode == 0)

with tempfile.TemporaryDirectory() as d:
    out = Path(d) / "hunt"
    out.mkdir()
    (out / "preflight.md").write_text("answered\n")
    r = hunt(out)
    check(f"a long run with a preflight is not stopped ({r.stderr})", r.returncode == 0)

# A search of several hunts keeps one preflight, in its own directory.
STEP = (
    "import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path; "
    "from driver import run; from toy_slow_finder import SlowToyFinder; "
    "out = Path(sys.argv[2]); "
    "sys.exit(run(SlowToyFinder(), ['--out', str(out), '--seeds', '0:300'], "
    "preflight_dir=out.parent))"
)
with tempfile.TemporaryDirectory() as d:
    search = Path(d)

    def step(name):
        return run_cli("-c", STEP, HERE, search / name, env=SHORT)

    wanted = str(search.resolve() / "preflight.md")
    check_refusal("a step names the search's preflight", step("one"), wanted)
    (search / "preflight.md").write_text("answered\n")
    r = step("two")
    check(f"the search's preflight covers the next step ({r.stderr})", r.returncode == 0)

finish()
