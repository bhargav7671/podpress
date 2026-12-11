"""Entry point so the pod runs as `python -m podpress ...` from the repo root."""

from __future__ import annotations

import sys

from podpress.cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
