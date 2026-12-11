# Architecture

WP Dev Pod is a single adaptive loop built from six small stages. Each stage
hands a context object to the next. The loop is intentionally thin so new stages
(an in-admin agent, a safe-deploy step) plug in at the ends without disturbing
the middle.

## The 6-stage loop

```mermaid
flowchart LR
    A[Trigger<br/>spec + theme path] --> B[Detect<br/>infer conventions]
    B --> C[Generate<br/>build block artifacts]
    C --> D[Verify<br/>standards + security rubric]
    D -->|auto-fix once if needed| C
    D --> E[Approve<br/>diff + explanation gate]
    E -->|approved| F[Apply + Audit<br/>write files, log entry]
    E -->|rejected| G[Stop<br/>nothing written]
```

### Stage outcomes

1. **Trigger.** The input is a plain-English spec (string or `--spec-file`) plus
   a target theme path. Nothing is read from the network.
2. **Detect.** The theme is parsed into a `ThemeContext`: block (FSE) vs classic,
   `theme.json` tokens (colors, spacing, typography), text domain, function or
   namespace prefix, ACF usage, build tooling, and coding-standard hints. This
   stage degrades gracefully: a sparse theme simply yields empty or unknown
   fields rather than errors.
3. **Generate.** Given the spec and the context, the engine produces block
   artifacts matched to the theme. For a block theme it emits a native Gutenberg
   block (`block.json`, dynamic `render.php`, a block stylesheet, an editor
   script). For a classic ACF theme it emits an ACF block (field-group
   registration plus a render template) using the detected prefix. Mock mode is
   deterministic and uses no key; live mode calls Claude with the simplified
   public prompts.
4. **Verify.** A rubric runs over the proposed files: output escaping, text
   domain match, i18n usage, nonce presence where input is handled, no raw SQL
   interpolation, and a complete `block.json`. On failure the pod attempts one
   auto-fix pass and re-checks.
5. **Approve.** The pod renders what will be created, a plain-English note of how
   it adapted to this theme, the checks report, and a unified diff per file. It
   then waits for a human yes or no. `--yes` auto-approves for demos and CI. On
   reject, nothing is written.
6. **Apply + Audit.** On approval the files are written under `blocks/<slug>/`
   (overwrites are noted), and an append-only JSONL audit entry records the
   timestamp, theme, spec, files written, checks, and approver.

## Where the proprietary engine sits

The public repository ships simplified reference prompts and a deterministic mock
engine. DM WebSoft's production convention-inference and evaluation layer is not
included. It feeds the Generate and Verify stages without changing their
interfaces, which is why the public loop still runs end to end.

```mermaid
flowchart TB
    subgraph Public["Public reference (this repo)"]
        G[Generate]
        V[Verify]
    end
    subgraph Proprietary["Proprietary engine (not included)"]
        P[Convention inference,<br/>reliability tuning,<br/>internal eval harness]
    end
    P -. drives in production .-> G
    P -. drives in production .-> V

    classDef prop stroke-dasharray: 5 5;
    class Proprietary prop;
```

See `pod/engine/prompts.py` for the moat-boundary note. The public prompts are a
single, readable pass by design.
