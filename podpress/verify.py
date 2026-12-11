"""Stage 4: Verify.

Run a WordPress-standards rubric over the proposed files and, on failure, attempt
ONE deterministic auto-fix pass (in live mode the engine would be re-prompted with
the failed checks; in mock mode we apply simple text fixes). The checks here are
real: they genuinely catch unescaped output, a wrong or missing text domain, and
missing i18n, which is what the tests exercise.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Dict, List

from podpress.detect import ThemeContext

# Functions whose return value is safe to echo directly.
_SAFE_ECHO_PREFIXES = (
    "esc_html", "esc_attr", "esc_url", "esc_textarea", "esc_js",
    "wp_kses", "wp_kses_post", "wp_kses_data",
    "esc_html__", "esc_attr__", "esc_html_e", "esc_attr_e", "esc_html_x",
    "absint", "intval", "number_format", "get_block_wrapper_attributes",
    "wp_nonce_field",
)

# i18n functions we recognise, with the 1-based index of the text-domain argument
# counting only quoted string arguments inside the call.
_I18N_FUNCS = {
    "__": 2, "_e": 2, "esc_html__": 2, "esc_attr__": 2,
    "esc_html_e": 2, "esc_attr_e": 2, "_x": 3, "esc_html_x": 3,
    "_ex": 3, "_n": 4, "_nx": 5,
}

_STATUS_ICON = {"pass": "PASS", "fail": "FAIL", "na": "n/a "}


@dataclass
class Check:
    check_id: str
    label: str
    status: str            # "pass" | "fail" | "na"
    detail: str = ""

    def line(self) -> str:
        return f"[{_STATUS_ICON[self.status]}] {self.label}" + (
            f" - {self.detail}" if self.detail else ""
        )


@dataclass
class VerifyResult:
    files: Dict[str, str]
    checks: List[Check] = field(default_factory=list)
    autofixed: bool = False

    @property
    def passed(self) -> bool:
        return all(c.status != "fail" for c in self.checks)

    @property
    def failed_checks(self) -> List[Check]:
        return [c for c in self.checks if c.status == "fail"]


# --------------------------------------------------------------------------- #
# Individual checks
# --------------------------------------------------------------------------- #

def _php_items(files: Dict[str, str]):
    for path, content in files.items():
        if path.endswith(".php"):
            yield path, content


_ECHO_RE = re.compile(r"(?:\becho\b|<\?=)\s*(.+?);?\s*\?>", re.DOTALL)
_ECHO_STMT_RE = re.compile(r"\becho\s+(.+?);")


def _echoed_expressions(content: str) -> List[str]:
    """Collect echoed expressions from both `<?php echo X; ?>` and `echo X;`."""
    exprs: List[str] = []
    for m in _ECHO_RE.finditer(content):
        exprs.append(m.group(1).strip())
    for m in _ECHO_STMT_RE.finditer(content):
        exprs.append(m.group(1).strip())
    return exprs


def _is_safe_echo(expr: str) -> bool:
    expr = expr.strip()
    # Pure literal (no variable) is safe.
    if "$" not in expr:
        return True
    # Wrapped in an allowed escaping/i18n/cast helper.
    for name in _SAFE_ECHO_PREFIXES:
        if re.match(rf"^{re.escape(name)}\s*\(", expr):
            return True
    if expr.startswith("(int)") or expr.startswith("(float)"):
        return True
    return False


def _check_escaping(files: Dict[str, str]) -> Check:
    offenders: List[str] = []
    for path, content in _php_items(files):
        for expr in _echoed_expressions(content):
            if not _is_safe_echo(expr):
                snippet = expr if len(expr) < 40 else expr[:37] + "..."
                offenders.append(f"{path}: echo {snippet}")
    if offenders:
        return Check("escaping", "Output escaping on echoed values", "fail",
                     "; ".join(offenders[:3]))
    return Check("escaping", "Output escaping on echoed values", "pass")


def _i18n_calls(content: str):
    """Yield (func_name, [quoted strings]) for each i18n call found."""
    names = "|".join(re.escape(n) for n in sorted(_I18N_FUNCS, key=len, reverse=True))
    pattern = re.compile(rf"\b({names})\s*\(([^()]*)\)")
    for m in pattern.finditer(content):
        func = m.group(1)
        args = m.group(2)
        quoted = re.findall(r"'([^']*)'|\"([^\"]*)\"", args)
        strings = [a or b for a, b in quoted]
        yield func, strings


def _check_text_domain(files: Dict[str, str], ctx: ThemeContext) -> Check:
    wrong: List[str] = []
    for path, content in _php_items(files):
        for func, strings in _i18n_calls(content):
            idx = _I18N_FUNCS[func]
            if len(strings) >= idx:
                domain = strings[idx - 1]
                if domain != ctx.text_domain:
                    wrong.append(f"{path}: {func}(...'{domain}') != '{ctx.text_domain}'")
    if wrong:
        return Check("text_domain", "Text domain matches the theme", "fail",
                     "; ".join(wrong[:3]))
    return Check("text_domain", f"Text domain matches the theme ('{ctx.text_domain}')",
                 "pass")


def _check_i18n(files: Dict[str, str]) -> Check:
    for _, content in _php_items(files):
        for _func, _strings in _i18n_calls(content):
            return Check("i18n", "i18n functions used for user-facing strings", "pass")
    # Only required if there are PHP files at all.
    if any(True for _ in _php_items(files)):
        return Check("i18n", "i18n functions used for user-facing strings", "fail",
                     "no translation functions found")
    return Check("i18n", "i18n functions used for user-facing strings", "na")


def _check_nonce(files: Dict[str, str]) -> Check:
    for path, content in _php_items(files):
        has_form = "<form" in content.lower()
        handles_input = bool(re.search(r"\$_(POST|GET|REQUEST)\b", content))
        if has_form or handles_input:
            if any(tok in content for tok in
                   ("wp_verify_nonce", "check_admin_referer", "wp_nonce_field",
                    "check_ajax_referer")):
                return Check("nonce", "Nonce present for form/action handling", "pass")
            return Check("nonce", "Nonce present for form/action handling", "fail",
                         f"{path} handles input without a nonce")
    return Check("nonce", "Nonce (no form/action to protect)", "na")


def _check_sql(files: Dict[str, str]) -> Check:
    for path, content in _php_items(files):
        for m in re.finditer(r"\$wpdb->(?:query|get_results|get_var|get_row)\s*\((.+?)\)",
                             content, re.DOTALL):
            arg = m.group(1)
            if "$" in arg and "prepare" not in arg:
                return Check("sql", "No raw SQL string interpolation", "fail",
                             f"{path} interpolates a variable without $wpdb->prepare")
    return Check("sql", "No raw SQL string interpolation", "pass")


def _check_block_json(files: Dict[str, str]) -> Check:
    for path, content in files.items():
        if path.endswith("block.json"):
            try:
                data = json.loads(content)
            except ValueError:
                return Check("block_json", "block.json is valid and complete", "fail",
                             f"{path} is not valid JSON")
            missing = [k for k in ("name", "title", "category") if not data.get(k)]
            if missing:
                return Check("block_json", "block.json is valid and complete", "fail",
                             f"{path} missing: {', '.join(missing)}")
            return Check("block_json", "block.json has name/title/category", "pass")
    return Check("block_json", "block.json (classic/ACF block, not applicable)", "na")


def _check_enqueue(files: Dict[str, str]) -> Check:
    # Block theme: block.json should point render/style at files that exist.
    for path, content in files.items():
        if path.endswith("block.json"):
            try:
                data = json.loads(content)
            except ValueError:
                return Check("enqueue", "Asset references resolve", "na")
            base = path.rsplit("/", 1)[0]
            for key in ("render", "style", "editorScript"):
                ref = data.get(key, "")
                if ref.startswith("file:./"):
                    target = f"{base}/{ref[len('file:./'):]}"
                    if target not in files:
                        return Check("enqueue", "Asset references resolve", "fail",
                                     f"{ref} -> {target} missing")
            return Check("enqueue", "block.json asset references resolve", "pass")
    # Classic/ACF: render_template should be declared.
    for _, content in _php_items(files):
        if "acf_register_block_type" in content and "render_template" in content:
            return Check("enqueue", "ACF render_template declared", "pass")
    return Check("enqueue", "Asset references resolve", "na")


def run_checks(files: Dict[str, str], ctx: ThemeContext) -> List[Check]:
    return [
        _check_escaping(files),
        _check_text_domain(files, ctx),
        _check_i18n(files),
        _check_nonce(files),
        _check_sql(files),
        _check_block_json(files),
        _check_enqueue(files),
    ]


# --------------------------------------------------------------------------- #
# Deterministic auto-fix pass (mock mode)
# --------------------------------------------------------------------------- #

def _autofix_text_domain(content: str, ctx: ThemeContext) -> str:
    """Rewrite the text-domain argument of every i18n call to the theme's domain."""
    names = "|".join(re.escape(n) for n in sorted(_I18N_FUNCS, key=len, reverse=True))
    pattern = re.compile(rf"(\b(?:{names})\s*\([^()]*?)('[^']*'|\"[^\"]*\")(\s*\))")

    def repl(m: "re.Match") -> str:
        return f"{m.group(1)}'{ctx.text_domain}'{m.group(3)}"

    return pattern.sub(repl, content)


