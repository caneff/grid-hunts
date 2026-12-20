"""A long hunt needs DIR/preflight.md (#224). Black-box on the toy finder that
sleeps per seed, with the limit shortened through HUNT_PREFLIGHT_SECONDS."""

import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cli_checks import check_refusal, read_jsonl, run_cli
from subprocess_env import success_env

HERE = Path(__file__).resolve().parent
SLOW_FINDER = HERE / "toy_slow_finder.py"
SEEDS = "0:300"  # 300 sleeps of 0.01 s: at least 3 s, past the 1 s limit
SHORT = {"HUNT_PREFLIGHT_SECONDS": "1"}
STOPPED = "the run passed"  # the stop's words; the launch line says "stopped" too


def hunt(out, seeds=SEEDS):
    return run_cli(SLOW_FINDER, "--out", out, "--seeds", seeds, env=SHORT)


def wanted_in(out):
    return str(out.resolve() / "preflight.md")


def seeds_done(out):
    return len(read_jsonl(out / "progress.jsonl", missing_ok=True))


# A search of several hunts keeps one preflight, in its own directory.
STEP = (
    "import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path; "
    "from driver import run; from toy_slow_finder import SlowToyFinder; "
    "out = Path(sys.argv[2]); "
    "sys.exit(run(SlowToyFinder(), ['--out', str(out), '--seeds', '0:300'], "
    "preflight_dir=out.parent))"
)

# A stopped search takes its worker processes with it: a worker left alive
# would hold this pipe open for its whole sleep.
CREW = (
    "import sys; sys.path.insert(0, sys.argv[1]); import multiprocessing, time; "
    "from driver import preflight_gate\n"
    "with preflight_gate(sys.argv[2]):\n"
    "    p = multiprocessing.Process(target=time.sleep, args=(30,)); p.start(); p.join()\n"
)

# The stop outlives the block: the main thread leaves the gate while the timer
# thread is still saying why. A slowed message holds that window open, in place
# of a worker's termination ending the block's join.
LATE = (
    "import sys; sys.path.insert(0, sys.argv[1]); import threading, time, driver\n"
    "saying = threading.Event()\n"
    "say = driver._preflight_message\n"
    "def slow(out, why):\n"
    "    saying.set(); time.sleep(0.5); return say(out, why)\n"
    "driver._preflight_message = slow\n"
    "with driver.preflight_gate(sys.argv[2]):\n"
    "    saying.wait(30)\n"
)


def test_a_long_run_with_no_preflight_is_stopped():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        wanted = str(out.resolve() / "preflight.md")

        r = hunt(out)
        check_refusal("a long run with no preflight is stopped", r, STOPPED)
        assert wanted in r.stderr, "the stop names where to write one"
        stopped_at = seeds_done(out)
        assert stopped_at < 300, (
            f"it stopped before the last seed ({stopped_at} of 300)"
        )

        r = hunt(out)
        check_refusal("the next launch is refused", r, wanted)
        assert "refusing to run" in r.stderr, "by the refusal, not a second stop"
        assert seeds_done(out) == stopped_at, "a refused launch runs no seed"

        (out / "preflight.md").write_text("  \n")
        r = hunt(out)
        check_refusal("a blank preflight does not count", r, wanted)
        assert "refusing to run" in r.stderr, "it is refused at launch"

        # A run killed before the limit leaves no marker: its resume is timed too.
        (out / "preflight.md").unlink()
        (out / "preflight.needed").unlink()
        check_refusal("a resumed run with no preflight is stopped", hunt(out), STOPPED)

        (out / "preflight.md").write_text("1. Bounds: none apply to a 4x4 toy.\n")
        r = hunt(out)
        assert r.returncode == 0, (
            f"with a preflight the hunt resumes and completes ({r.stderr})"
        )
        assert seeds_done(out) == 300, "every seed is done"


def test_a_short_run_needs_no_preflight():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        r = hunt(out, "0:3")
        assert r.returncode == 0, f"a short run needs no preflight ({r.stderr})"
        said = (
            f"hunt: no preflight -- a run past 1 s is stopped unless {wanted_in(out)}"
        )
        assert said in r.stderr, "it says at launch where to write one"


def test_a_limit_that_is_no_number_is_refused():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        r = run_cli(
            SLOW_FINDER, "--out", out, "--seeds", "0:3",
            env={"HUNT_PREFLIGHT_SECONDS": "nan"},
        )  # fmt: skip
        check_refusal(
            "a limit that is no number is refused", r, "HUNT_PREFLIGHT_SECONDS"
        )


def test_a_preflight_written_during_the_run_lifts_the_stop():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        argv = [sys.executable, str(SLOW_FINDER), "--out", str(out), "--seeds", "0:600"]
        env = success_env({"HUNT_PREFLIGHT_SECONDS": "3"})  # 600 seeds take 6 s
        running = subprocess.Popen(argv, stderr=subprocess.PIPE, text=True, env=env)
        while not (out / "progress.jsonl").exists() and running.poll() is None:
            time.sleep(0.02)
        (out / "preflight.md").write_text("answered\n")
        _, said = running.communicate()
        assert running.returncode == 0, (
            f"a preflight written during the run lifts the stop ({said})"
        )


def test_a_long_run_with_a_preflight_is_not_stopped():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "hunt"
        out.mkdir()
        (out / "preflight.md").write_text("answered\n")
        r = hunt(out)
        assert r.returncode == 0, (
            f"a long run with a preflight is not stopped ({r.stderr})"
        )


def test_a_step_names_the_search_s_preflight():
    with tempfile.TemporaryDirectory() as d:
        search = Path(d)

        def step(name):
            return run_cli("-c", STEP, HERE, search / name, env=SHORT)

        wanted = str(search.resolve() / "preflight.md")
        r = step("one")
        check_refusal("a step is stopped", r, STOPPED)
        assert wanted in r.stderr, "it names the search's preflight"
        (search / "preflight.md").write_text("answered\n")
        r = step("two")
        assert r.returncode == 0, (
            f"the search's preflight covers the next step ({r.stderr})"
        )


def test_a_search_with_workers_is_stopped():
    with tempfile.TemporaryDirectory() as d:
        began = time.monotonic()
        r = run_cli("-c", CREW, HERE, d, env=SHORT)
        check_refusal("a search with workers is stopped", r, STOPPED)
        took = time.monotonic() - began
        assert took < 15, f"its workers are stopped too ({took:.1f} s)"


def test_a_block_ending_during_the_stop_still_stops():
    with tempfile.TemporaryDirectory() as d:
        r = run_cli("-c", LATE, HERE, d, env=SHORT)
        check_refusal("a block ending during the stop still stops", r, STOPPED)
