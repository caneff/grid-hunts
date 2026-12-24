[doc("The gate, every suite run afresh: lint plus every finder test except the slow ones, no cached result.")]
check:
    bash tests/all.sh --force

[doc("Lint the finders and research scripts, and check uv.lock matches pyproject.toml.")]
lint:
    bash tests/all.sh --group lint

[doc("Auto-fix and format the finders and research scripts in place.")]
fmt:
    uv run ruff check --fix finders tests docs/research
    uv run ruff format finders tests docs/research

[doc("Rewrite the Pants lock from uv.lock; run it when tests/test_pants_lock.py says the two disagree.")]
pants-lock:
    uv export --frozen --no-hashes --no-emit-project --no-annotate --no-header --no-emit-package ruff --no-emit-package ty > 3rdparty/requirements.txt
    pants generate-lockfiles

[doc("Every finder test except the slow ones, found by glob; a suite whose inputs have not changed is reported from the cache.")]
test:
    bash tests/all.sh --group test

[doc("Slow finder tests: CI runs them nightly; by hand too.")]
test-slow:
    bash tests/all.sh --group slow
