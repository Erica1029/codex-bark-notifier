#!/usr/bin/env python3
"""Install the macOS runtime without exposing the Bark URL to Codex."""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Tuple


def split_top_level(content: str) -> Tuple[str, str]:
    match = re.search(r"(?m)^[ \t]*\[", content)
    index = match.start() if match else len(content)
    return content[:index], content[index:]


def set_top_level(content: str, key: str, value: str) -> str:
    top, tail = split_top_level(content)
    pattern = re.compile(rf"(?m)^[ \t]*{re.escape(key)}[ \t]*=.*$")
    line = f"{key} = {value}"
    if pattern.search(top):
        top = pattern.sub(line, top, count=1)
    else:
        if top and not top.endswith("\n"):
            top += "\n"
        top += line + "\n"
    return top + tail


def set_section_value(content: str, section: str, key: str, value: str) -> str:
    header = re.search(rf"(?m)^[ \t]*\[{re.escape(section)}\][ \t]*$", content)
    if not header:
        separator = "" if not content else ("" if content.endswith("\n") else "\n")
        return content + separator + f"\n[{section}]\n{key} = {value}\n"
    body_start = header.end()
    next_header = re.search(r"(?m)^[ \t]*\[", content[body_start:])
    body_end = body_start + next_header.start() if next_header else len(content)
    body = content[body_start:body_end]
    pattern = re.compile(rf"(?m)^[ \t]*{re.escape(key)}[ \t]*=.*$")
    line = f"{key} = {value}"
    if pattern.search(body):
        body = pattern.sub(line, body, count=1)
    else:
        if body and not body.endswith("\n"):
            body += "\n"
        body += line + "\n"
    return content[:body_start] + body + content[body_end:]


def save_existing_notify(content: str, destination: Path) -> None:
    top, _ = split_top_level(content)
    match = re.search(r"(?m)^[ \t]*notify[ \t]*=[ \t]*(.+?)[ \t]*$", top)
    if not match or "codex_bark.py" in match.group(1):
        return
    try:
        command = json.loads(match.group(1))
    except json.JSONDecodeError:
        print("Warning: existing notify was backed up but cannot be forwarded automatically.")
        return
    if isinstance(command, list) and command:
        destination.write_text(json.dumps(command, separators=(",", ":")), encoding="utf-8")
        os.chmod(destination, 0o600)


def merge_hooks(root: Dict[str, Any], runtime: Path) -> Dict[str, Any]:
    hooks = root.setdefault("hooks", {})
    permission_hooks = hooks.setdefault("PermissionRequest", [])
    if "permission-request" not in json.dumps(permission_hooks):
        permission_hooks.append(
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": f"/usr/bin/python3 {shlex.quote(str(runtime))} permission-request",
                        "timeout": 5,
                        "statusMessage": "Checking approval state",
                    }
                ]
            }
        )
    input_hooks = hooks.setdefault("PreToolUse", [])
    if "input-request" not in json.dumps(input_hooks):
        input_hooks.append(
            {
                "matcher": "^request_user_input$",
                "hooks": [
                    {
                        "type": "command",
                        "command": f"/usr/bin/python3 {shlex.quote(str(runtime))} input-request",
                        "timeout": 5,
                        "statusMessage": "Sending reply reminder",
                    }
                ],
            }
        )
    return root


def local_icon_url() -> str:
    hostname = socket.gethostname().split(".")[0]
    return f"http://{hostname}.local:8765/codex-icon.png"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-icon-cache", action="store_true")
    args = parser.parse_args()
    if sys.platform != "darwin":
        print("This installer is for macOS. Use install-windows.cmd on Windows.", file=sys.stderr)
        return 2

    plugin_root = Path(__file__).resolve().parent.parent
    codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    target_dir = codex_home / "notifications"
    config_path = codex_home / "config.toml"
    hooks_path = codex_home / "hooks.json"
    runtime_source = Path(__file__).with_name("codex_bark.py")
    runtime_target = target_dir / "codex_bark.py"
    icon_source = plugin_root / "assets" / "codex-icon.png"
    icon_target = target_dir / "codex-icon.png"
    settings_path = target_dir / "settings.json"
    previous_notify = target_dir / "previous-notify.json"
    backup_dir = codex_home / "backups" / "codex-bark-notifier" / datetime.now().strftime("%Y%m%d-%H%M%S")

    hook_root: Dict[str, Any] = {}
    if hooks_path.exists():
        try:
            hook_root = json.loads(hooks_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            print("Existing hooks.json is invalid; no changes were made.", file=sys.stderr)
            return 1

    target_dir.mkdir(parents=True, exist_ok=True)
    backup_dir.mkdir(parents=True, exist_ok=True)
    if config_path.exists():
        shutil.copy2(config_path, backup_dir / "config.toml")
    if hooks_path.exists():
        shutil.copy2(hooks_path, backup_dir / "hooks.json")

    shutil.copy2(runtime_source, runtime_target)
    shutil.copy2(icon_source, icon_target)
    os.chmod(runtime_target, 0o700)
    os.chmod(icon_target, 0o600)

    print("Codex Bark Notifier - macOS setup")
    print("Enter the Bark URL only in the secure prompt; never paste it into Codex chat.")
    configured = subprocess.run(["/usr/bin/python3", str(runtime_target), "configure"]).returncode
    if configured != 0:
        return configured

    settings_path.write_text(json.dumps({"icon_url": local_icon_url()}), encoding="utf-8")
    os.chmod(settings_path, 0o600)

    config = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
    save_existing_notify(config, previous_notify)
    command = ["/usr/bin/python3", str(runtime_target), "notify"]
    config = set_top_level(config, "notify", json.dumps(command))
    config = set_section_value(config, "features", "hooks", "true")
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(config, encoding="utf-8")
    os.chmod(config_path, 0o600)

    hooks_path.write_text(
        json.dumps(merge_hooks(hook_root, runtime_target), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.chmod(hooks_path, 0o600)

    print(f"Configuration installed. Backup: {backup_dir}")
    subprocess.run(["/usr/bin/python3", str(runtime_target), "check"], check=False)

    if not args.skip_icon_cache:
        print("Keep the iPhone and Mac on the same Wi-Fi for first icon cache.")
        server = subprocess.Popen(
            ["/usr/bin/python3", str(runtime_target), "serve-icon"],
            stdin=subprocess.DEVNULL,
        )
        try:
            time.sleep(1)
            complete = subprocess.run(
                ["/usr/bin/python3", str(runtime_target), "test-complete"]
            ).returncode
            approval = subprocess.run(
                ["/usr/bin/python3", str(runtime_target), "test-approval"]
            ).returncode
            if complete or approval:
                print("Test push failed; configuration remains installed.", file=sys.stderr)
            input("After both alerts arrive and the Codex icon is visible, press Enter: ")
        finally:
            server.terminate()
            try:
                server.wait(timeout=3)
            except subprocess.TimeoutExpired:
                server.kill()

    print("Setup complete.")
    print("1. Restart Codex and trust the PermissionRequest and PreToolUse Hooks.")
    print("2. Select Set up Remote in the desktop sidebar and pair ChatGPT mobile.")
    print("The installer preserved all existing Codex permission settings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
