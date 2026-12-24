"""The hunt command line's own flags (#483), apart from the driver so the
modules that read a hunt's `run.json` argv need not import it."""

import argparse

from protocol import DEFAULT_WORKERS


def _parse_seeds(text):
    start, _, end = text.partition(":")
    if not _:
        raise argparse.ArgumentTypeError(f"--seeds wants START:END, got {text!r}")
    return int(start), int(end)


def _merge_seeds_token(argv):
    """Merge a bare `--seeds VALUE` pair into one `--seeds=VALUE` token before
    argparse sees it. `--seeds` accepts a negative start ("-3:-2"), and the
    two-token form parses only on Python 3.14+ (3.11-3.13 raise "expected one
    argument"), while `--seeds=-3:-2` parses everywhere. Returns a new list:
    the caller's argv is used verbatim for run.json's recorded-run comparison.
    """
    merged = []
    i = 0
    while i < len(argv):
        if argv[i] == "--seeds" and i + 1 < len(argv):
            merged.append(f"--seeds={argv[i + 1]}")
            i += 2
            continue
        merged.append(argv[i])
        i += 1
    return merged


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="hunt")
    parser.add_argument("--out", required=True)
    parser.add_argument("--seeds", required=True, type=_parse_seeds)
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument("--force-load", action="store_true")
    parser.add_argument("--no-verify", action="store_true")
    return parser.parse_args(_merge_seeds_token(argv))
