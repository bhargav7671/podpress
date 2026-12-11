"""Stage 6: Apply + Audit.

On approval, write the proposed files into the theme (under `blocks/<slug>/`,
noting any overwrite) and append an audit entry to an append-only JSONL log. The
audit log is the trust record: every run that writes files leaves a timestamped
entry with the spec, the theme, the files written, the checks, and the approver.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

from podpress.verify import Check

DEFAULT_AUDIT_PATH = Path("audit") / "podpress-audit.jsonl"


def apply_files(files: Dict[str, str], out_dir: Path) -> List[dict]:
    """Write files under out_dir. Returns per-file records (path + overwrite flag)."""
    written: List[dict] = []
    for rel_path, content in sorted(files.items()):
        target = out_dir / rel_path
        overwrite = target.exists()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        written.append({"path": rel_path, "bytes": len(content.encode("utf-8")),
                        "overwrote_existing": overwrite})
    return written


def write_audit_entry(
    audit_path: Path,
    theme_path: str,
    theme_type: str,
    spec_text: str,
    engine_label: str,
    written: List[dict],
    checks: List[Check],
    autofixed: bool,
    approver: str = "cli",
    dry_run: bool = False,
) -> dict:
    """Append one JSONL audit entry and return it."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "approver": approver,
        "engine": engine_label,
        "theme_path": theme_path,
        "theme_type": theme_type,
        "spec": spec_text,
        "dry_run": dry_run,
        "autofixed": autofixed,
        "files": written,
        "checks": [
            {"id": c.check_id, "status": c.status, "label": c.label, "detail": c.detail}
            for c in checks
        ],
    }
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")
    return entry
