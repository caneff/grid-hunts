# finders/halver/AGENTS.md

The rules every finder shares: `finders/AGENTS.md`.

The shared halver layer. It has no suite of its own: a change here runs the
suites that import it, both finders' among them (Pants, `docs/pants.md`).

- `halver_brute.py` shares no code with `halver_rules.py`; a disagreement
  between them is the signal. Keep it so.
- `halver_brute.c` mirrors `halver_brute.py`: change both together.
- A line type plugs in with a `post`, a `line_holds` and a `narrowing` step.
