"""Command-line interface and orchestration.

    python -m podpress detect   --theme <path>
    python -m podpress generate "<spec text>" --theme <path> [--spec-file <path>]
                           [--yes] [--dry-run] [--out <dir>] [--no-diff]
                           [--audit <path>]

`detect` just prints the inferred ThemeContext (a great, fast demo). `generate`
runs the full 6-stage pipeline.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import List, Optional

from podpress import __version__
from podpress import audit as audit_stage
from podpress.approve import _out, _rule
from podpress.detect import detect
from podpress.framework import PipelineConfig, Pod


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pod",
        description="PodPress - the WordPress dev agent that learns your codebase.",
    )
    parser.add_argument("--version", action="version", version=f"PodPress {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_detect = sub.add_parser("detect", help="Detect and print a theme's conventions.")
    p_detect.add_argument("--theme", required=True, help="Path to the theme directory.")

    p_gen = sub.add_parser("generate", help="Generate a block to a plain-English spec.")
    p_gen.add_argument("spec", nargs="?", default="", help="The plain-English spec text.")
    p_gen.add_argument("--theme", required=True, help="Path to the target theme directory.")
    p_gen.add_argument("--spec-file", help="Read the spec from a file instead of the argument.")
    p_gen.add_argument("--yes", action="store_true", help="Auto-approve (demos / CI).")
    p_gen.add_argument("--dry-run", action="store_true",
                       help="Detect + generate + verify + diff, but never write.")
    p_gen.add_argument("--out", help="Write under this directory instead of the theme.")
    p_gen.add_argument("--no-diff", action="store_true", help="Hide the unified diffs.")
    p_gen.add_argument("--audit", default=str(audit_stage.DEFAULT_AUDIT_PATH),
                       help="Audit log path (JSONL).")
    return parser


def _load_spec(args) -> str:
    if args.spec_file:
        text = Path(args.spec_file).expanduser().read_text(encoding="utf-8")
        # A spec file may be Markdown; use the first non-heading, non-empty line
        # as the spec, falling back to the whole stripped body.
        for line in text.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and not stripped.startswith(">"):
                return stripped
        return text.strip()
    return args.spec.strip()


def cmd_detect(args) -> int:
    ctx = detect(args.theme)
    _rule("Detected theme context")
    for line in ctx.summary_lines():
        _out("  " + line)
    return 0


def cmd_generate(args) -> int:
    spec_text = _load_spec(args)
    if not spec_text:
        _out("No spec provided. Pass a spec string or --spec-file.")
        return 2

    config = PipelineConfig(
        spec_text=spec_text,
        theme_path=args.theme,
        auto_yes=args.yes,
        dry_run=args.dry_run,
        out_dir=args.out,
        audit_path=Path(args.audit),
        show_diffs=not args.no_diff,
    )
    pod = Pod()
    result = pod.run(config)

    # Exit code: 0 if the run was healthy (applied, or a clean dry-run, or a
    # deliberate rejection). Non-zero only when verification failed.
    if not result.verify_passed:
        return 1
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "detect":
            return cmd_detect(args)
        if args.command == "generate":
            return cmd_generate(args)
    except FileNotFoundError as exc:
        _out(f"Error: {exc}")
        return 2
    parser.print_help()
    return 2
