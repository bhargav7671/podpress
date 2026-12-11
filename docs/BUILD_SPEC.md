# PodPress - v1 Build Spec (blueprint)

The implementation blueprint for v1. Positioning and market context: see `PodPress_360_Brief.md`. No em dashes anywhere in code comments, docs, or output.

## Goal of v1
A runnable, polished, honest reference implementation of the PodPress: it reads an existing WordPress theme, infers its conventions, generates a custom Gutenberg/ACF block to a plain-English spec that MATCHES that theme, self-verifies the output, shows a human-readable diff plus explanation for approval, writes the files on approval, and logs an audit entry. It must run end to end on two bundled sample themes, with NO API key required (mock mode), and use live Claude when `ANTHROPIC_API_KEY` is set.

## Tech
- Python 3.10+ only. Standard library first; `anthropic` SDK optional (guard the import so mock mode runs without it installed). Keep dependencies minimal (`anthropic`, `rich` optional for pretty diff; if `rich` is not present, fall back to plain text). Everything must run with `python3 -m podpress ...` from the repo root.

## File tree to create
```
wp-dev-pod/
  README.md                 # see README section below
  docs/
    ARCHITECTURE.md          # mermaid diagram + the 6-stage loop explained (outcome level)
    PodPress_360_Brief.md  # already exists, do not overwrite
    BUILD_SPEC.md            # this file, do not overwrite
  LICENSE                    # MIT, DM WebSoft
  requirements.txt           # anthropic (optional), rich (optional)
  .gitignore                 # venv, __pycache__, .env, *.log, audit logs
  .env.example               # ANTHROPIC_API_KEY=
  pod/
    __init__.py
    __main__.py              # enables `python -m podpress`
    cli.py                   # arg parsing + orchestration
    framework.py             # Pod base class: the 6-stage pipeline
    detect.py                # context detection
    generate.py              # generation step (calls llm, builds artifacts)
    verify.py                # self-verify (standards + security + perf rubric)
    approve.py               # diff rendering + human approval gate
    audit.py                 # append-only audit log (JSONL)
    llm.py                   # Anthropic wrapper + deterministic mock
    engine/
      __init__.py
      prompts.py             # PUBLIC simplified prompts; header note: production prompt-IP is proprietary
  examples/
    themes/
      block-theme-sample/    # minimal FSE block theme: style.css, theme.json (with color/spacing/font tokens), functions.php, templates/index.html
      classic-acf-sample/    # classic theme: style.css, functions.php (ACF-style registration + prefix convention), inc/
    specs/
      testimonials-block.md  # example spec: "a testimonials block with name, role, quote, avatar"
      pricing-table-block.md
  demos/
    run_demo.sh              # runs the pod on both sample themes with the example specs, in mock mode, --yes
    sample-output/           # committed example of generated block + diff + audit, so the repo shows results without running
  tests/
    test_detect.py           # asserts detection picks up tokens/conventions from both sample themes
    test_generate_mock.py     # asserts mock generation returns valid-looking block files
    test_verify.py            # asserts verify catches an unescaped output / missing text-domain
```

## The 6-stage pipeline (framework.py)
A `Pod` runs stages in order, each returning a context object passed to the next:
1. **Trigger** - the input: a spec string (or spec file) + a target theme path.
2. **Detect** (`detect.py`) - parse the theme: is it block (has theme.json) or classic; read theme.json tokens (colors, spacing, typography, settings); text domain (from style.css header / functions.php); PHP namespace/prefix convention (scan function name prefixes); whether ACF is used (search for `acf_add_local_field_group` / `register_field_group` / `get_field`); build tooling (package.json with @wordpress/scripts, or none); detected coding standard hints (phpcs.xml present). Return a `ThemeContext` dataclass. This must degrade gracefully on a sparse theme.
3. **Reason/Generate** (`generate.py` + `llm.py`) - given the spec + ThemeContext, produce block artifacts: for a block theme, a native Gutenberg block (`block.json`, `render.php` or `index.js`/`edit.js`/`save.js` as appropriate, `style.css`) using the theme's tokens and text domain; for a classic/ACF theme, an ACF block (field group registration + `block.php` template) using the detected prefix and text domain. Every file must reflect the detected conventions (prefix, text domain, token references). Real mode: call Claude with the prompts in `engine/prompts.py`. Mock mode: a deterministic template generator that still consumes ThemeContext (so the demo visibly adapts: different prefix/text-domain/tokens per theme). Return a set of proposed files (path -> content).
4. **Verify** (`verify.py`) - run a rubric over the proposed files: output escaping present (esc_html/esc_attr/wp_kses) where echoing variables; text domain matches the theme; i18n functions used for user-facing strings; nonces where a form/action exists; no obvious SQL string interpolation; block.json has name/title/category; enqueue correctness. Produce a list of pass/fail checks. On fail, attempt one auto-fix pass (in real mode, re-prompt with the failed checks; in mock mode, apply simple deterministic fixes). Return the verified files + a checks report.
5. **Approve** (`approve.py`) - render a clean, human-readable summary: what will be created (file list), a plain-English explanation of what the block does and HOW it was adapted to this theme (name the prefix, text domain, tokens used), the checks report, and a unified diff per new file. Prompt the user to approve (y/N). `--yes` auto-approves (for demos/CI). On reject, write nothing.
6. **Apply + Audit** (`audit.py`) - on approval, write files into the theme (into a `blocks/<slug>/` dir, never overwriting without noting it), and append an audit entry (timestamp, theme, spec, files written, checks, approver = "cli") to `audit/podpress-audit.jsonl`.