def _autofix_escaping(content: str) -> str:
    """Wrap obviously unescaped echoed variables in esc_html()."""
    def repl(m: "re.Match") -> str:
        expr = m.group(1).strip()
        if _is_safe_echo(expr):
            return m.group(0)
        return f"echo esc_html( {expr} ); ?>"

    content = _ECHO_RE.sub(
        lambda m: m.group(0) if _is_safe_echo(m.group(1).strip())
        else f"echo esc_html( {m.group(1).strip()} ); ?>",
        content,
    )
    return content


def autofix(files: Dict[str, str], ctx: ThemeContext) -> Dict[str, str]:
    """Apply one deterministic fix pass to the PHP files."""
    fixed: Dict[str, str] = {}
    for path, content in files.items():
        if path.endswith(".php"):
            content = _autofix_text_domain(content, ctx)
            content = _autofix_escaping(content)
        fixed[path] = content
    return fixed


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #

def verify(files: Dict[str, str], ctx: ThemeContext, allow_autofix: bool = True) -> VerifyResult:
    """Run the rubric; on failure attempt one auto-fix pass and re-run."""
    checks = run_checks(files, ctx)
    result = VerifyResult(files=files, checks=checks)
    if allow_autofix and not result.passed:
        fixed_files = autofix(files, ctx)
        new_checks = run_checks(fixed_files, ctx)
        result = VerifyResult(files=fixed_files, checks=new_checks, autofixed=True)
    return result
