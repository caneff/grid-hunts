# The Pants resolve, one list: `uv export` of uv.lock, every package pinned, so
# the resolve cannot pick a version uv.lock does not hold. `just pants-lock`
# rewrites requirements.txt and the lock together.
python_requirements(name="reqs", source="requirements.txt")
