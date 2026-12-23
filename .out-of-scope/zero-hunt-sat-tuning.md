# SAT tuning of the U-Bahn zero-given cut loop

This repo does not tune `zero_hunt.py`'s PySAT cut loop further: no periodic
rebuild of the checker, no deletion-based shrinking of its cores, no phase
bias, and no static lex-leader symmetry breaking on its master.

## Why this is out of scope

Three of the four were benchmarked on the rt4 run to 14 clues, and none paid
(`docs/research/2026-12-09-gemini-review-verdicts.md`, § Benchmark; base 182 s,
identical runs vary by about 15%):

- Rebuilding the checker every 5,000 calls took 180 s. The dead clauses it
  clears number about 18,000, not the 1.26M first claimed.
- Phase bias took 196 s.
- Core deletion took 426 s, 2.3x slower, and shrank the cores by 5%.

Lex-leader breaking was never measured. The profile put the largest share of
the time in Python's `cut()`, not in either solver.

`zero_hunt.py` is also no longer the hunt to run. The zero-given hunt is
`finders/ubahn/zero_all.py` on the shared cut loop (`finders/hunt/cegar.py`),
whose master and checker are clingo, so these PySAT changes do not carry over.

## Prior requests

- #217: "Benchmark zero_hunt.py check rebuild, core deletion, and phase bias"
