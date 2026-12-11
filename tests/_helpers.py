"""Shared test helpers: locate the repo root and sample themes, and make the
`pod` package importable when a test file is run directly with `python3`.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
THEMES = REPO_ROOT / "examples" / "themes"
BLOCK_THEME = THEMES / "block-theme-sample"
CLASSIC_THEME = THEMES / "classic-acf-sample"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def run_module_tests(namespace: dict) -> int:
    """Run every `test_*` callable in a module namespace. Returns an exit code.

    Lets each test file double as a plain script: `python3 tests/test_x.py`.
    """
    failures = 0
    for name, obj in sorted(namespace.items()):
        if name.startswith("test_") and callable(obj):
            try:
                obj()
                print(f"PASS {name}")
            except AssertionError as exc:
                failures += 1
                print(f"FAIL {name}: {exc}")
            except Exception as exc:  # noqa: BLE001 - surface any error in the runner
                failures += 1
                print(f"ERROR {name}: {exc!r}")
    print(f"\n{'all tests passed' if not failures else str(failures) + ' failure(s)'}")
    return 1 if failures else 0
