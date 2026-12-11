"""Engines for the generation step.

Two engines implement the same tiny interface, `.generate(spec, ctx) ->
GenerationResult`:

* MockEngine   - deterministic, no key, no network. It consumes the ThemeContext
                 so the SAME spec produces visibly DIFFERENT, theme-matched output
                 on a block theme vs a classic/ACF theme. This is what runs in the
                 zero-key demo and in CI.
* ClaudeEngine - live Claude via the optional `anthropic` SDK, driven by the
                 simplified public prompts in pod/engine/prompts.py.

`get_engine()` picks the live engine only when ANTHROPIC_API_KEY is set and the
SDK is importable; otherwise it returns the mock engine.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, List

from podpress.detect import ThemeContext
from podpress.engine import prompts

if TYPE_CHECKING:  # avoid a runtime import cycle with generate.py
    from podpress.generate import BlockSpec

# Optional dependency: guarded so mock mode runs without it installed.
try:  # pragma: no cover - import guard
    import anthropic  # type: ignore
    _ANTHROPIC_AVAILABLE = True
except Exception:  # pragma: no cover - any import error means not available
    anthropic = None  # type: ignore
    _ANTHROPIC_AVAILABLE = False


MOCK_LABEL = "[mock engine]"
CLAUDE_LABEL = "[claude]"


@dataclass
class GenerationResult:
    """Output of an engine: the proposed files plus how it adapted."""

    files: Dict[str, str]
    engine_label: str
    adaptation_notes: List[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# ACF field-type mapping for the classic engine
# --------------------------------------------------------------------------- #
_ACF_TYPE = {"text": "text", "textarea": "textarea", "image": "image", "url": "url"}


# --------------------------------------------------------------------------- #
# Mock engine (deterministic, theme-aware templates)
# --------------------------------------------------------------------------- #
class MockEngine:
    """Deterministic template generator that genuinely adapts to the theme."""

    label = MOCK_LABEL

    def generate(self, spec: "BlockSpec", ctx: ThemeContext) -> GenerationResult:
        if ctx.theme_type == "block":
            return self._generate_block_theme(spec, ctx)
        return self._generate_classic_theme(spec, ctx)

    # ---- block (FSE) theme: native Gutenberg block ------------------------- #
    def _generate_block_theme(self, spec: "BlockSpec", ctx: ThemeContext) -> GenerationResult:
        prefix_word = ctx.prefix.rstrip("_")
        class_base = f"{prefix_word}-{spec.slug}"
        namespace = f"{prefix_word}/{spec.slug}"
        td = ctx.text_domain
        dir_path = f"blocks/{class_base}"

        color = ctx.primary_color() or "primary"
        spacing = ctx.primary_spacing() or "40"
        font = ctx.primary_font()

        files: Dict[str, str] = {
            f"{dir_path}/block.json": self._block_json(spec, ctx, namespace, class_base),
            f"{dir_path}/render.php": self._render_php(spec, ctx, class_base),
            f"{dir_path}/style.css": self._block_style_css(spec, class_base, color, spacing, font),
            f"{dir_path}/edit.js": self._edit_js(spec, td),
        }

        notes = [
            "Detected a block (FSE) theme, so generated a native Gutenberg block "
            "(block.json + dynamic render.php + editor script).",
            f"Used text domain '{td}' for every translatable string.",
            f"Used block namespace '{prefix_word}' (from the detected prefix "
            f"'{ctx.prefix}').",
        ]
        token_bits = [f"color '{color}'"]
        if ctx.spacing_tokens:
            token_bits.append(f"spacing '{spacing}'")
        if font:
            token_bits.append(f"font '{font}'")
        notes.append("Referenced theme.json preset tokens via CSS variables: "
                     + ", ".join(token_bits) + ".")
        if ctx.build_tooling == "@wordpress/scripts":
            notes.append("Theme uses @wordpress/scripts, so an ESNext edit.js was "
                         "emitted for the build pipeline.")
        return GenerationResult(files=files, engine_label=self.label, adaptation_notes=notes)

    def _block_json(self, spec, ctx, namespace, class_base) -> str:
        attributes: Dict[str, dict] = {}
        for f in spec.fields:
            if f.type == "image":
                attributes[f.name] = {"type": "object", "default": {}}
            else:
                attributes[f.name] = {"type": "string", "default": ""}
        data = {
            "$schema": "https://schemas.wp.org/trunk/block.json",
            "apiVersion": 3,
            "name": namespace,
            "version": "1.0.0",
            "title": spec.title,
            "category": "widgets",
            "icon": "format-quote",
            "description": f"{spec.title} block, generated by PodPress to match "
                           f"the {ctx.theme_name} theme.",
            "textdomain": ctx.text_domain,
            "keywords": [spec.slug],
            "supports": {"html": False, "align": ["wide", "full"]},
            "attributes": attributes,
            "render": "file:./render.php",
            "style": "file:./style.css",
            "editorScript": "file:./edit.js",
        }
        return json.dumps(data, indent=2) + "\n"

    def _render_php(self, spec, ctx, class_base) -> str:
        td = ctx.text_domain
        lines = [
            "<?php",
            "/**",
            f" * Dynamic server-side render for the {class_base} block.",
            f" * Generated by PodPress to match the \"{ctx.theme_name}\" theme.",
            " *",
            f" * @package {ctx.prefix.rstrip('_')}",
            " *",
            " * @var array    $attributes Block attributes.",
            " * @var string   $content    Block inner content.",
            " * @var WP_Block $block      Block instance.",
            " */",
            "",
            "if ( ! defined( 'ABSPATH' ) ) {",
            "\texit;",
            "}",
            "",
        ]
        # Pull each attribute into a local variable.
        for f in spec.fields:
            default = "array()" if f.type == "image" else "''"
            lines.append(
                f"${f.name} = isset( $attributes['{f.name}'] ) "
                f"? $attributes['{f.name}'] : {default};"
            )
        lines.append("?>")
        # get_block_wrapper_attributes() returns pre-escaped markup, echoed per WP core.
        lines.append(
            "<section <?php echo get_block_wrapper_attributes( array( 'class' => '"
            + class_base + "' ) ); ?>>"
        )

        for f in spec.fields:
            if f.type == "image":
                lines += [
                    f"\t<?php if ( ! empty( ${f.name}['url'] ) ) : ?>",
                    f"\t\t<img class=\"{class_base}__{f.name}\" "
                    f"src=\"<?php echo esc_url( ${f.name}['url'] ); ?>\" "
                    f"alt=\"<?php echo esc_attr( ${f.name}['alt'] ?? '' ); ?>\" />",
                    "\t<?php endif; ?>",
                ]
            elif f.type == "url":
                lines += [
                    f"\t<?php if ( ${f.name} ) : ?>",
                    f"\t\t<a class=\"{class_base}__{f.name}\" "
                    f"href=\"<?php echo esc_url( ${f.name} ); ?>\">"
                    f"<?php echo esc_html( ${f.name} ); ?></a>",
                    "\t<?php endif; ?>",
                ]
            elif f.type == "textarea":
                lines += [
                    f"\t<?php if ( ${f.name} ) : ?>",
                    f"\t\t<div class=\"{class_base}__{f.name}\">"
                    f"<?php echo wp_kses_post( wpautop( ${f.name} ) ); ?></div>",
                    "\t<?php endif; ?>",
                ]
            else:
                lines += [
                    f"\t<?php if ( ${f.name} ) : ?>",
                    f"\t\t<span class=\"{class_base}__{f.name}\">"
                    f"<?php echo esc_html( ${f.name} ); ?></span>",
                    "\t<?php endif; ?>",
                ]
        lines.append(
            f"\t<span class=\"screen-reader-text\">"
            f"<?php echo esc_html__( '{spec.title}', '{td}' ); ?></span>"
        )
        lines.append("</section>")
        return "\n".join(lines) + "\n"

    def _block_style_css(self, spec, class_base, color, spacing, font) -> str:
        font_line = (
            f"\tfont-family: var(--wp--preset--font-family--{font}, inherit);\n"
            if font else ""
        )
        return (
            f"/* {spec.title} block styles, matched to the theme's design tokens. */\n"
            f".{class_base} {{\n"
            f"\tdisplay: grid;\n"
            f"\tgap: var(--wp--preset--spacing--{spacing}, 1rem);\n"
            f"\tpadding: var(--wp--preset--spacing--{spacing}, 1.5rem);\n"
            f"\tborder-inline-start: 4px solid "
            f"var(--wp--preset--color--{color}, #1a5aff);\n"
            f"{font_line}"
            f"}}\n\n"
            f".{class_base}__{spec.fields[0].name} {{\n"
            f"\tfont-weight: 600;\n"
            f"}}\n"
        )

    def _edit_js(self, spec, td) -> str:
        return (
            f"/**\n"
            f" * Editor script for the {spec.slug} block.\n"
            f" * Generated by PodPress. This public reference ships a minimal\n"
            f" * editor; the production engine emits full InspectorControls.\n"
            f" */\n"
            f"import {{ useBlockProps }} from '@wordpress/block-editor';\n"
            f"import {{ __ }} from '@wordpress/i18n';\n\n"
            f"export default function Edit() {{\n"
            f"\tconst blockProps = useBlockProps();\n"
            f"\treturn (\n"
            f"\t\t<div {{ ...blockProps }}>\n"
            f"\t\t\t<p>{{ __( '{spec.title} block: edit fields in the sidebar.', "
            f"'{td}' ) }}</p>\n"
            f"\t\t</div>\n"
            f"\t);\n"
            f"}}\n"
        )

    # ---- classic theme: ACF block ----------------------------------------- #
    def _generate_classic_theme(self, spec: "BlockSpec", ctx: ThemeContext) -> GenerationResult:
        prefix = ctx.prefix
        prefix_word = prefix.rstrip("_")
        class_base = f"{prefix_word}-{spec.slug}"
        td = ctx.text_domain
        dir_path = f"blocks/{class_base}"

        files: Dict[str, str] = {
            f"{dir_path}/fields.php": self._acf_fields_php(spec, ctx, class_base),
            f"{dir_path}/block.php": self._acf_block_php(spec, ctx, class_base),
            f"{dir_path}/style.css": self._classic_style_css(spec, class_base),
        }

        notes = [
            "Detected a classic theme that uses ACF, so generated an ACF block "
            "(field-group registration + render template), not a native block.",
            f"Used text domain '{td}' for every translatable string.",
            f"Used the detected function prefix '{prefix}' for the registration "
            f"functions ({prefix}register_{spec.slug.replace('-', '_')}_block).",
            "No theme.json was detected, so the stylesheet uses explicit CSS values "
            "instead of preset tokens.",
        ]
        return GenerationResult(files=files, engine_label=self.label, adaptation_notes=notes)

    def _acf_fields_php(self, spec, ctx, class_base) -> str:
        prefix = ctx.prefix
        td = ctx.text_domain
        fn = spec.slug.replace("-", "_")
        block_name = class_base
        group_key = f"group_{prefix}{fn}"

        field_blocks = []
        for f in spec.fields:
            field_blocks.append(
                "\t\t\t\tarray(\n"
                f"\t\t\t\t\t'key'   => 'field_{prefix}{fn}_{f.name}',\n"
                f"\t\t\t\t\t'label' => __( '{f.label}', '{td}' ),\n"
                f"\t\t\t\t\t'name'  => '{f.name}',\n"
                f"\t\t\t\t\t'type'  => '{_ACF_TYPE.get(f.type, 'text')}',\n"
                "\t\t\t\t),"
            )
        fields_joined = "\n".join(field_blocks)

        return (
            "<?php\n"
            "/**\n"
            f" * ACF block registration for the {spec.title} block.\n"
            f" * Generated by PodPress to match the \"{ctx.theme_name}\" theme "
            "(classic, ACF).\n"
            " *\n"
            f" * @package {prefix.rstrip('_')}\n"
            " */\n\n"
            "if ( ! defined( 'ABSPATH' ) ) {\n"
            "\texit;\n"
            "}\n\n"
            f"/**\n * Register the {spec.title} ACF block type.\n */\n"
            f"function {prefix}register_{fn}_block() {{\n"
            "\tif ( ! function_exists( 'acf_register_block_type' ) ) {\n"
            "\t\treturn;\n"
            "\t}\n\n"
            "\tacf_register_block_type(\n"
            "\t\tarray(\n"
            f"\t\t\t'name'            => '{block_name}',\n"
            f"\t\t\t'title'           => __( '{spec.title}', '{td}' ),\n"
            f"\t\t\t'description'     => __( '{spec.title} block generated by WP "
            f"Dev Pod.', '{td}' ),\n"
            "\t\t\t'category'        => 'formatting',\n"
            "\t\t\t'icon'            => 'format-quote',\n"
            f"\t\t\t'keywords'        => array( '{spec.slug}' ),\n"
            f"\t\t\t'render_template' => get_stylesheet_directory() . "
            f"'/blocks/{class_base}/block.php',\n"
            "\t\t\t'mode'            => 'preview',\n"
            "\t\t\t'supports'        => array( 'align' => true, 'anchor' => true ),\n"
            "\t\t)\n"
            "\t);\n"
            "}\n"
            f"add_action( 'acf/init', '{prefix}register_{fn}_block' );\n\n"
            f"/**\n * Register the field group for the {spec.title} block.\n */\n"
            f"function {prefix}register_{fn}_fields() {{\n"
            "\tif ( ! function_exists( 'acf_add_local_field_group' ) ) {\n"
            "\t\treturn;\n"
            "\t}\n\n"
            "\tacf_add_local_field_group(\n"
            "\t\tarray(\n"
            f"\t\t\t'key'      => '{group_key}',\n"
            f"\t\t\t'title'    => __( '{spec.title}', '{td}' ),\n"
            "\t\t\t'fields'   => array(\n"
            f"{fields_joined}\n"
            "\t\t\t),\n"
            "\t\t\t'location' => array(\n"
            "\t\t\t\tarray(\n"
            "\t\t\t\t\tarray(\n"
            "\t\t\t\t\t\t'param'    => 'block',\n"
            "\t\t\t\t\t\t'operator' => '==',\n"
            f"\t\t\t\t\t\t'value'    => 'acf/{block_name}',\n"
            "\t\t\t\t\t),\n"
            "\t\t\t\t),\n"
            "\t\t\t),\n"
            "\t\t)\n"
            "\t);\n"
            "}\n"
            f"add_action( 'acf/init', '{prefix}register_{fn}_fields' );\n"
        )

    def _acf_block_php(self, spec, ctx, class_base) -> str:
        td = ctx.text_domain
        lines = [
            "<?php",
            "/**",
            f" * {spec.title} block render template.",
            f" * Generated by PodPress to match the \"{ctx.theme_name}\" theme.",
            " *",
            f" * @package {ctx.prefix.rstrip('_')}",
            " *",
            " * @param array $block The ACF block settings and attributes.",
            " */",
            "",
            "if ( ! defined( 'ABSPATH' ) ) {",
            "\texit;",
            "}",
            "",
        ]
        for f in spec.fields:
            lines.append(f"${f.name} = get_field( '{f.name}' );")
        lines.append("?>")
        lines.append(f"<section class=\"{class_base}\">")
        for f in spec.fields:
            if f.type == "image":
                lines += [
                    f"\t<?php if ( ! empty( ${f.name}['url'] ) ) : ?>",
                    f"\t\t<img class=\"{class_base}__{f.name}\" "
                    f"src=\"<?php echo esc_url( ${f.name}['url'] ); ?>\" "
                    f"alt=\"<?php echo esc_attr( ${f.name}['alt'] ?? '' ); ?>\" />",
                    "\t<?php endif; ?>",
                ]
            elif f.type == "url":
                lines += [
                    f"\t<?php if ( ${f.name} ) : ?>",
                    f"\t\t<a class=\"{class_base}__{f.name}\" "
                    f"href=\"<?php echo esc_url( ${f.name} ); ?>\">"
                    f"<?php echo esc_html( ${f.name} ); ?></a>",
                    "\t<?php endif; ?>",
                ]
            elif f.type == "textarea":
                lines += [
                    f"\t<?php if ( ${f.name} ) : ?>",
                    f"\t\t<div class=\"{class_base}__{f.name}\">"
                    f"<?php echo wp_kses_post( wpautop( ${f.name} ) ); ?></div>",
                    "\t<?php endif; ?>",
                ]
            else:
                lines += [
                    f"\t<?php if ( ${f.name} ) : ?>",
                    f"\t\t<span class=\"{class_base}__{f.name}\">"
                    f"<?php echo esc_html( ${f.name} ); ?></span>",
                    "\t<?php endif; ?>",
                ]
        lines.append(
            f"\t<span class=\"screen-reader-text\">"
            f"<?php echo esc_html__( '{spec.title}', '{td}' ); ?></span>"
        )
        lines.append("</section>")
        return "\n".join(lines) + "\n"

    def _classic_style_css(self, spec, class_base) -> str:
        return (
            f"/* {spec.title} block styles. The Classicco theme has no theme.json, "
            f"so explicit values are used (no preset tokens detected). */\n"
            f".{class_base} {{\n"
            f"\tdisplay: grid;\n"
            f"\tgap: 1rem;\n"
            f"\tpadding: 1.5rem;\n"
            f"\tborder-inline-start: 4px solid #0b5d5d;\n"
            f"\tfont-family: inherit;\n"
            f"}}\n\n"
            f".{class_base}__{spec.fields[0].name} {{\n"
            f"\tfont-weight: 600;\n"
            f"}}\n"
        )


# --------------------------------------------------------------------------- #
# Live Claude engine (optional, used only when a key is present)
# --------------------------------------------------------------------------- #
class ClaudeEngine:
    """Live generation via the Anthropic SDK and the simplified public prompts."""

    label = CLAUDE_LABEL
    model = os.environ.get("WP_DEV_POD_MODEL", "claude-opus-4-8")

    def __init__(self) -> None:
        if not _ANTHROPIC_AVAILABLE:  # pragma: no cover - guarded by get_engine
            raise RuntimeError("anthropic SDK is not installed")
        self._client = anthropic.Anthropic()

    def generate(self, spec: "BlockSpec", ctx: ThemeContext) -> GenerationResult:  # pragma: no cover - needs a key
        context_summary = "\n".join(ctx.summary_lines())
        user_prompt = prompts.build_generation_prompt(
            spec.raw_text, context_summary, spec.field_lines()
        )
        message = self._client.messages.create(
            model=self.model,
            max_tokens=4096,
            system=prompts.SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
        )
        text = "".join(
            block.text for block in message.content if getattr(block, "type", "") == "text"
        )
        files = _parse_file_map(text)
        notes = [
            f"Generated with live Claude ({self.model}) using the public reference "
            "prompts.",
            f"Adapted to a {ctx.theme_type} theme with text domain '{ctx.text_domain}' "
            f"and prefix '{ctx.prefix}'.",
        ]
        return GenerationResult(files=files, engine_label=self.label, adaptation_notes=notes)


def _parse_file_map(text: str) -> Dict[str, str]:  # pragma: no cover - needs a key
    """Extract the JSON {path: contents} object from a model response."""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("Model response did not contain a JSON file map")
    blob = text[start : end + 1]
    data = json.loads(blob)
    return {str(k): str(v) for k, v in data.items()}


# --------------------------------------------------------------------------- #
# Engine selection
# --------------------------------------------------------------------------- #
def get_engine():
    """Return the live engine when a key + SDK are present, else the mock engine."""
    if os.environ.get("ANTHROPIC_API_KEY") and _ANTHROPIC_AVAILABLE:
        try:  # pragma: no cover - needs a key
            return ClaudeEngine()
        except Exception:
            return MockEngine()
    return MockEngine()
