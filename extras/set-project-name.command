#!/bin/zsh
set -euo pipefail
runtime="${CODEX_HOME:-$HOME/.codex}/notifications/codex_bark.py"
folder=$(/usr/bin/osascript -e 'POSIX path of (choose folder with prompt "选择要补充显示名称的 Codex 项目文件夹")') || exit 0
cd -- "$folder"
exec /usr/bin/python3 "$runtime" set-fallback
