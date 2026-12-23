# A separate folder for live hunt scripts

Live setting and hunt scripts stay beside their notes under `docs/research/`.
This repo does not add a third code location for them, whether named
`experiments/`, `lab/<date-slug>/` or anything else.

## Why this is out of scope

The real gap reviews keep pointing at was that nothing checked those scripts.
The gate's ruff now covers `docs/research` (#213, 2026-12-20), which closed
that gap without moving any file.

Moving them would cost more than it buys:

- 214 scripts move, and finder code and tests read some research files by
  path (`counting_shaded/six-by-six-unique.jsonl`), so every such path
  moves with them.
- A third place for code splits the "where does this live" answer again,
  and the review that proposed `lab/` itself says agents route around the
  ceremony they do not want; a new folder with its own rules invites the
  same.
- Promotion to `finders/` on reuse already happens through the finder
  rules in `finders/AGENTS.md`; a staging folder adds no gate to it.

Chris's ruling, 2026-12-20 triage.

## Prior requests

- #213 — "Separate hunt scripts, prose, and catalogues out of docs/research" (only its lint part was built)
- #242 — "Evaluate formalizing a low-ceremony lab/<date-slug>/ tier for live setting scripts"
