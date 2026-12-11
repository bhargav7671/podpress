#!/usr/bin/env bash
#
# PodPress end-to-end demo.
#
# Runs the pod on BOTH sample themes with the same spec, in mock mode (no API
# key, no network), auto-approving with --yes. It writes the generated block
# into each theme, records an audit log, and captures all of it under
# demos/sample-output/ so the repo shows real results at a glance.
#
# Usage:  bash demos/run_demo.sh
#
set -euo pipefail

# Resolve the repo root regardless of where the script is invoked from.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT}"

PY="${PYTHON:-python3}"
SPEC="a testimonials block with name, role, quote and avatar"
OUT="demos/sample-output"

# Prefer running without any key so the demo is deterministic, and force plain
# text output so the captured logs are clean and reproducible.
unset ANTHROPIC_API_KEY || true
export WP_DEV_POD_PLAIN=1

echo "PodPress demo - mock engine, no API key required"
echo "Spec: ${SPEC}"
echo

# Start from a clean sample-output directory so the capture is reproducible.
rm -rf "${OUT}"
mkdir -p "${OUT}/block-theme/generated" "${OUT}/classic-theme/generated"

run_theme () {
	local theme_path="$1"       # source theme to read (read-only)
	local label="$2"            # block-theme | classic-theme
	local work="${OUT}/${label}"

	# Detect reads the pristine examples/ theme; the generated block is written
	# under --out so the sample-output capture stays focused on real artifacts
	# (no copy of the whole theme).
	echo "=== ${label}: ${theme_path} ==="
	"${PY}" -m podpress generate "${SPEC}" \
		--theme "${theme_path}" \
		--out "${work}/generated" \
		--yes \
		--audit "${work}/podpress-audit.jsonl" \
		| tee "${work}/run.txt"
	echo
}

run_theme "examples/themes/block-theme-sample" "block-theme"
run_theme "examples/themes/classic-acf-sample" "classic-theme"

echo "Demo complete. Captured output under ${OUT}/"
echo "  - ${OUT}/block-theme/run.txt              (full 6-stage run log)"
echo "  - ${OUT}/block-theme/generated/blocks     (generated Gutenberg block)"
echo "  - ${OUT}/classic-theme/run.txt            (full 6-stage run log)"
echo "  - ${OUT}/classic-theme/generated/blocks   (generated ACF block)"
echo "  - podpress-audit.jsonl in each                 (audit log)"
