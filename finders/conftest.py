"""Let every finder's tests run in one pytest process.

Each finder folder is a set of scripts that import their neighbours by bare
name (ADR 0001), and several folders hold a `brute`, `hunt` or `model` of
their own. A process keeps one module per name, so each folder gets its own
`sys.modules` entries and `sys.path`, swapped in before its files are imported
and before its tests run."""

import sys
from pathlib import Path

import pytest

FINDERS = Path(__file__).resolve().parent
BASE_PATH = list(sys.path)
_saved = {}  # folder -> (its modules, its sys.path)
_current = None


def _finder_modules():
    """The loaded modules that are files under `finders/`."""
    return {
        name: module
        for name, module in sys.modules.items()
        if (getattr(module, "__file__", None) or "").startswith(f"{FINDERS}/")
        and not name.endswith("conftest")
    }


def _enter(folder):
    global _current
    if folder == _current:
        return
    modules = _finder_modules()
    if _current is not None:
        _saved[_current] = (modules, list(sys.path))
    for name in modules:
        del sys.modules[name]
    modules, path = _saved.get(folder, ({}, BASE_PATH))
    sys.modules.update(modules)
    sys.path[:] = path
    _current = folder


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector):
    if isinstance(collector, pytest.Module):
        _enter(collector.path.parent)
    return (yield)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol(item):
    _enter(item.path.parent)
    return (yield)
