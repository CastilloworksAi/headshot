#!/usr/bin/env bash
# Dependency-light tests for headshot. No GPU, no ComfyUI, no model:
# verifies syntax, the ReActor workflow template is valid + complete, styles
# exist, and --dry-run injects the style prompt + selfie name correctly.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
pass=0; fail=0
c_grn=$'\033[32m'; c_red=$'\033[31m'; c_reset=$'\033[0m'
ok()  { printf '%s✓%s %s\n' "$c_grn" "$c_reset" "$1"; pass=$((pass+1)); }
bad() { printf '%s✗%s %s\n' "$c_red" "$c_reset" "$1"; fail=$((fail+1)); }
contains(){ case "$3" in *"$2"*) ok "$1";; *) bad "$1 (missing '$2')";; esac; }
py(){ python3 "$ROOT/headshot.py" "$@"; }

echo "== syntax =="
for f in "$ROOT/headshot" "$ROOT/setup.sh" "$ROOT/tests/test.sh"; do
  if bash -n "$f"; then ok "bash -n $(basename "$f")"; else bad "bash -n $(basename "$f")"; fi
done
if python3 -m py_compile "$ROOT/headshot.py"; then ok "headshot.py compiles"; else bad "headshot.py compile error"; fi

echo "== workflow template (generate + face swap) =="
if jq -e . "$ROOT/workflow_api.json" >/dev/null 2>&1; then ok "workflow_api.json is valid JSON"; else bad "invalid JSON"; fi
contains "has KSampler"       "KSampler"          "$(jq -r '.[].class_type' "$ROOT/workflow_api.json")"
contains "has LoadImage"      "LoadImage"         "$(jq -r '.[].class_type' "$ROOT/workflow_api.json")"
contains "has ReActorFaceSwap" "ReActorFaceSwap"  "$(jq -r '.[].class_type' "$ROOT/workflow_api.json")"
contains "has SaveImage"      "SaveImage"         "$(jq -r '.[].class_type' "$ROOT/workflow_api.json")"
# ReActor must be wired: base image in, selfie as source
contains "reactor input=base"   '"8"'  "$(jq -c '.["11"].inputs.input_image' "$ROOT/workflow_api.json")"
contains "reactor source=selfie" '"10"' "$(jq -c '.["11"].inputs.source_image' "$ROOT/workflow_api.json")"

echo "== styles =="
out="$(py --list-styles)"
for s in corporate linkedin outdoor creative bw; do contains "style: $s" "$s" "$out"; done

echo "== --dry-run injects style + selfie (no ComfyUI) =="
out="$(py /tmp/me.jpg --style linkedin --seed 5 --model x.safetensors --dry-run)"
if printf '%s' "$out" | jq -e . >/dev/null 2>&1; then ok "dry-run emits valid JSON"; else bad "dry-run JSON invalid"; fi
contains "linkedin prompt used" "LinkedIn"      "$out"
contains "selfie name injected" "me.jpg"        "$out"
contains "model injected"       "x.safetensors" "$out"
contains "seed injected"        "\"seed\": 5"   "$out"

echo "== arg handling =="
if py --dry-run >/dev/null 2>&1; then bad "missing selfie should fail"; else ok "missing selfie exits nonzero"; fi
if py /tmp/me.jpg --style nope --dry-run >/dev/null 2>&1; then bad "bad style should fail"; else ok "bad --style exits nonzero"; fi

echo "== --check runs (validates template even with no server) =="
contains "check validates template" "valid JSON" "$(py --check 2>&1 || true)"

echo "== setup.sh dry-run =="
if "$ROOT/setup.sh" --check >/dev/null 2>&1; then ok "setup.sh --check clean"; else bad "setup.sh --check failed"; fi

echo
printf 'passed %d, failed %d\n' "$pass" "$fail"
[[ $fail -eq 0 ]]
