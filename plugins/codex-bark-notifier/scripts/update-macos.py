#!/usr/bin/env python3
"""Upgrade an installed notifier without rewriting Codex settings or credentials."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path


PLUGIN = Path(__file__).resolve().parent.parent


def run_test(script: Path, mode: str) -> bool:
    try:
        result = subprocess.run(
            ["/usr/bin/python3", str(script), mode],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def existing_notifier(path: Path) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    content = path.read_bytes()
    return all(tag in content for tag in (b"codex-bark", b"def send_bark(", b"def handle_notify("))


def has_question_hook(home: Path) -> bool:
    try:
        hooks = json.loads((home / "hooks.json").read_text("utf-8"))["hooks"]["PreToolUse"]
        return any(
            "codex_bark.py" in item["command"] and "input-request" in item["command"]
            for group in hooks for item in group.get("hooks", [])
            if isinstance(item, dict) and isinstance(item.get("command"), str)
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def update(home: Path) -> int:
    folder = home / "notifications"
    target = folder / "codex_bark.py"
    if not existing_notifier(target):
        print("未找到可升级的 Codex Bark 通知器。请检查安装位置，再运行 install-macos.command。")
        return 1

    print("正在升级通知器。保留原有 Codex 设置和钥匙串中的 Bark 地址。", flush=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = home / "backups" / "codex-bark-notifier-runtime" / stamp / target.name
    backup.parent.mkdir(mode=0o700, parents=True)
    shutil.copy2(target, backup)
    print(f"已备份原脚本至 {backup}")

    # Test before publishing. A failed or interrupted self-test leaves the live file intact.
    with tempfile.TemporaryDirectory(prefix=".bark-update-", dir=folder) as staging:
        staged = Path(staging) / target.name
        shutil.copyfile(PLUGIN / "scripts" / target.name, staged)
        staged.chmod(0o700)
        if not run_test(staged, "self-test"):
            print("新版自检未通过，已保留原脚本。")
            return 1

        icon = folder / "codex-icon.png"
        if not icon.exists() and not icon.is_symlink() and not (folder / "icon" / icon.name).exists():
            staged_icon = Path(staging) / icon.name
            shutil.copyfile(PLUGIN / "assets" / icon.name, staged_icon)
            staged_icon.chmod(0o600)
            os.replace(staged_icon, icon)
        os.replace(staged, target)

    if not has_question_hook(home):
        print("在 hooks.json 中未找到交互提问提醒。如需启用，可运行 install-macos.command 并重启 Codex，核对并信任提问 Hook。")
    print("升级完成，正在发送一条图标测试。项目之外的测试标题通常为 Codex。", flush=True)
    if run_test(target, "test-project"):
        print("测试请求已提交。请在 iPhone 上确认通知和图标，再用实际项目检查显示名称。")
        return 0

    command = f"/usr/bin/python3 {shlex.quote(str(target))}"
    print("未能确认测试请求成功，升级已保留。请检查网络和 Bark 地址。")
    print("如需换绑，请在终端运行以下命令，在隐藏输入提示中粘贴完整推送地址。")
    print(f"{command} configure")
    print("在项目目录中重新测试可运行")
    print(f"{command} test-project")
    return 1


def main() -> int:
    if sys.platform != "darwin":
        print("此更新器仅适用于 macOS。", file=sys.stderr)
        return 2
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    try:
        return update(home)
    except OSError as error:
        print(f"更新遇到文件错误，请检查安装包和目录权限。{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
