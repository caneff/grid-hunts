[doc("The gate: lint plus every finder test except the slow ones.")]
check: lint test

[doc("Lint the finders and research scripts, and check uv.lock matches pyproject.toml.")]
lint:
    bash tests/all.sh --group lint

[doc("Auto-fix and format the finders and research scripts in place.")]
fmt:
    uv run ruff check --fix finders tests docs/research
    uv run ruff format finders tests docs/research

[doc("Every finder test except the slow ones, found by glob.")]
test:
    bash tests/all.sh --group test

[doc("Slow finder tests, by hand.")]
test-slow:
    bash tests/all.sh --group slow
