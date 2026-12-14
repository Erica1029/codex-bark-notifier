#!/usr/bin/env python3
"""Mac first-run assistant. Test the destination before changing any user files."""
from __future__ import annotations

import getpass
import json
import os
import shlex
import stat
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import codex_bark as notifier
from mac_config import prepare_config
sys.path.pop(0)

PYTHON = str(Path(sys.executable).absolute())
PROMPT = (
    "在 iPhone 打开 Bark，选择「服务器列表 → api.day.app → 复制地址和 Key」。"
    "\n\n在下方粘贴地址，或输入默认服务器的设备 Key。无需 OpenAI API Key。"
    "\n\n安装前会先发送一条测试通知。"
)
DONE = (
    "安装完成。现在请彻底退出 Codex（⌘Q）并重新打开。\n\n"
    "在 Settings → Hooks 查看并信任本工具的 PreToolUse 和 PermissionRequest，"
    "再在本地项目中完成一次简短任务。"
)
# Keep the AppleScript static. The address is returned via a private pipe only.
ADDRESS_SCRIPT = '''
on run argv
    set promptText to item 1 of argv
    set inputBox to display dialog promptText default answer "" buttons {"取消", "发送测试"} default button 2 cancel button 1 with title "Codex Bark · 连接 iPhone" with hidden answer
    return text returned of inputBox
end run
'''
CONFIRM_SCRIPT = '''
set confirmText to "Bark 已接受测试。请确认这台 iPhone 收到「Codex · 连接测试」。" & return & return & "确认后会备份并更新 Codex 通知配置，将地址保存在 Mac 钥匙串。后续通知会向 Bark 发送项目显示名和状态。"
set resultBox to display dialog confirmText with title "Codex Bark · 确认收件" buttons {"取消", "重新输入", "收到并安装"} default button 3 cancel button 1
return button returned of resultBox
'''
FINISH_SCRIPT = '''
on run argv
    display dialog (item 1 of argv) with title "Codex Bark" buttons {"好"} default button 1
end run
'''


def dialog(source: str, *args: str) -> Optional[str]:
    result = subprocess.run(["/usr/bin/osascript", "-e", source, *args],
                            text=True, capture_output=True)
    if result.returncode:
        if "-128" in result.stderr:
            return None
        raise OSError("macOS dialog unavailable")
    return result.stdout.rstrip("\r\n")


def ask_address(error: str) -> Optional[str]:
    message = (error + "\n\n" if error else "") + PROMPT
    try:
        return dialog(ADDRESS_SCRIPT, message)
    except OSError:
        if not sys.stdin.isatty():
            return None
        print(message)
        return getpass.getpass("Bark 地址或 Key（隐藏输入，空白回车退出） ").strip() or None


def confirm_delivery() -> str:
    try:
        result = dialog(CONFIRM_SCRIPT)
        return {"收到并安装": "install", "重新输入": "retry"}.get(result, "cancel")
    except OSError:
        print("确认手机收到测试后，安装器会备份配置并将地址存入 Mac 钥匙串。")
        answer = input("已收到并安装请按 y，重新输入按 r，回车取消。")
        return {"y": "install", "r": "retry"}.get(answer.strip().lower(), "cancel")


def finish(message: str) -> None:
    print(message, flush=True)
    try:
        dialog(FINISH_SCRIPT, message)
    except OSError:
        pass


def verified_phone() -> Optional[str]:
    error = ""
    while True:
        raw = ask_address(error)
        if raw is None:
            return None
        try:
            url = notifier.normalize_push_url(raw)
        except ValueError:
            error = "格式不对。请用「复制地址和 Key」，不要复制首页的 curl 命令。"
            continue
        print("正在发送测试通知，请查看 iPhone。", flush=True)
        if not notifier.send_bark("收到这条通知后，请回到 Mac 点「收到并安装」。",
                                  False, "Codex · 连接测试", push_url=url,
                                  icon=notifier.CODEX_ICON_URL):
            error = "测试失败。请检查网络和 Bark 地址，先在手机 Bark 首页点「发送测试」。"
            continue
        choice = confirm_delivery()
        if choice == "install":
            return url
        if choice != "retry":
            return None
        error = "请检查 iPhone 通知权限和所复制的设备地址，再试一次。"


