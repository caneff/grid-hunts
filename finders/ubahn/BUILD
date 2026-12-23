code_dir(
    edges={
        # The finders and timers each test starts as a subprocess.
        "test_penpa.py": ["./ubahn_finder.py:py"],
        "test_ubahn_battenberg_e2e.py": ["./brute.py:py", "./hybrid_finder.py:py"],
        "test_spec_117_e2e.py": ["./brute.py:py", "./hybrid_finder.py:py"],
        "test_ubahn_hunt.py": ["./ubahn_finder.py:py"],
        # Starts the hunt, and the research script it was ported from (a path
        # under docs/research, which no BUILD file owns).
        "test_zero_all.py": ["./zero_all.py:py", "./network.py:py", "docs/research:zero_all_given"],
        "test_ubahn_time_engines.py": ["docs/research:hybrid_engine_timing"],
        "test_ubahn_brute.py": ["./hybrid_finder.py:py", "./ubahn_finder.py:py"],
        "test_ubahn_hybrid_e2e.py": [
            "./brute.py:py",
            "./hybrid_finder.py:py",
            "./time_engines.py:py",
            "./ubahn_finder.py:py",
        ],
        "test_ubahn_hybrid_links.py": ["./hybrid_finder.py:py"],
        # Reads the sources for an import of the command line.
        "test_ubahn_hybrid_searches.py": ["./hybrid_finder.py:py"],
        "test_ubahn_battenberg_hunt.py": ["./hybrid_finder.py:py"],
        "test_ubahn_fewest_markings.py": ["./hybrid_finder.py:py"],
        "test_ubahn_fewest_markings_e2e.py": ["./hybrid_finder.py:py"],
        "test_ubahn_hybrid_bananas.py": ["./hybrid_finder.py:py"],
        "test_ubahn_hybrid_hunt.py": ["./hybrid_finder.py:py"],
        "test_ubahn_hybrid_sat_hunt.py": ["./hybrid_finder.py:py"],
        "test_ubahn_number_circles_hunt.py": ["./hybrid_finder.py:py"],
        # Also: `render` is finders/hunt's, on its sys.path, not counting_shaded's.
        "hybrid_render.py": ["finders/hunt/render.py:py"],
        "test_ubahn_hybrid_render.py": ["./hybrid_finder.py:py"],
    }
)
