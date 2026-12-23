# pytest loads conftest.py before the suite, which imports nothing from it.
# The suite also reads docs/research/counting_shaded; it runs as `uv run pytest`
# (tests/all.sh `outside_pants`), so only this edge reaches it from a change there.
code_dir(
    edges={
        "test_counting_shaded.py": ["./conftest.py:py", "docs/research:counting_shaded"]
    }
)
