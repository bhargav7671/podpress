# PodPress

> An AI Pod by **DMAI** - the AI studio at DM WebSoft. Part of our AI Pods lineup.

**The WordPress dev agent that learns your codebase.**

PodPress reads an existing WordPress theme, infers its conventions, and
generates a custom Gutenberg or ACF block to a plain-English spec that matches
that theme. It self-verifies the output against WordPress standards, shows a
human-readable diff plus a plain-English explanation for approval, writes the
files only when approved, and logs an audit entry.

This repository is a working public reference implementation. It runs end to end
with no API key (a deterministic mock engine) and uses live Claude when
`ANTHROPIC_API_KEY` is set.

Built by **DMAI**, the AI studio at [DM WebSoft](https://www.dmwebsoft.com).

**Want it managed, white-labeled, or customized?**  ✉️ [bhargav@dmwebsoft.com](mailto:bhargav@dmwebsoft.com)  ·  💬 WhatsApp [+91 97128 00450](https://wa.me/919712800450)

---

## The gap this fills

The best-known "AI that writes WordPress code" tool, CodeWP, was acquired and
shelved; its successor Telex was retired, and the official path now defers to
generic agents. The result is that no dominant, actively developed,
WordPress-convention-aware AI dev tool currently owns this niche.

Generic agents are powerful but not WordPress-aware out of the box, and almost
every other tool generates from scratch or locks you into one builder. The unmet
need is adaptation to an existing codebase: generating dev-grade blocks that fit
the theme a team already maintains, with a human-approval gate. That is what this
reference is about.

## The 6-stage loop

```
Trigger  ->  Detect  ->  Generate  ->  Verify  ->  Approve  ->  Apply + Audit
```

1. **Trigger** - a spec string (or spec file) plus a target theme path.
2. **Detect** - infer the theme's conventions into a `ThemeContext`.
3. **Generate** - build block artifacts matched to those conventions.
4. **Verify** - run a standards and security rubric, auto-fix once on failure.
5. **Approve** - show a diff and explanation, wait for a human yes or no.
6. **Apply + Audit** - write files on approval, append an audit entry.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the diagram and the
stage-by-stage detail, including where the proprietary engine sits.

## Quickstart (zero API key)

Requires Python 3.10 or newer. No dependencies are needed for mock mode; `rich`
is used for prettier output if present, and `anthropic` only for live mode.

```bash
# 1. Inspect what the pod detects about a theme
python3 -m podpress detect --theme examples/themes/block-theme-sample

# 2. Generate a block to a plain-English spec, without writing anything
python3 -m podpress generate "a testimonials block with name, role, quote and avatar" \
    --theme examples/themes/block-theme-sample --dry-run

# 3. Run the full demo on both sample themes (writes into demos/sample-output/)
bash demos/run_demo.sh
```

In mock mode every run is labelled `[mock engine]` so there is never any doubt
about what produced the output.

## Watch it adapt

The same spec, run against two different themes, produces visibly different,
theme-matched output. This is the flagship proof of adaptivity. Both runs below
are real captured output from `demos/run_demo.sh` in mock mode.

**Detected contexts differ:**

| Field          | `block-theme-sample`   | `classic-acf-sample` |
|----------------|------------------------|----------------------|
| Theme type     | block                  | classic              |
| Text domain    | `blocksample`          | `classicco`          |
| Function prefix| `blocksample_`         | `classicco_`         |
| theme.json     | yes                    | no                   |
| Color tokens   | primary, base, contrast| (none)               |
| Uses ACF       | no                     | yes                  |
| Build tooling  | @wordpress/scripts     | none                 |

**Block theme (`blocksample`) gets a native Gutenberg block** with `block.json`
and design tokens:

```json
{
  "name": "blocksample/testimonials",
  "title": "Testimonials",
  "category": "widgets",
  "textdomain": "blocksample",
  "render": "file:./render.php"
}
```

```php
<section <?php echo get_block_wrapper_attributes( array( 'class' => 'blocksample-testimonials' ) ); ?>>
	<?php if ( $quote ) : ?>
		<div class="blocksample-testimonials__quote"><?php echo wp_kses_post( wpautop( $quote ) ); ?></div>
	<?php endif; ?>
```

```css
.blocksample-testimonials {
	gap: var(--wp--preset--spacing--20, 1rem);
	border-inline-start: 4px solid var(--wp--preset--color--primary, #1a5aff);
	font-family: var(--wp--preset--font-family--body, inherit);
}
```

**Classic theme (`classicco`) gets an ACF block instead** with a field group and
the detected prefix, and explicit CSS values because there is no `theme.json`:

```php
function classicco_register_testimonials_block() {
	acf_register_block_type(
		array(
			'name'            => 'classicco-testimonials',
			'title'           => __( 'Testimonials', 'classicco' ),
			'render_template' => get_stylesheet_directory() . '/blocks/classicco-testimonials/block.php',
		)
	);
}
add_action( 'acf/init', 'classicco_register_testimonials_block' );
```

```css
.classicco-testimonials {
	gap: 1rem;
	border-inline-start: 4px solid #0b5d5d; /* no preset tokens detected */
}
```

Same spec. Different block type, different prefix, different text domain,
different token usage. The full logs, generated files, and audit entries for both
runs are committed under [demos/sample-output/](demos/sample-output/).

## Features

| Capability | What the reference does today | Roadmap |
|---|---|---|
| **Adapt** | Detects block vs classic, `theme.json` tokens, text domain, prefix, ACF usage, build tooling, coding-standard hints | CPTs, taxonomies, active plugins, WooCommerce and builder context modes |
| **Generate** | Native Gutenberg block or ACF block to a plain-English spec, matched to the theme | Plugin scaffolds, REST endpoints, shortcodes, hooks and filters |
| **Verify** | Escaping, text domain, i18n, nonce, SQL, `block.json` completeness, enqueue references, with one auto-fix pass | Full PHPCS / WPCS integration, performance rubric |
| **Approve** | Unified diff plus plain-English adaptation notes and checks, human yes or no gate | Per-change approve and reject, in-admin approval UX |
| **Audit** | Append-only JSONL entry per applied run | Multi-site and multi-client audit, signed entries |
| **Apply** | Writes under `blocks/<slug>/`, notes overwrites | Safe apply to staging over WP-CLI or SSH, one-click rollback |
| **Business** | MIT reference | Agency white-label, per-seat plus usage metering |

## What this reference does and does NOT do

**It does:**

- Adapt to an existing theme's conventions (block vs classic, tokens, prefix,
  text domain, ACF).
- Generate dev-grade block code to a plain-English spec.
- Self-verify against a WordPress standards and security rubric, with one
  auto-fix pass.
- Gate every write behind a human-readable diff and an explicit approval.
- Record an append-only audit entry for every applied run.

**It does NOT:**

- Auto-deploy to a live site. It writes files locally behind an approval gate.
- Replace senior architecture or review. It is an assistant, not an autonomous
  engineer.
- Ship the production engine. The convention-inference and evaluation layer is
  proprietary and is not included here. The public prompts in
  `pod/engine/prompts.py` are deliberately a single, simplified pass.

There are no benchmarks, stars, or client claims in this repository, because none
have been independently established. Test generated code on a staging theme
before relying on it.

## How we make this reliable

Two mechanisms, both visible in the code:

- **A human-approval gate.** Nothing is written until a person sees the diff, the
  checks, and a plain-English explanation of how the block was adapted, and says
  yes. `--dry-run` shows everything and writes nothing.
- **A self-verify loop.** The verifier genuinely catches unescaped output, a
  wrong or missing text domain, and missing i18n, then attempts one auto-fix
  pass before asking for approval. See `tests/test_verify.py`.

## Commands

```
python3 -m podpress detect --theme <path>

python3 -m podpress generate "<spec text>" --theme <path> \
    [--spec-file <path>] [--yes] [--dry-run] [--out <dir>] \
    [--no-diff] [--audit <path>]
```

- `--dry-run` runs detect, generate, verify, and the diff, but writes nothing.
- `--yes` auto-approves (for demos and CI).
- `--out` writes the generated block under a directory instead of into the theme.
- Set `ANTHROPIC_API_KEY` to use live Claude; otherwise the deterministic mock
  engine runs with no network.

## Tests

```bash
# With pytest
python3 -m pytest

# Or run any test file directly, no pytest required
python3 tests/test_detect.py
python3 tests/test_generate_mock.py
python3 tests/test_verify.py
```

## Project layout

```
pod/           the pod package (CLI, the 6-stage framework, per-stage modules)
pod/engine/    public simplified prompts (moat-boundary note inside)
examples/      two sample themes (block + classic ACF) and example specs
demos/         run_demo.sh and committed sample-output from a real run
tests/         detect, mock-generate, and verify tests
docs/          this README's companions: ARCHITECTURE and the strategy brief
```

## License

MIT. See [LICENSE](LICENSE).
