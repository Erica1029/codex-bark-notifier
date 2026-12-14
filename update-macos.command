#!/bin/zsh
set -euo pipefail
SCRIPT_DIR="${0:A:h}"
exec /usr/bin/python3 "$SCRIPT_DIR/plugins/codex-bark-notifier/scripts/update-macos.py" "$@"
