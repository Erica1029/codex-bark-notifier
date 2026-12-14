#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import tempfile
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "codex-bark-notifier"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_structure() -> None:
    required = [
        ROOT / "AGENTS.md",
        ROOT / "README.md",
        ROOT / "CONTRIBUTING.md",
        ROOT / "install-windows.cmd",
        ROOT / "install-windows.ps1",
        ROOT / "install-macos.command",
        ROOT / "scripts" / "build-release.py",
        ROOT / "SECURITY.md",
        ROOT / "NOTICE.md",
        ROOT / "docs" / "INSTALL-macOS.md",
        ROOT / "docs" / "INSTALL-Windows.md",
        ROOT / ".github" / "workflows" / "test.yml",
        ROOT / ".agents" / "plugins" / "marketplace.json",
        PLUGIN / ".codex-plugin" / "plugin.json",
        PLUGIN / "assets" / "codex-icon.png",
        PLUGIN / "scripts" / "codex_bark.ps1",
        PLUGIN / "scripts" / "setup-windows.ps1",
        PLUGIN / "scripts" / "codex_bark.py",
        PLUGIN / "scripts" / "setup-macos.py",
        PLUGIN / "skills" / "codex-bark-setup" / "SKILL.md",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    assert not missing, f"missing files: {missing}"


def test_manifests() -> None:
    plugin = json.loads((PLUGIN / ".codex-plugin" / "plugin.json").read_text())
    market = json.loads((ROOT / ".agents" / "plugins" / "marketplace.json").read_text())
    assert plugin["name"] == "codex-bark-notifier"
    assert plugin["version"] == "0.3.0"
    assert plugin["skills"] == "./skills/"
    assert market["name"] == "codex-bark-portable"
    entry = market["plugins"][0]
    assert entry["name"] == plugin["name"]
    assert entry["source"]["path"] == "./plugins/codex-bark-notifier"


def test_no_embedded_secret() -> None:
    suspicious = re.compile(r"https://api\.day\.app/[A-Za-z0-9_-]{12,}")
    for path in ROOT.rglob("*"):
        if path.is_file() and path.suffix.lower() not in {".png", ".zip"}:
            text = path.read_text(encoding="utf-8", errors="ignore")
            assert not suspicious.search(text), f"possible Bark device key in {path}"


def test_shared_contracts() -> None:
    windows = (PLUGIN / "scripts" / "codex_bark.ps1").read_text()
    mac = (PLUGIN / "scripts" / "codex_bark.py").read_text()
    for text in (windows, mac):
        assert "paymentsuccess" in text
        assert "healthnotification" in text
        assert "timeSensitive" in text
        assert "chatgpt://" in text
        assert "PermissionRequest" not in text or "permission" in text.lower()
    setup_windows = (PLUGIN / "scripts" / "setup-windows.ps1").read_text()
    setup_mac = (PLUGIN / "scripts" / "setup-macos.py").read_text()
    assert "ConvertFrom-SecureString" in setup_windows
    assert 'Set-TopLevelTomlValue $config "approval_policy"' not in setup_windows
    assert 'Set-TopLevelTomlValue $config "approvals_reviewer"' not in setup_windows
    assert "sandbox_mode" not in setup_windows
    assert 'set_top_level(config, "approval_policy"' not in setup_mac
    assert 'set_top_level(config, "approvals_reviewer"' not in setup_mac
    assert "resolvedApprovalsReviewer" in windows
    assert "Test-ManualApprovalRequired" in windows
    assert "Handle-InputRequest" in windows
    assert 'thread_source"' in mac
    assert '"thread_source"' in windows
    assert "Test-UserTurn" in windows
    for text in (setup_windows, setup_mac):
        assert "request_user_input" in text
        assert "input-request" in text
    for text in (windows, mac):
        assert "点击打开" not in text
        assert "操作：" not in text


def test_powershell_balanced_delimiters() -> None:
    for path in (PLUGIN / "scripts").glob("*.ps1"):
        text = path.read_text(encoding="utf-8")
        stack = []
        pairs = {")": "(", "]": "[", "}": "{"}
        quote = None
        escaped = False
        comment = False
        for char in text:
            if comment:
                if char == "\n":
                    comment = False
                continue
            if escaped:
                escaped = False
                continue
            if quote:
                if char == "`" and quote == '"':
                    escaped = True
                elif char == quote:
                    quote = None
                continue
            if char == "#":
                comment = True
            elif char in {'"', "'"}:
                quote = char
            elif char in "([{":
                stack.append(char)
            elif char in ")]}":
                assert stack and stack.pop() == pairs[char], f"unbalanced delimiter in {path}"
        assert quote is None and not stack, f"unterminated token in {path}"


def test_macos_config_mutators() -> None:
    setup = load_module("setup_macos", PLUGIN / "scripts" / "setup-macos.py")
    fixture = 'model = "x"\nnotify = ["old"]\n\n[features]\nhooks = false\n\n[other]\nx = 1\n'
    updated, old = setup.prepare_config(fixture, ["new"])
    assert old == ["old"]
    assert 'notify = ["new"]' in updated.split("[features]", 1)[0]
    assert 'approval_policy' not in updated
    assert "[features]\nhooks = true" in updated
    assert "[other]\nx = 1" in updated

    hooks = setup.merge_hooks({}, Path("/tmp/codex_bark.py"))["hooks"]
    assert hooks["PreToolUse"][0]["matcher"] == "^request_user_input(_async)?$"
    assert "input-request" in hooks["PreToolUse"][0]["hooks"][0]["command"]
    assert "permission-request" in hooks["PermissionRequest"][0]["hooks"][0]["command"]


def test_manual_approval_filter_and_compact_copy() -> None:
    runtime = load_module("codex_bark_filter", PLUGIN / "scripts" / "codex_bark.py")
    session = "session-123"
    log = "\n".join(
        [
            f"conversationId={session} resolvedApprovalPolicy=on-request resolvedApprovalsReviewer=user",
            f"conversationId={session} resolvedApprovalPolicy=on-request resolvedApprovalsReviewer=auto_review",
        ]
    )
    assert runtime.reviewer_from_log_text(log, session) == "auto_review"
    runtime.read_object = lambda path: {"electron-workspace-root-labels": {"/tmp/My Project": "Research"}}
    runtime.database_projects = lambda *_: (None, [])
    assert runtime.task_name({"cwd": "/tmp/My Project"}) == "Research"
    assert runtime.LEGACY_KEYCHAIN_SERVICE == "codex-bark"

    with tempfile.TemporaryDirectory() as temporary:
        log_path = Path(temporary) / "2026" / "codex-desktop-test.log"
        log_path.parent.mkdir(parents=True)
        log_path.write_text(log, encoding="utf-8")
        assert runtime.desktop_reviewer(session, [Path(temporary)]) == "auto_review"

    sent = []
    runtime.send_bark = lambda body, urgent, title: sent.append((title, body, urgent)) or True
    runtime.update_claim = lambda *_args, **_kwargs: True
    payload = {
        "session_id": session,
        "turn_id": "turn-1",
        "cwd": "/tmp/My Project",
        "permission_mode": "default",
        "tool_name": "Bash",
    }

    runtime.desktop_reviewer = lambda _session_id: "auto_review"
    runtime.handle_permission_request(json.dumps(payload))
    assert sent == []

    runtime.desktop_reviewer = lambda _session_id: "user"
    runtime.handle_permission_request(json.dumps(payload))
    assert sent == [("Research", "⚠️ 需要批准", True)]

    sent.clear()
    full_access_log = (
        f"conversationId={session} resolvedApprovalPolicy=never "
        "resolvedApprovalsReviewer=user"
    )
    assert runtime.reviewer_from_log_text(full_access_log, session) is None

    payload["permission_mode"] = "bypassPermissions"
    runtime.handle_permission_request(json.dumps(payload))
    assert sent == []


def test_compact_completion_copy() -> None:
    runtime = load_module("codex_bark_copy", PLUGIN / "scripts" / "codex_bark.py")
    sent = []
    runtime.read_object = lambda path: {
        "thread-project-assignments": {"thread-1": {"projectId": "id", "projectKind": "local"}},
        "local-projects": {"id": {"name": "Design Lab"}},
    }
    runtime.send_bark = lambda body, urgent, title: sent.append((title, body, urgent)) or True
    runtime.update_claim = lambda *_args, **_kwargs: True
    runtime.is_user_thread = lambda _thread_id: True
    base = {
        "type": "agent-turn-complete",
        "thread-id": "thread-1",
        "turn-id": "turn-1",
        "cwd": "/tmp/Payments",
    }
    runtime.handle_notify(json.dumps({**base, "last-assistant-message": "完成。"}))
    assert sent == [("Design Lab", "✅ 已完成", False)]
    sent.clear()
    runtime.handle_notify(
        json.dumps({**base, "turn-id": "turn-2", "last-assistant-message": "请选择下一步？"})
    )
    assert sent == [("Design Lab", "💬 等待回复", True)]

    sent.clear()
    runtime.is_user_thread = lambda _thread_id: False
    runtime.handle_notify(
        json.dumps({**base, "turn-id": "turn-title", "last-assistant-message": "Moshi vs Bark"})
    )
    assert sent == []

    runtime.is_user_thread = lambda _thread_id: True
    runtime.handle_notify(
        json.dumps({**base, "turn-id": "turn-empty", "last-assistant-message": ""})
    )
    assert sent == []


def test_input_request_filter() -> None:
    runtime = load_module("codex_bark_input", PLUGIN / "scripts" / "codex_bark.py")
    sent = []
    runtime.read_object = lambda path: {
        "thread-project-assignments": {"thread-1": {"projectId": "id", "projectKind": "local"}},
        "local-projects": {"id": {"name": "Research Team"}},
    }
    runtime.send_bark = lambda body, urgent, title: sent.append((title, body, urgent)) or True
    runtime.update_claim = lambda *_args, **_kwargs: True
    runtime.is_user_thread = lambda _thread_id: True
    payload = {
        "hook_event_name": "PreToolUse",
        "session_id": "thread-1",
        "turn_id": "turn-1",
        "tool_use_id": "tool-1",
        "tool_name": "request_user_input",
        "cwd": "/tmp/Eric AI Wiki",
    }

    runtime.handle_input_request(json.dumps(payload))
    assert sent == [("Research Team", "💬 等待回复", True)]

    sent.clear()
    runtime.handle_input_request(json.dumps({**payload, "tool_name": "request_user_input_async"}))
    assert sent == [("Research Team", "💬 有新问题", True)]
    sent.clear()
    runtime.handle_input_request(json.dumps({**payload, "agent_id": "subagent"}))
    runtime.handle_input_request(json.dumps({**payload, "review_only": True}))
    runtime.handle_input_request(json.dumps({**payload, "tool_name": "Bash"}))
    assert sent == []

    runtime.is_user_thread = lambda _thread_id: False
    runtime.handle_input_request(json.dumps(payload))
    assert sent == []

    first = runtime.event_key("input", payload)
    second = runtime.event_key("input", {**payload, "tool_use_id": "tool-2"})
    assert first != second

def test_user_thread_filter() -> None:
    runtime = load_module("codex_bark_user_thread", PLUGIN / "scripts" / "codex_bark.py")
    user_id = "019f5e5c-9011-7a92-aeca-3d0b62d88763"
    subagent_id = "019f5e6a-7d8b-7dd1-8190-48385a2e4351"
    internal_id = "019f5e5f-61b5-7d30-ad8a-003e51a5a244"

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary) / "sessions"
        root.mkdir(parents=True)
        for thread_id, thread_source in ((user_id, "user"), (subagent_id, "subagent")):
            path = root / f"rollout-test-{thread_id}.jsonl"
            path.write_text(
                json.dumps(
                    {
                        "type": "session_meta",
                        "payload": {"id": thread_id, "thread_source": thread_source},
                    }
                )
                + "\n",
                encoding="utf-8",
            )

        assert runtime.is_user_thread(user_id, [root])
        assert not runtime.is_user_thread(subagent_id, [root])
        assert not runtime.is_user_thread(internal_id, [root])
        assert not runtime.is_user_thread("", [root])


