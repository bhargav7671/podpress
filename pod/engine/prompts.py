# =============================================================================
# IP-SAFETY NOTE (read this before extending the prompts below)
#
# This file contains SIMPLIFIED, reference prompts for demonstration. DM WebSoft's
# production WP Dev Pod uses a proprietary prompt and evaluation layer
# (convention-inference, reliability tuning, and an internal eval harness) that is
# not included in this public reference implementation.
#
# The prompts here are deliberately a single, readable pass. They are good enough
# to produce correct, theme-matched blocks for the bundled samples, but they are
# NOT the multi-step inference-and-eval chain the product ships. That chain is the
# moat boundary. Keep this file honest: the public prompts really are simplified.
# =============================================================================
"""Reference prompts for the public WP Dev Pod engine.

These prompts are consumed by pod/llm.py when a live Claude key is present. In
mock mode they are never sent anywhere; the deterministic engine builds the same
shaped artifacts from the detected ThemeContext so the demo runs with no key and
no network.
"""

from __future__ import annotations

# Short system framing. Intentionally plain - the production system prompt is not
# shipped here.
SYSTEM_PROMPT = (
    "You are a senior WordPress engineer. You write correct, maintainable block "
    "code that matches the conventions of an existing theme. You always escape "
    "output, use the theme's text domain for every user-facing string, and follow "
    "WordPress coding standards. You never invent build tooling the theme does not "
    "have."
)


def build_generation_prompt(spec_text: str, context_summary: str, field_lines: str) -> str:
    """Return the user prompt for the generation step.

    `context_summary` is a plain-text dump of the detected ThemeContext (theme
    type, text domain, prefix, tokens, ACF usage). `field_lines` is the parsed
    field list from the spec. This is one pass, by design.
    """
    return (
        "Generate a WordPress block to the following plain-English spec, matched to "
        "the detected theme.\n\n"
        f"SPEC:\n{spec_text}\n\n"
        f"PARSED FIELDS:\n{field_lines}\n\n"
        f"DETECTED THEME CONTEXT:\n{context_summary}\n\n"
        "Rules:\n"
        "- If the theme is a block (FSE) theme, produce a native Gutenberg block: "
        "block.json, render.php, and a block style.css. Reference the theme's "
        "theme.json preset tokens via CSS custom properties.\n"
        "- If the theme is a classic theme that uses ACF, produce an ACF block: a "
        "field-group registration PHP file using the theme's function prefix, and a "
        "block template PHP file that reads fields with get_field().\n"
        "- Use the theme's text domain for every translatable string.\n"
        "- Escape every echoed value (esc_html, esc_attr, wp_kses_post).\n"
        "- Return a JSON object mapping each relative file path to its full contents, "
        "and nothing else.\n"
    )


def build_autofix_prompt(failed_checks: str, files_summary: str) -> str:
    """Return the user prompt for the single auto-fix pass.

    Used only in live mode when verify reports failures. Mock mode applies
    deterministic fixes instead of calling this.
    """
    return (
        "The generated block failed these verification checks:\n"
        f"{failed_checks}\n\n"
        "Here are the current files:\n"
        f"{files_summary}\n\n"
        "Fix ONLY the reported issues (escaping, text domain, i18n, block.json "
        "fields). Keep everything else identical. Return the corrected files as a "
        "JSON object mapping relative file path to full contents, and nothing else.\n"
    )
