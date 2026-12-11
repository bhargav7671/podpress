"""The Pod: the 6-stage pipeline.

    Trigger -> Detect -> Generate -> Verify -> Approve -> Apply/Audit

Each stage hands its result to the next. The Pod prints clear stage headers and
delegates the heavy lifting to the per-stage modules. It is deliberately thin so
the loop is easy to read and extend (an in-admin agent or a safe-deploy stage
plug in at the ends without touching the middle).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from podpress import approve as approve_stage
from podpress import audit as audit_stage
from podpress import detect as detect_stage
from podpress import generate as generate_stage
from podpress import verify as verify_stage
from podpress.approve import _out, _rule


@dataclass
class PipelineConfig:
    spec_text: str
    theme_path: str
    auto_yes: bool = False
    dry_run: bool = False
    out_dir: Optional[str] = None
    audit_path: Path = audit_stage.DEFAULT_AUDIT_PATH
    show_diffs: bool = True


@dataclass
class PodResult:
    detected: "detect_stage.ThemeContext"
    approved: bool = False
    applied: bool = False
    written: List[dict] = field(default_factory=list)
    audit_entry: Optional[dict] = None
    verify_passed: bool = False


class Pod:
    """Runs the adaptive generate-and-approve loop for a single spec."""

    def run(self, config: PipelineConfig) -> PodResult:
        # -- Stage 1: Trigger ------------------------------------------------
        _rule("Stage 1 - Trigger")
        _out(f"Spec : {config.spec_text}")
        _out(f"Theme: {config.theme_path}")
        if config.dry_run:
            _out("Mode : dry-run (nothing will be written)")

        # -- Stage 2: Detect -------------------------------------------------
        _rule("Stage 2 - Detect")
        ctx = detect_stage.detect(config.theme_path)
        for line in ctx.summary_lines():
            _out("  " + line)

        result = PodResult(detected=ctx)

        # -- Stage 3: Generate ----------------------------------------------
        _rule("Stage 3 - Generate")
        spec = generate_stage.parse_spec(config.spec_text)
        gen = generate_stage.generate(config.spec_text, ctx)
        _out(f"Engine: {gen.engine_label}")
        _out(f"Proposed {len(gen.files)} file(s):")
        for path in sorted(gen.files):
            _out(f"  + {path}")

        # -- Stage 4: Verify -------------------------------------------------
        _rule("Stage 4 - Verify")
        verified = verify_stage.verify(gen.files, ctx)
        for check in verified.checks:
            _out("  " + check.line())
        if verified.autofixed:
            _out("  (an auto-fix pass was applied; results above are post-fix)")
        result.verify_passed = verified.passed
        if not verified.passed:
            _out("")
            _out("Verification still has failures after the auto-fix pass. "
                 "The change will be shown but not applied.")

        # -- Stage 5: Approve ------------------------------------------------
        out_dir = Path(config.out_dir).expanduser().resolve() if config.out_dir \
            else Path(ctx.theme_path)
        approve_stage.render_summary(
            spec, ctx, gen, verified, out_dir, show_diffs=config.show_diffs
        )

        if config.dry_run:
            _out("")
            _out("Dry-run complete. No files written, no audit entry recorded.")
            result.approved = False
            return result

        if not verified.passed:
            _out("")
            _out("Not applying: verification did not pass. Nothing written.")
            return result

        approved = approve_stage.confirm(auto_yes=config.auto_yes)
        result.approved = approved
        if not approved:
            _out("")
            _out("Rejected. Nothing written, no audit entry recorded.")
            return result

        # -- Stage 6: Apply + Audit -----------------------------------------
        _rule("Stage 6 - Apply + Audit")
        written = audit_stage.apply_files(verified.files, out_dir)
        for record in written:
            tag = " (overwrote existing)" if record["overwrote_existing"] else ""
            _out(f"  wrote {record['path']} ({record['bytes']} bytes){tag}")

        # Record a cwd-relative theme path when the theme lives under the working
        # directory, so committed audit samples stay portable (no home path).
        audit_theme_path = ctx.theme_path
        try:
            audit_theme_path = str(Path(ctx.theme_path).relative_to(Path.cwd()))
        except ValueError:
            pass

        entry = audit_stage.write_audit_entry(
            audit_path=config.audit_path,
            theme_path=audit_theme_path,
            theme_type=ctx.theme_type,
            spec_text=config.spec_text,
            engine_label=gen.engine_label,
            written=written,
            checks=verified.checks,
            autofixed=verified.autofixed,
            dry_run=False,
        )
        _out(f"  audit entry appended to {config.audit_path}")

        result.applied = True
        result.written = written
        result.audit_entry = entry
        return result
