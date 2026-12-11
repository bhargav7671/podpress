"""Detection picks up the right, DIFFERENT conventions from both sample themes."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import BLOCK_THEME, CLASSIC_THEME, run_module_tests  # noqa: E402

from podpress.detect import detect  # noqa: E402


def test_block_theme_is_block_with_tokens():
    ctx = detect(str(BLOCK_THEME))
    assert ctx.theme_type == "block", ctx.theme_type
    assert ctx.has_theme_json is True
    assert ctx.text_domain == "blocksample", ctx.text_domain
    assert ctx.prefix == "blocksample_", ctx.prefix
    assert "primary" in ctx.color_tokens, ctx.color_tokens
    assert ctx.spacing_tokens, "expected spacing tokens"
    assert "body" in ctx.font_families, ctx.font_families
    assert ctx.build_tooling == "@wordpress/scripts", ctx.build_tooling


def test_classic_theme_is_classic_with_acf():
    ctx = detect(str(CLASSIC_THEME))
    assert ctx.theme_type == "classic", ctx.theme_type
    assert ctx.has_theme_json is False
    assert ctx.text_domain == "classicco", ctx.text_domain
    assert ctx.prefix == "classicco_", ctx.prefix
    assert ctx.uses_acf is True
    assert ctx.color_tokens == [], ctx.color_tokens
    assert ctx.coding_standard == "phpcs.xml", ctx.coding_standard


def test_contexts_are_different():
    block = detect(str(BLOCK_THEME))
    classic = detect(str(CLASSIC_THEME))
    assert block.theme_type != classic.theme_type
    assert block.text_domain != classic.text_domain
    assert block.prefix != classic.prefix
    assert block.has_theme_json != classic.has_theme_json


if __name__ == "__main__":
    raise SystemExit(run_module_tests(dict(globals())))
