"""Stage 5: Approve.

Render a clean, human-readable summary of the proposed change: the file list, a
plain-English explanation of what the block does and HOW it was adapted to this
theme, the checks report, and a unified diff per new file. Then gate on human
approval (y/N). `--yes` auto-approves for demos and CI. On reject, nothing is
written.

Uses `rich` for colour when available and falls back to plain text otherwise, so
the pod runs with no third-party dependency installed.
"""

from __future__ import annotations

import difflib
import os
from pathlib import Path
from typing import Dict, List

from podpress.detect import ThemeContext
from podpress.generate import BlockSpec
from podpress.llm import GenerationResult
from podpress.verify import VerifyResult

# WP_DEV_POD_PLAIN forces plain text (used by the demo for clean, deterministic
# captured logs). Interactive runs use rich when it is installed.
_FORCE_PLAIN = bool(os.environ.get("WP_DEV_POD_PLAIN"))

try:  # optional pretty output
    from rich.console import Console
    _console = None if _FORCE_PLAIN else Console()
    _RICH = not _FORCE_PLAIN
except Exception:  # pragma: no cover - fallback path
    _console = None
    _RICH = False


def _out(text: str = "") -> None:
    # markup=False so bracketed text like "[mock engine]" or "[PASS]" is printed
    # literally and not parsed as rich markup tags.
    if _RICH:
        _console.print(text, highlight=False, markup=False)
    else:
        print(text)


def _rule(title: str) -> None:
    if _RICH:
        _console.rule(f"[bold]{title}")
    else:
        print("\n" + "=" * 70)
        print(title)
        print("=" * 70)


def unified_diff_for_new_file(path: str, content: str, theme_dir: Path) -> str:
    """Diff a proposed file against what currently exists on disk (usually empty)."""
    target = theme_dir / path
    if target.exists():
        existing = target.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
        fromfile = f"a/{path}"
    else:
        existing = []
        fromfile = "/dev/null"
    new = content.splitlines(keepends=True)
    diff = difflib.unified_diff(existing, new, fromfile=fromfile, tofile=f"b/{path}")
    return "".join(diff)


def _colour_diff(diff_text: str) -> None:
    for line in diff_text.splitlines():
        if _RICH:
            if line.startswith("+") and not line.startswith("+++"):
                _console.print(line, style="green", highlight=False, markup=False)
            elif line.startswith("-") and not line.startswith("---"):
                _console.print(line, style="red", highlight=False, markup=False)
            elif line.startswith("@@"):
                _console.print(line, style="cyan", highlight=False, markup=False)
            else:
                _console.print(line, highlight=False, markup=False)
        else:
            print(line)


def render_summary(
    spec: BlockSpec,
    ctx: ThemeContext,
    gen: GenerationResult,
    verified: VerifyResult,
    theme_dir: Path,
    show_diffs: bool = True,
) -> None:
    """Print the full approval screen."""
    _rule("Stage 5 - Approve")

    _out(f"Engine: {gen.engine_label}")
    _out("")
    _out(f"Block: {spec.title}  (slug: {spec.slug})")
    _out("Fields: " + ", ".join(f"{f.name}:{f.type}" for f in spec.fields))
    _out("")

    _out("What will be created:")
    for path in sorted(verified.files):
        exists = (theme_dir / path).exists()
        marker = " (OVERWRITES existing file)" if exists else ""
        _out(f"  + {path}{marker}")
    _out("")

    _out("How it was adapted to this theme:")
    for note in gen.adaptation_notes:
        _out(f"  - {note}")
    _out("")

    _out("Verification checks:")
    for check in verified.checks:
        _out(f"  {check.line()}")
    if verified.autofixed:
        _out("  (auto-fix pass was applied before these results)")
    _out("")

    if show_diffs:
        _rule("Proposed diff")
        for path in sorted(verified.files):
            diff_text = unified_diff_for_new_file(path, verified.files[path], theme_dir)
            if diff_text:
                _colour_diff(diff_text)
                _out("")


def confirm(auto_yes: bool = False) -> bool:
    """Human-approval gate. Returns True to proceed, False to abort."""
    if auto_yes:
        _out("Approval: auto-approved via --yes")
        return True
    try:
        answer = input("Apply these changes? [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        _out("")
        return False
    return answer in ("y", "yes")