def merge_hooks(root: dict, runtime: Path) -> dict:
    problem = "hooks.json 的结构无法识别。请检查现有配置后重试。"
    if not isinstance(root, dict) or not isinstance(root.setdefault("hooks", {}), dict):
        raise ValueError(problem)
    for event, mode, status, matcher in (
        ("PermissionRequest", "permission-request", "Checking approval state", None),
        ("PreToolUse", "input-request", "Sending reply reminder", "^request_user_input(_async)?$"),
    ):
        groups = root["hooks"].setdefault(event, [])
        if not isinstance(groups, list):
            raise ValueError(problem)
        # Replace only our own command. Other tools, even similarly named ones, keep their matchers.
        kept = []
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                raise ValueError(problem)
            keep = []
            for hook in group["hooks"]:
                if not isinstance(hook, dict):
                    raise ValueError(problem)
                try:
                    args = shlex.split(str(hook.get("command", "")))
                except ValueError:
                    args = []
                if len(args) >= 3 and args[-2:] == [str(runtime), mode]:
                    continue
                keep.append(hook)
            if keep or not group["hooks"]:
                kept.append({**group, "hooks": keep})
        item = {"type": "command", "command": shlex.join([PYTHON, str(runtime), mode]),
                "timeout": 5, "statusMessage": status}
        entry = {"hooks": [item]}
        if matcher:
            entry["matcher"] = matcher
        root["hooks"][event] = kept + [entry]
    return root


def read_existing(path: Path) -> Optional[bytes]:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("发现链接或非普通配置文件。为避免改错位置，安装已停止。")
    return path.read_bytes() if path.exists() else None


def write_file(path: Path, data: bytes, mode: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def install(home: Path) -> int:
    folder = home / "notifications"
    if folder.is_symlink():
        raise ValueError("notifications 是链接。请先确认 Codex 的真实配置位置。")
    runtime = folder / "codex_bark.py"
    config, hooks = home / "config.toml", home / "hooks.json"
    config_data, hooks_data = read_existing(config), read_existing(hooks)
    text, previous = prepare_config((config_data or b"").decode("utf-8-sig"),
                                    [PYTHON, str(runtime), "notify"])
    try:
        current = json.loads(hooks_data.decode("utf-8-sig")) if hooks_data is not None else {}
    except (ValueError, UnicodeError):
        raise ValueError("hooks.json 无法读取。请检查文件格式后重试。") from None
    merged = merge_hooks(current, runtime)
    plan = {
        runtime: (SCRIPTS / "codex_bark.py").read_bytes(),
        folder / "codex-icon.png": (SCRIPTS.parent / "assets" / "codex-icon.png").read_bytes(),
    }
    if previous:
        plan[folder / "previous-notify.json"] = json.dumps(previous).encode()
    plan[hooks] = (json.dumps(merged, ensure_ascii=False, indent=2) + "\n").encode()
    plan[config] = text.encode()
    before = {config: config_data, hooks: hooks_data}
    before.update({p: read_existing(p) for p in plan if p not in before})
    modes = {p: stat.S_IMODE(p.stat().st_mode) for p, data in before.items() if data is not None}

    url = verified_phone()
    if not url:
        print("已取消，Codex 配置未更改。")
        return 1
    if any(read_existing(p) != data for p, data in before.items()):
        raise ValueError("测试期间配置有变动。请退出 Codex 并重新运行安装器。")

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = home / "backups" / "codex-bark-notifier" / stamp
    backup.mkdir(mode=0o700, parents=True)
    for p, data in before.items():
        if data is not None:
            write_file(backup / p.relative_to(home), data, 0o600)
    print(f"原文件备份位置  {backup}", flush=True)
    written = []
    try:
        for path, data in plan.items():
            write_file(path, data, 0o700 if path == runtime else 0o600)
            written.append(path)
        if any(p.read_bytes() != data for p, data in plan.items()):
            raise RuntimeError("写入验证未通过，已回退通知文件。")
        if not notifier.save_push_url(url):
            raise RuntimeError("钥匙串保存或读取失败，已回退通知文件。请检查钥匙串访问权限后重试。")
    except BaseException:
        for path in reversed(written):
            if before[path] is None:
                path.unlink(missing_ok=True)
            else:
                write_file(path, before[path], modes[path])
        raise
    finish(DONE)
    return 0


def main() -> int:
    if sys.platform != "darwin":
        print("请在 Mac 上运行此安装器。")
        return 2
    try:
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().absolute()
        return install(home)
    except (EOFError, KeyboardInterrupt):
        print("已取消。")
    except UnicodeError:
        finish("Codex 配置文件需要使用 UTF-8 编码。请检查后重试。")
    except (RuntimeError, ValueError) as exc:
        finish(str(exc))
    except OSError:
        finish("无法完成安装。请确认已完整解压，并检查当前用户的文件权限。")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
