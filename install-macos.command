#!/bin/zsh
# Finder entry point. The interpreter selected here is also used by the installed hooks.
set -eu
HERE="${0:A:h}"
SETUP="$HERE/plugins/codex-bark-notifier/scripts/setup-macos.py"
if [[ ! -f "$SETUP" ]]; then
  echo '请先解压整个 ZIP，再打开其中的 install-macos.command。请保留同一目录下的 plugins 文件夹。'
  exit 1
fi
if [[ "$(/usr/bin/uname -s)" != Darwin ]]; then
  echo '此安装器仅适用于 macOS。'
  exit 2
fi
echo 'Codex Bark  ·  Mac 安装助手'
echo '请准备好 iPhone，在弹出的窗口中粘贴 Bark 地址。'
for py in /usr/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 "${commands[python3]:-}"; do
  [[ -n "$py" && -x "$py" ]] || continue
  if [[ "$py" = /usr/bin/python3 ]] && ! /usr/bin/xcode-select -p >/dev/null 2>&1; then
    continue
  fi
  if "$py" -I -B -c 'import fcntl,sqlite3,ssl,sys;sys.exit(sys.version_info < (3,9))' >/dev/null 2>&1; then
    exec "$py" -I -B "$SETUP" "$@"
  fi
done
echo '需要 Python 3.9 或更新版本。可安装 Apple 命令行工具，完成后再双击安装器。'
if /usr/bin/osascript -e 'display dialog "未检测到可用的 Python 3.9 或更新版本。是否打开 Apple 命令行工具安装提示？安装完工具后，请再次双击安装器。" with title "Codex Bark" buttons {"取消", "打开安装提示"} default button 2 cancel button 1' >/dev/null 2>&1; then
  /usr/bin/xcode-select --install
fi
exit 1
