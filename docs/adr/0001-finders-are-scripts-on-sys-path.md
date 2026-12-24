# Finders are scripts on sys.path, not packages

Status: accepted (Chris, 2026-11-13, all-audits sweep triage, caneff/grid-hunts#113)

Every **finder** under `finders/` is a folder of standalone scripts that load
their neighbours with `sys.path.insert` and a bare module name. We keep it
that way and do not turn `finders/` into an importable package with
qualified imports. How the tests are run is not part of this decision (#216).

The package route was weighed and declined. It would let Pants infer edges
instead of reading the hand-kept `BUILD` lists that `tests/test_pants_edges.py`
polices, let `ty` and an import-linter contract run, and end the bare-name
collisions (`rules`, `brute`, `hunt`, `render`). But it touches every finder,
the `BUILD` layout in `docs/pants.md` and every subprocess-run test, in a
checkout several agents share, for one-off hunts that gain little from a type
checker. The collisions are already caught by the Pants edge check.

## Consequences

- No type checker runs in the gate, by choice and not because it cannot: `ty`
  resolves the bare-name imports when given each finder folder as an extra
  search path (`--extra-search-path`, one run per folder), and the gate still
  leaves it out (`ruff.toml`). `ty` is a dev dependency for a hand run only
  (#237). Tightening an `Any` to a named type,
  or writing a contract as a `typing.Protocol`, is documentation only and is
  not asked for by audits.
- A new finder folder still needs its `BUILD` file and its edges by hand
  (`docs/pants.md`).
