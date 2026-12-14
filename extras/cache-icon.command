#!/bin/zsh
set -euo pipefail
echo '请让新 iPhone 和 Mac 连接同一个可信 Wi-Fi。测试时会临时开放端口 8765，仅提供图标。'
exec /usr/bin/python3 "${CODEX_HOME:-$HOME/.codex}/notifications/codex_bark.py" cache-icon
