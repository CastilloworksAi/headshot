#!/usr/bin/env bash
# setup.sh — put `headshot` on your PATH and check ComfyUI + the ReActor node.
#
# headshot needs a running ComfyUI with the ReActor face-swap node and the
# inswapper_128.onnx model. Don't have ComfyUI yet?
#   https://github.com/CastilloworksAi/ai-workstation
# ReActor node: https://github.com/Gourieff/ComfyUI-ReActor
#
#   ./setup.sh            link `headshot` + check ComfyUI/ReActor
#   ./setup.sh --check    show what would happen, change nothing
#
# https://github.com/CastilloworksAi/headshot   (MIT)
set -euo pipefail

DRYRUN=0
[[ "${1:-}" == "--check" || "${1:-}" == "--dry-run" ]] && DRYRUN=1

c_reset=$'\033[0m'; c_grn=$'\033[32m'; c_dim=$'\033[2m'
ok()  { printf '%s✓%s %s\n' "$c_grn" "$c_reset" "$*"; }
run() { if [[ $DRYRUN -eq 1 ]]; then printf '%swould run:%s %s\n' "$c_dim" "$c_reset" "$*"; else eval "$*"; fi; }
have(){ command -v "$1" >/dev/null 2>&1; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BINDIR="${HOME}/.local/bin"

have python3 || { echo "python3 is required." >&2; exit 1; }
ok "python3 present"

run "mkdir -p '$BINDIR'"
run "ln -sf '$SCRIPT_DIR/headshot' '$BINDIR/headshot'"
run "chmod +x '$SCRIPT_DIR/headshot' '$SCRIPT_DIR/headshot.py'"
ok "linked headshot -> $BINDIR/headshot"

case ":$PATH:" in
  *":$BINDIR:"*) ok "$BINDIR is on your PATH" ;;
  *)
    # shellcheck disable=SC2016  # the literal $PATH is intentional in this hint
    printf '\nAdd to your shell rc:\n  export PATH="%s:$PATH"\n' "$BINDIR" ;;
esac

if [[ $DRYRUN -eq 0 ]]; then
  echo; python3 "$SCRIPT_DIR/headshot.py" --check || true
  printf '\nThen:  %sheadshot me.jpg --style linkedin%s\n' "$c_dim" "$c_reset"
fi