## CLI (cli.py)
```
python -m podpress generate "<spec text>" --theme <path> [--spec-file <path>] [--yes] [--dry-run] [--out <dir>]
python -m podpress detect --theme <path>        # just prints the detected ThemeContext (great demo)
```
- `--dry-run` runs detect+generate+verify+diff but never writes (shows everything).
- Pretty output with `rich` if available, else plain. Clear stage headers.

## engine/prompts.py (IP-safety)
Top-of-file comment, verbatim intent: "This file contains SIMPLIFIED, reference prompts for demonstration. DM WebSoft's production PodPress uses a proprietary prompt and evaluation layer (convention-inference, reliability tuning, and an internal eval harness) that is not included in this public reference implementation." Keep the public prompts good enough to work, but do not expose a sophisticated multi-step chain. This is the deliberate moat boundary.

## Sample themes (must be realistic but minimal)
- `block-theme-sample`: a valid FSE theme. `style.css` header with `Text Domain: blocksample`. `theme.json` v2 with a small palette (e.g. `primary`, `base`, `contrast`), spacing scale, and one custom font family. `functions.php` enqueues style and uses prefix `blocksample_`. A `templates/index.html`.
- `classic-acf-sample`: `style.css` header with `Text Domain: classicco`. `functions.php` with prefix `classicco_`, an ACF-style `acf_add_local_field_group` example, and `get_field` usage in a template. This theme has NO theme.json (classic), so detection must branch.

The two themes must differ in prefix, text domain, and block-vs-classic, so the SAME spec produces visibly different, theme-matched output. That difference is the flagship proof of adaptivity.

## README (make it genuinely impressive, it is the proof)
Sections: a crisp one-liner ("The WordPress dev agent that learns your codebase"); the problem (CodeWP is gone, generic agents are not WP-aware, from-scratch tools do not fit your theme); what it does (the 6-stage loop, with the mermaid from ARCHITECTURE.md or a copy); a **quickstart** that works with zero API key (`python -m podpress detect --theme examples/themes/block-theme-sample`, then `generate ... --dry-run`); a **"Watch it adapt"** section showing the same spec on both themes producing different prefixes/text-domains/tokens (paste real sample output); feature table (Adapt / Generate / Verify / Approve / Audit, with "roadmap" column for white-label, safe-deploy, in-admin agent); an honest "What this reference does and does NOT do" box (does: adapt + generate + verify + approve + audit on blocks; does not: auto-deploy, replace senior architecture, and the production engine/prompt-IP is proprietary); a short "How we make this reliable" note (human-approval gate, self-verify). Badge line: Built by DM WebSoft. Keep tone enterprise/product, no hype, no fake stars/metrics.

## ARCHITECTURE.md
A mermaid flowchart of the 6-stage loop (Trigger -> Detect -> Generate -> Verify -> Approve -> Apply/Audit) plus a short paragraph per stage at the OUTCOME level (do not reveal proprietary prompt internals). Include a second small mermaid showing where the proprietary engine sits (a dashed "Proprietary engine" box feeding the Generate/Verify stages) to visually communicate the moat boundary.

## Quality bar
- `python -m podpress detect --theme examples/themes/block-theme-sample` and the classic one both print sensible, DIFFERENT contexts.
- `python -m podpress generate "<spec>" --theme <either> --yes --dry-run` runs clean in mock mode (no key, no network) and shows adapted output + passing checks.
- The three tests pass with `python -m pytest` (or plain asserts runnable via `python tests/...`).
- Commit `demos/sample-output/` so the repo shows results at a glance.
- `git init`, a clean first commit. Do NOT push anywhere.

## Honesty / safety rules
- Never claim fake metrics, stars, or clients in README or code.
- Mock mode must be clearly labeled as mock in its output ("[mock engine]").
- Do not put any API key in files; `.env.example` only.
- Keep the proprietary-engine note truthful: the public prompts really are simplified.
