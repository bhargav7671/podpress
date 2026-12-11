"""WP Dev Pod - an adaptive WordPress block-generation pod.

The pod reads an existing WordPress theme, infers its conventions, generates a
custom Gutenberg or ACF block to a plain-English spec that matches the theme,
self-verifies the output, shows a human-readable diff for approval, writes the
files on approval, and logs an audit entry.

Public reference implementation. See docs/BUILD_SPEC.md for the blueprint and
pod/engine/prompts.py for the moat-boundary note.
"""

__version__ = "1.0.0"
__all__ = ["__version__"]
