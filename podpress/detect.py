"""Stage 2: Detect.

Parse an existing WordPress theme and infer its conventions into a ThemeContext.
This runs with the standard library only and degrades gracefully on a sparse
theme (missing files simply yield empty / unknown fields rather than errors).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class ThemeContext:
    """Everything the generator needs to match a theme.

    Populated by `detect()`. Printed by `python -m podpress detect`.
    """

    theme_path: str
    theme_name: str = "Unknown Theme"
    theme_type: str = "classic"  # "block" (FSE, has theme.json) or "classic"
    text_domain: str = "textdomain"
    prefix: str = "theme_"
    has_theme_json: bool = False
    color_tokens: list = field(default_factory=list)
    spacing_tokens: list = field(default_factory=list)
    font_families: list = field(default_factory=list)
    uses_acf: bool = False
    build_tooling: str = "none"  # "@wordpress/scripts" or "none"
    coding_standard: str = "unknown"  # "phpcs.xml" or "unknown"

    # ---- convenience helpers used by generate/approve -------------------------

    def primary_color(self) -> Optional[str]:
        """Return the most likely primary color slug, if any token was found."""
        if not self.color_tokens:
            return None
        for preferred in ("primary", "accent", "contrast"):
            if preferred in self.color_tokens:
                return preferred
        return self.color_tokens[0]

    def primary_spacing(self) -> Optional[str]:
        return self.spacing_tokens[0] if self.spacing_tokens else None

    def primary_font(self) -> Optional[str]:
        return self.font_families[0] if self.font_families else None

    def summary_lines(self) -> list:
        """Human-readable lines for the detect command and the approval screen."""
        return [
            f"Theme name      : {self.theme_name}",
            f"Theme type      : {self.theme_type}",
            f"Text domain     : {self.text_domain}",
            f"Function prefix : {self.prefix}",
            f"theme.json      : {'yes' if self.has_theme_json else 'no'}",
            f"Color tokens    : {', '.join(self.color_tokens) or '(none)'}",
            f"Spacing tokens  : {', '.join(self.spacing_tokens) or '(none)'}",
            f"Font families   : {', '.join(self.font_families) or '(none)'}",
            f"Uses ACF        : {'yes' if self.uses_acf else 'no'}",
            f"Build tooling   : {self.build_tooling}",
            f"Coding standard : {self.coding_standard}",
        ]


# --------------------------------------------------------------------------- #
# Low-level readers. Each is defensive: a missing file returns a neutral value.
# --------------------------------------------------------------------------- #

def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except (OSError, UnicodeError):
        return ""


def _parse_style_header(theme_dir: Path) -> dict:
    """Read the WordPress style.css header block (Theme Name, Text Domain, ...)."""
    header: dict = {}
    text = _read_text(theme_dir / "style.css")
    if not text:
        return header
    # The header lives in the first comment block.
    comment = text.split("*/", 1)[0]
    for line in comment.splitlines():
        m = re.match(r"\s*\*?\s*([A-Za-z ]+):\s*(.+?)\s*$", line)
        if m:
            key = m.group(1).strip().lower()
            header[key] = m.group(2).strip()
    return header


def _parse_theme_json(theme_dir: Path) -> Optional[dict]:
    path = theme_dir / "theme.json"
    if not path.exists():
        return None
    try:
        return json.loads(_read_text(path))
    except (ValueError, OSError):
        return None


def _tokens_from_theme_json(data: dict) -> tuple:
    """Pull color/spacing/font preset slugs out of a theme.json v2 settings block."""
    colors: list = []
    spacing: list = []
    fonts: list = []
    settings = data.get("settings", {}) if isinstance(data, dict) else {}

    palette = settings.get("color", {}).get("palette", [])
    for item in palette:
        slug = item.get("slug")
        if slug:
            colors.append(slug)

    spacing_sizes = settings.get("spacing", {}).get("spacingSizes", [])
    for item in spacing_sizes:
        slug = item.get("slug")
        if slug:
            spacing.append(str(slug))

    font_families = settings.get("typography", {}).get("fontFamilies", [])
    for item in font_families:
        slug = item.get("slug")
        if slug:
            fonts.append(slug)

    return colors, spacing, fonts


def _php_files(theme_dir: Path) -> list:
    return sorted(theme_dir.rglob("*.php"))


def _detect_prefix(theme_dir: Path, fallback: str) -> str:
    """Infer the project's function-name prefix by frequency.

    We scan `function <name>_...(` declarations and take the most common leading
    token followed by an underscore. This is how a human skims an unfamiliar
    theme for its naming convention.
    """
    counts: dict = {}
    pattern = re.compile(r"function\s+([a-z0-9]+)_[a-z0-9_]+\s*\(", re.IGNORECASE)
    for php in _php_files(theme_dir):
        for match in pattern.findall(_read_text(php)):
            token = match.lower()
            # Ignore generic WordPress-ish tokens that are not project prefixes.
            if token in {"wp", "the", "get", "is", "add", "register", "my"}:
                continue
            counts[token] = counts.get(token, 0) + 1
    if not counts:
        return fallback
    best = max(counts.items(), key=lambda kv: kv[1])[0]
    return f"{best}_"


def _detect_acf(theme_dir: Path) -> bool:
    needles = ("acf_add_local_field_group", "register_field_group",
               "acf_register_block_type", "get_field(")
    for php in _php_files(theme_dir):
        text = _read_text(php)
        if any(n in text for n in needles):
            return True
    return False


def _detect_build_tooling(theme_dir: Path) -> str:
    pkg = theme_dir / "package.json"
    if pkg.exists():
        text = _read_text(pkg)
        if "@wordpress/scripts" in text:
            return "@wordpress/scripts"
        return "npm (custom)"
    return "none"


def _detect_coding_standard(theme_dir: Path) -> str:
    for name in ("phpcs.xml", "phpcs.xml.dist", ".phpcs.xml"):
        if (theme_dir / name).exists():
            return name
    return "unknown"


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #

def detect(theme_path: str) -> ThemeContext:
    """Inspect a theme directory and return a populated ThemeContext."""
    theme_dir = Path(theme_path).expanduser().resolve()
    if not theme_dir.is_dir():
        raise FileNotFoundError(f"Theme path is not a directory: {theme_dir}")

    ctx = ThemeContext(theme_path=str(theme_dir), theme_name=theme_dir.name)

    header = _parse_style_header(theme_dir)
    if header.get("theme name"):
        ctx.theme_name = header["theme name"]
    if header.get("text domain"):
        ctx.text_domain = header["text domain"]

    theme_json = _parse_theme_json(theme_dir)
    if theme_json is not None:
        ctx.has_theme_json = True
        ctx.theme_type = "block"
        colors, spacing, fonts = _tokens_from_theme_json(theme_json)
        ctx.color_tokens = colors
        ctx.spacing_tokens = spacing
        ctx.font_families = fonts
    else:
        ctx.theme_type = "classic"

    # Fall back to a text-domain-derived prefix if the scan finds nothing.
    prefix_fallback = f"{re.sub(r'[^a-z0-9]', '', ctx.text_domain.lower()) or 'theme'}_"
    ctx.prefix = _detect_prefix(theme_dir, prefix_fallback)

    ctx.uses_acf = _detect_acf(theme_dir)
    ctx.build_tooling = _detect_build_tooling(theme_dir)
    ctx.coding_standard = _detect_coding_standard(theme_dir)

    return ctx
