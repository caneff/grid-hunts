"""hunt_files owns every file a hunt writes (spec #115): the lock, the
append-only logs and their torn-tail read, the atomic writes, the swap of a
directory, the paired example read and `run_log`. Each case goes through the
module's interface, not a whole hunt.

    uv run pytest finders/hunt/test_hunt_files.py
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contextlib

import hunt_files

BAD = "(a bad line)"


def refused(call, *needles):
    """True when `call` raises HuntFileError whose text holds every needle."""
    try:
        call()
    except hunt_files.HuntFileError as error:
        return all(n in str(error) for n in needles)
    return False


def test_the_first_holder_gets_the_lock():

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # lock
        held = root / "locked"
        first = hunt_files.acquire_lock(held)
        assert first is not None, "the first holder gets the lock"
        assert hunt_files.acquire_lock(held) is None, "a second holder is refused"
        hunt_files.release_lock(first)
        again = hunt_files.acquire_lock(held)
        assert again is not None, "a released lock can be taken again"
        hunt_files.release_lock(again)

        # log: append, read, torn tail, bad middle
        log = root / "log.jsonl"
        with hunt_files.open_log(log) as append:
            append({"a": 1})
            append({"a": 2})
        assert hunt_files.read_log(log)[1] == [{"a": 1}, {"a": 2}], (
            "lines appended are read back"
        )
        with log.open("a") as f:
            f.write('{"a": 3, "b"')
        lines, records = hunt_files.read_log(log)
        assert records == [{"a": 1}, {"a": 2}], "a torn last line is dropped"
        assert lines == ['{"a": 1}\n', '{"a": 2}\n'], "the raw lines keep their newline"
        assert log.read_text().endswith('"b"'), (
            "a torn last line is not rewritten by a read"
        )
        hunt_files.rewrite_log(log, lines)
        with hunt_files.open_log(log) as append:
            append({"a": 4})
        assert hunt_files.read_log(log)[1] == [{"a": 1}, {"a": 2}, {"a": 4}], (
            "rewrite_log keeps the lines a read kept, and an append follows whole"
        )
        log.write_text('{"a": 1}\n' + BAD + '\n{"a": 3}\n')
        assert refused(lambda: hunt_files.read_log(log), "log.jsonl", "line 2"), (
            "an unreadable line that is not the last is refused by file and line"
        )
        assert refused(lambda: hunt_files.read_log(root / "no.jsonl"), "no.jsonl"), (
            "a missing log is refused by name"
        )
        assert hunt_files.read_log(root / "no.jsonl", missing_ok=True) == ([], []), (
            "a missing log can read empty"
        )
        log.write_text('{"a": 1}\n\n{"a": 2}')
        assert hunt_files.read_log(log)[1] == [{"a": 1}, {"a": 2}], (
            "blank lines and a last line with no newline are kept"
        )

        # atomic writes
        target = root / "out.json"
        hunt_files.write_json_atomic(target, {"x": 1})
        assert json.loads(target.read_text()) == {"x": 1}, "write_json_atomic writes"

        class Unserialisable:
            pass

        with contextlib.suppress(TypeError):
            hunt_files.write_json_atomic(target, {"x": Unserialisable()})
        assert json.loads(target.read_text()) == {"x": 1}, (
            "a failed JSON write leaves the old file"
        )
        assert sorted(p.name for p in root.glob("out.json*")) == ["out.json"], (
            "a failed JSON write leaves no temp file"
        )

        class BadImage:
            def save(self, path, format=None):
                Path(path).write_bytes(b"half")
                raise OSError("disk full")

        png = root / "pic.png"
        png.write_bytes(b"old")
        with contextlib.suppress(OSError):
            hunt_files.write_image_atomic(png, BadImage())
        assert png.read_bytes() == b"old", "a failed image save leaves the old file"
        assert sorted(p.name for p in root.glob("pic*")) == ["pic.png"], (
            "a failed image save leaves no temp file"
        )

        from PIL import Image

        hunt_files.write_image_atomic(png, Image.new("RGB", (2, 2)))
        assert png.read_bytes()[:4] == b"\x89PNG", "write_image_atomic writes a PNG"
        hunt_files.write_text_atomic(root / "t.txt", "hi\n")
        assert (root / "t.txt").read_text() == "hi\n", "write_text_atomic writes"

        # swap_dir
        swapped = root / "set"
        hunt_files.swap_dir(swapped, lambda d: (d / "1.txt").write_text("one"))
        hunt_files.swap_dir(swapped, lambda d: (d / "2.txt").write_text("two"))
        assert sorted(p.name for p in swapped.iterdir()) == ["2.txt"], (
            "swap_dir replaces the whole set"
        )

        def fails(d):
            (d / "3.txt").write_text("three")
            raise OSError("boom")

        with contextlib.suppress(OSError):
            hunt_files.swap_dir(swapped, fails)
        assert sorted(p.name for p in swapped.iterdir()) == ["2.txt"], (
            "a failed swap leaves the old set"
        )
        assert sorted(p.name for p in root.glob("set*")) == ["set"], (
            "a failed swap leaves no scratch directory"
        )
        (root / "set.tmp").mkdir()
        (root / "set.old").mkdir()
        hunt_files.swap_dir(swapped, lambda d: None)
        assert sorted(p.name for p in root.glob("set*")) == ["set"], (
            "a swap sweeps the scratch a kill left"
        )

        # paired examples
        hunt = root / "hunt"
        hunt.mkdir()
        with (
            hunt_files.open_log(hunt / "examples.jsonl") as ex,
            hunt_files.open_log(hunt / "progress.jsonl") as pr,
        ):
            ex({"g": "a"})
            pr({"event": "seed_done", "seed": 3, "outcome": "example"})
            pr({"event": "seed_done", "seed": 4, "outcome": "empty"})
            ex({"g": "b"})
            pr({"event": "seed_done", "seed": 5, "outcome": "example"})
        assert hunt_files.read_examples(hunt) == [(3, {"g": "a"}), (5, {"g": "b"})], (
            "examples pair with their example events"
        )
        with (hunt / "examples.jsonl").open("a") as f:
            f.write('{"g": "c"')
        assert len(hunt_files.read_examples(hunt)) == 2, (
            "a torn last example line is dropped"
        )
        with (hunt / "progress.jsonl").open("a") as f:
            f.write('{"event": "seed_done", "seed": 6, "outcome": "example"}\n')
            f.write('{"event": "seed_done", "seed": 7, "outcome": "emp')
        assert hunt_files.read_examples(hunt) == [(3, {"g": "a"}), (5, {"g": "b"})], (
            "an example event with no example line is not confirmed, as a resume reruns it"
        )
        events, examples = hunt_files.read_logs(hunt)
        assert [e["seed"] for e in events] == [3, 4, 5] and len(examples) == 2, (
            "read_logs trims the same way"
        )
        assert refused(
            lambda: hunt_files.read_examples(root),
            "examples.jsonl",
            "not a hunt directory",
        ), "a directory with no examples.jsonl is refused"
        hunt_files.rewrite_log(
            hunt / "examples.jsonl", hunt_files.read_log(hunt / "examples.jsonl")[0]
        )
        with hunt_files.open_log(hunt / "examples.jsonl") as ex:
            ex({"g": "d"})
            ex({"g": "e"})
        assert (
            hunt_files.read_examples(hunt)[-1] == (6, {"g": "d"})
            and len(hunt_files.read_examples(hunt)) == 3
        ), "an example past the last event is dropped, the event before it now paired"

        # a stateful hunt: events past state.json's seed rerun on resume
        assert len(hunt_files.read_logs(hunt)[0]) == 4, (
            "without a state.json every event stands"
        )
        (hunt / "state.json").write_text('{"seed": 4, "state": null}')
        events, examples = hunt_files.read_logs(hunt)
        assert [e["seed"] for e in events] == [3, 4] and len(examples) == 1, (
            "events past state.json's seed are dropped, with the example they confirm"
        )
        (hunt / "state.json").unlink()
        assert hunt_files.read_logs(hunt, stateful=True) == ([], []), (
            "a stateful hunt killed before its first save keeps no event"
        )

        # a picture is a PNG whatever its suffix
        for name in ("pic", "pic.jpg"):
            hunt_files.write_image_atomic(root / name, Image.new("RGB", (2, 2)))
            assert (root / name).read_bytes()[:4] == b"\x89PNG", (
                f"write_image_atomic writes a PNG to {name}"
            )

        # run_log
        path = root / "runs" / "sets.jsonl"
        config = {"side": 9, "limit": 5}
        with hunt_files.run_log(path, config) as run:
            assert run.lines == [], "a new run log holds no lines"
            run.append({"set": 1})
            run.append({"set": 2})
            try:
                hunt_files.run_log(path, config).__enter__()
                second = "entered"
            except hunt_files.LockHeld:
                second = "refused"
            assert second == "refused", "run_log refuses a second holder of the lock"
        with hunt_files.run_log(path, config) as run:
            assert run.lines == [{"set": 1}, {"set": 2}], (
                "run_log resumes the lines already written"
            )
            run.append({"set": 3})
        with path.open("a") as f:
            f.write('{"set": 4')
        with hunt_files.run_log(path, config) as run:
            assert run.lines == [{"set": 1}, {"set": 2}, {"set": 3}], (
                "run_log drops a torn last line"
            )
            run.append({"set": 5})
        with hunt_files.run_log(path, config) as run:
            assert run.lines[-1] == {"set": 5} and len(run.lines) == 4, (
                "a line appended after a torn one is whole"
            )

        def other_config():
            with hunt_files.run_log(path, {"side": 7, "limit": 5}):
                pass

        assert refused(other_config, "sets.jsonl", "config"), (
            "run_log refuses a log written under another config"
        )
        assert len(hunt_files.read_log(path)[1]) == 5, (
            "a refused open leaves the log as it was"
        )
        other = root / "other.jsonl"
        other.write_text('{"set": 1}\n')
        assert refused(
            lambda: hunt_files.run_log(other, config).__enter__(),
            "other.jsonl",
            "config",
        ), "run_log refuses a log with no config line"
        with hunt_files.run_log(path, config):
            pass
        with hunt_files.run_log(path, config):
            pass
        for refused_log in (path, other):
            lock_fd = hunt_files.acquire_lock(
                refused_log.parent, refused_log.name + ".lock"
            )
            assert lock_fd is not None, (
                f"the lock of {refused_log.name} can be taken again"
            )
            if lock_fd is not None:
                hunt_files.release_lock(lock_fd)
