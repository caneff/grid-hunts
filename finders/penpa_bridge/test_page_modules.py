"""The bridge's page modules under `node --test` (#255): the shell's marks,
card, settings, genre pick and tip-drag, and each genre's page module, with a
fake `pu`, `fetch` and `localStorage`.

    uv run finders/penpa_bridge/test_page_modules.py
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "hunt"))
# isort: split
from cli_checks import check, finish

SUITES = (
    HERE / "marks.test.mjs",
    HERE / "card.test.mjs",
    HERE / "settings.test.mjs",
    HERE / "genre_pick.test.mjs",
    HERE / "tipdrag.test.mjs",
    HERE.parent / "ubahn" / "thermo_page.test.mjs",
)


def main():
    run = subprocess.run(
        ["node", "--test", "--test-reporter=spec", *map(str, SUITES)],
        capture_output=True,
        text=True,
    )
    print(run.stdout + run.stderr)
    check(f"node --test passes ({len(SUITES)} files)", run.returncode == 0)
    finish()


if __name__ == "__main__":
    main()
