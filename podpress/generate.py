"""Stage 3: Reason / Generate.

Parse the plain-English spec into a structured BlockSpec, then ask the engine
(mock or live Claude) to produce block artifacts matched to the ThemeContext.

The spec parser is deliberately simple and transparent: it extracts a block
title and a field list from phrasing like
    "a testimonials block with name, role, quote and avatar".
The field-type inference (text / textarea / image / url) is a small heuristic so
the mock engine can emit realistic, theme-matched code with no model call.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List

from podpress.detect import ThemeContext
from podpress.llm import GenerationResult, get_engine


@dataclass
class BlockField:
    name: str          # machine name, e.g. "avatar"
    label: str         # human label, e.g. "Avatar"
    type: str          # one of: text, textarea, image, url


@dataclass
class BlockSpec:
    raw_text: str
    title: str                       # e.g. "Testimonials"
    slug: str                        # e.g. "testimonials"
    fields: List[BlockField] = field(default_factory=list)

    def field_lines(self) -> str:
        return "\n".join(f"- {f.name} ({f.type}): {f.label}" for f in self.fields)


# --------------------------------------------------------------------------- #
# Spec parsing
# --------------------------------------------------------------------------- #

_IMAGE_WORDS = {"avatar", "image", "photo", "picture", "logo", "icon", "thumbnail"}
_LONG_TEXT_WORDS = {"quote", "bio", "description", "content", "body", "review",
                    "message", "text", "summary", "excerpt"}
_URL_WORDS = {"link", "url", "website", "href"}


def _slugify(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return value or "block"


def _infer_field_type(name: str) -> str:
    """Infer a field type from the field's name.

    Matches on individual words, so multi-word names such as "profile photo",
    "company website" or "short bio" are classified as image / url / textarea
    rather than silently falling back to a plain text field. The most specific
    signal wins: image, then url, then long text, else a short text field.
    """
    lower = name.lower()
    # Fast path: the whole name is itself a keyword (preserves prior behaviour).
    if lower in _IMAGE_WORDS:
        return "image"
    if lower in _URL_WORDS:
        return "url"
    if lower in _LONG_TEXT_WORDS:
        return "textarea"
    # General case: match any word inside a multi-word name, most specific first.
    words = set(re.findall(r"[a-z0-9]+", lower))
    if words & _IMAGE_WORDS:
        return "image"
    if words & _URL_WORDS:
        return "url"
    if words & _LONG_TEXT_WORDS:
        return "textarea"
    return "text"


def _split_fields(fragment: str) -> List[str]:
    # Normalise "a, b and c" / "a, b, and c" into a clean list.
    fragment = fragment.replace(" and ", ", ")
    parts = [p.strip(" .") for p in fragment.split(",")]
    return [p for p in parts if p]


def parse_spec(spec_text: str) -> BlockSpec:
    """Turn a plain-English spec string into a structured BlockSpec."""
    text = spec_text.strip()

    # Title: the noun phrase before "block". Fall back to the first few words.
    title_match = re.search(r"(?:a|an|the)?\s*([\w\- ]+?)\s+block\b", text, re.IGNORECASE)
    if title_match:
        raw_title = title_match.group(1).strip()
    else:
        raw_title = re.split(r"\bwith\b", text, 1)[0].strip() or "custom"
    # Keep it to a short, clean title.
    raw_title = re.sub(r"^(a|an|the)\s+", "", raw_title, flags=re.IGNORECASE).strip()
    title = raw_title.title() if raw_title else "Custom"
    slug = _slugify(raw_title)

    # Fields: everything after "with".
    fields: List[BlockField] = []
    with_match = re.search(r"\bwith\b(.*)$", text, re.IGNORECASE | re.DOTALL)
    if with_match:
        for raw in _split_fields(with_match.group(1)):
            fname = _slugify(raw).replace("-", "_")
            label = raw.strip().title()
            fields.append(BlockField(name=fname, label=label, type=_infer_field_type(raw)))

    # Degrade gracefully: a spec with no "with ..." still gets one content field.
    if not fields:
        fields.append(BlockField(name="content", label="Content", type="textarea"))

    return BlockSpec(raw_text=text, title=title, slug=slug, fields=fields)


# --------------------------------------------------------------------------- #
# Generation orchestration
# --------------------------------------------------------------------------- #

def generate(spec_text: str, ctx: ThemeContext, engine=None) -> GenerationResult:
    """Parse the spec and run the engine to produce proposed files.

    `engine` lets tests inject a specific engine; by default `get_engine()` picks
    the live Claude engine when ANTHROPIC_API_KEY is set, otherwise the
    deterministic mock engine.
    """
    spec = parse_spec(spec_text)
    if engine is None:
        engine = get_engine()
    return engine.generate(spec, ctx)
