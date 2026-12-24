# A second solver behind `query.py`

`finders/query/query.py` stays on CP-SAT. It gets no solver-neutral backend
layer, and no PySAT or clingo adapter.

## Why this is out of scope

Three finders plug into `query.py`: `halver_between`, `halver_lockout` and
`isofill_greatest`, each with a CP-SAT model. The halver finders answer their
board questions on it. U-Bahn, the finder that runs on clingo, answers its own
through `hybrid_finder.py classify`.

The one measured cost was isofill at 10x10, where the CP-SAT model timed out
at 1800 s proving a hit unique. #202 fixed that where it mattered, in
`isofill_finder.py verify`, which now takes its second proof from PySAT lazy
cuts (`docs/research/2026-12-23-isofill-greatest-second-proof-timing.md`).

An adapter layer would give every question (`forced`, `enumerate`, `max`,
`drop-one`) a second solver path to keep correct, for one finder.

What this leaves: `query.py` on a 10x10 isofill board still asks the CP-SAT
model, and will probably time out.

## When to look again

A new 10x10 isofill + greatest-line hunt that needs board questions answered.
Start with `feasible` and `unique` for that finder alone, on the engine
`verify` uses, not with the general layer.

## Prior requests

- #244: "Evaluate making finders/query/ multi-backend across CP-SAT, PySAT, and clingo"