def test_macos_bark_form_contract() -> None:
    runtime = load_module("codex_bark_runtime", PLUGIN / "scripts" / "codex_bark.py")
    captured = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            captured.update(urllib.parse.parse_qs(self.rfile.read(length).decode()))
            body = b'{"code":200}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format, *args):
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.timeout = 3
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    runtime.get_push_url = lambda: f"http://127.0.0.1:{server.server_port}/device-key"
    runtime.read_object = lambda path: {"icon_url": "http://old-mac.local:8765/codex-icon.png"}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    from unittest.mock import patch
    try:
        with patch.object(urllib.request, "urlopen", opener.open):
            assert runtime.send_bark("⚠️ 需要批准", True, title="设计 · Project")
    finally:
        thread.join(timeout=3)
        server.server_close()
    assert captured["title"] == ["设计 · Project"]
    assert captured["body"] == ["⚠️ 需要批准"]
    assert captured["group"] == ["Codex"]
    assert captured["sound"] == ["healthnotification"]
    assert captured["level"] == ["timeSensitive"]
    assert captured["url"] == ["chatgpt://"]
    assert captured["icon"] == [runtime.CODEX_ICON_URL]
    assert captured["icon"][0].startswith("https://raw.githubusercontent.com/")


def test_release_archives() -> None:
    import subprocess
    import zipfile

    subprocess.run([sys.executable, str(ROOT / "scripts" / "build-release.py")], check=True)
    version = "0.3.0"
    mac = ROOT / "dist" / f"Codex-Bark-Notifier-macOS-{version}.zip"
    windows = ROOT / "dist" / f"Codex-Bark-Notifier-Windows-{version}.zip"
    assert mac.is_file() and windows.is_file()
    with zipfile.ZipFile(mac) as archive:
        names = archive.namelist()
        assert any(name.endswith("install-macos.command") for name in names)
        update = next(name for name in names if name.endswith("update-macos.command"))
        assert archive.getinfo(update).external_attr >> 16 & 0o111
        assert any(name.endswith("scripts/update-macos.py") for name in names)
        assert not any(name.endswith("install-windows.cmd") for name in names)
        assert not any("__pycache__" in name or name.endswith(".pyc") for name in names)
        assert archive.testzip() is None
    with zipfile.ZipFile(windows) as archive:
        names = archive.namelist()
        assert any(name.endswith("install-windows.cmd") for name in names)
        assert not any(name.endswith("install-macos.command") for name in names)
        assert not any(name.endswith("update-macos.command") for name in names)
        assert archive.testzip() is None


def main() -> int:
    tests = [
        test_structure,
        test_manifests,
        test_no_embedded_secret,
        test_shared_contracts,
        test_powershell_balanced_delimiters,
        test_macos_config_mutators,
        test_manual_approval_filter_and_compact_copy,
        test_compact_completion_copy,
        test_input_request_filter,
        test_user_thread_filter,
        test_macos_bark_form_contract,
        test_release_archives,
    ]
    for test in tests:
        test()
        print(f"PASS {test.__name__}")
    import unittest
    extra = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_macos_*.py")
    return 0 if unittest.TextTestRunner().run(extra).wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
