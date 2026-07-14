#!/usr/bin/env python3
"""Portable macOS Codex-to-Bark notifier. Hook failures never block Codex."""

from __future__ import annotations

import fcntl
import getpass
import hashlib
import http.server
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional


CODEX_HOME = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
BASE_DIR = CODEX_HOME / "notifications"
ICON_FILE = BASE_DIR / "codex-icon.png"
LEGACY_ICON_FILE = BASE_DIR / "icon" / "codex-icon.png"
SETTINGS_FILE = BASE_DIR / "settings.json"
STATE_FILE = BASE_DIR / "state.json"
PREVIOUS_NOTIFY_FILE = BASE_DIR / "previous-notify.json"
KEYCHAIN_SERVICE = "codex-bark-notifier"
LEGACY_KEYCHAIN_SERVICE = "codex-bark"
KEYCHAIN_ACCOUNT = "push-url"
CHATGPT_URL = "chatgpt://"
ICON_PORT = 8765
DESKTOP_LOG_ROOT = Path.home() / "Library" / "Logs" / "com.openai.codex"
MANUAL_REVIEWER = "user"
THREAD_ID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def normalize_push_url(raw_url: str) -> str:
    parsed = urllib.parse.urlsplit(raw_url.strip())
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.scheme != "https" or not parsed.netloc or not parts:
        raise ValueError("Bark URL must be an HTTPS URL containing a device key")
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "/" + parts[0], "", ""))


def get_push_url() -> Optional[str]:
    for service in (KEYCHAIN_SERVICE, LEGACY_KEYCHAIN_SERVICE):
        try:
            result = subprocess.run(
                [
                    "/usr/bin/security",
                    "find-generic-password",
                    "-a",
                    KEYCHAIN_ACCOUNT,
                    "-s",
                    service,
                    "-w",
                ],
                text=True,
                capture_output=True,
                timeout=3,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if result.returncode != 0:
            continue
        try:
            return normalize_push_url(result.stdout)
        except ValueError:
            continue
    return None


def configure_keychain() -> int:
    try:
        push_url = normalize_push_url(getpass.getpass("Paste Bark push URL (input hidden): "))
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled; Keychain was not changed.", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"Invalid URL: {error}", file=sys.stderr)
        return 1
    result = subprocess.run(
        [
            "/usr/bin/security",
            "add-generic-password",
            "-U",
            "-a",
            KEYCHAIN_ACCOUNT,
            "-s",
            KEYCHAIN_SERVICE,
            "-w",
            push_url,
        ],
        text=True,
        capture_output=True,
    )
    if result.returncode != 0 or get_push_url() != push_url:
        print("Keychain write verification failed.", file=sys.stderr)
        return 1
    print("Bark push URL saved in macOS Keychain.")
    return 0


def clean_text(value: Any, limit: int) -> str:
    text = str(value or "")
    text = re.sub(r"https?://\S+", "[link]", text, flags=re.IGNORECASE)
    text = re.sub(
        r"(?i)\b(api[_ -]?key|token|password|secret)\b\s*[:=]\s*\S+",
        r"\1=[redacted]",
        text,
    )
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def task_name(payload: Dict[str, Any]) -> str:
    cwd = str(payload.get("cwd") or "")
    if cwd:
        return clean_text(Path(cwd).name, 32) or "Codex"
    return "Codex"


def needs_input(message: str) -> bool:
    if not message:
        return False
    if message.rstrip().endswith(("?", "？")):
        return True
    return bool(
        re.search(
            r"(?i)(需要你|请你|请选择|请确认|请提供|回复我|waiting for your|need your)"
            r".{0,32}(回复|选择|确认|提供|answer|reply|choose|confirm)",
            message,
        )
    )


def event_thread_id(payload: Dict[str, Any]) -> str:
    return str(payload.get("session_id") or payload.get("thread-id") or "")


def is_user_thread(thread_id: str, roots: Optional[list[Path]] = None) -> bool:
    if not THREAD_ID_PATTERN.fullmatch(thread_id):
        return False
    search_roots = roots or [CODEX_HOME / "sessions", CODEX_HOME / "archived_sessions"]
    for root in search_roots:
        try:
            candidates = root.rglob(f"*{thread_id}.jsonl")
            for path in candidates:
                try:
                    with path.open("r", encoding="utf-8") as handle:
                        metadata = json.loads(handle.readline())
                except (OSError, json.JSONDecodeError, TypeError):
                    continue
                payload = metadata.get("payload") or {}
                if metadata.get("type") != "session_meta":
                    continue
                if str(payload.get("id") or "") != thread_id:
                    continue
                return payload.get("thread_source") == "user"
        except OSError:
            continue
    return False


def is_user_turn(payload: Dict[str, Any]) -> bool:
    thread_id = event_thread_id(payload)
    turn_id = str(payload.get("turn_id") or payload.get("turn-id") or "")
    message = str(payload.get("last-assistant-message") or "").strip()
    return bool(thread_id and turn_id and message and is_user_thread(thread_id))


def reviewer_from_log_text(text: str, session_id: str) -> Optional[str]:
    marker = f"conversationId={session_id}"
    for line in reversed(text.splitlines()):
        if marker not in line:
            continue
        policy = re.search(r"\bresolvedApprovalPolicy=([A-Za-z0-9_-]+)", line)
        if policy and policy.group(1) == "never":
            return None
        match = re.search(r"\bresolvedApprovalsReviewer=([A-Za-z0-9_-]+)", line)
        if match:
            return match.group(1)
    return None


def read_tail(path: Path, max_bytes: int = 1_500_000) -> str:
    with path.open("rb") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        handle.seek(max(0, size - max_bytes))
        return handle.read().decode("utf-8", errors="ignore")


def desktop_reviewer(session_id: str, roots: Optional[list[Path]] = None) -> Optional[str]:
    if not session_id:
        return None
    override = os.environ.get("CODEX_BARK_LOG_ROOT")
    search_roots = roots or ([Path(override)] if override else [DESKTOP_LOG_ROOT])
    files = []
    for root in search_roots:
        try:
            files.extend(root.rglob("codex-desktop-*.log"))
        except OSError:
            continue
    dated_files = []
    for path in files:
        try:
            dated_files.append((path.stat().st_mtime, path))
        except OSError:
            continue
    dated_files.sort(key=lambda item: item[0], reverse=True)
    for _, path in dated_files[:12]:
        try:
            reviewer = reviewer_from_log_text(read_tail(path), session_id)
        except OSError:
            continue
        if reviewer:
            return reviewer
    return None


def manual_approval_required(payload: Dict[str, Any]) -> bool:
    if str(payload.get("permission_mode") or "") in {"dontAsk", "bypassPermissions"}:
        return False
    session_id = str(payload.get("session_id") or payload.get("thread-id") or "")
    return desktop_reviewer(session_id) == MANUAL_REVIEWER


def icon_url() -> Optional[str]:
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        value = str(data.get("icon_url") or "")
        return value or None
    except (OSError, json.JSONDecodeError, TypeError):
        if active_icon_file().is_file():
            hostname = socket.gethostname().split(".")[0]
            return f"http://{hostname}.local:{ICON_PORT}/codex-icon.png"
        return None


def active_icon_file() -> Path:
    return ICON_FILE if ICON_FILE.is_file() else LEGACY_ICON_FILE


def event_key(prefix: str, payload: Dict[str, Any]) -> str:
    identity = {
        "session": payload.get("session_id") or payload.get("thread-id"),
        "turn": payload.get("turn_id") or payload.get("turn-id"),
        "tool": payload.get("tool_name"),
        "tool_use": payload.get("tool_use_id") or payload.get("tool-use-id"),
    }
    digest = hashlib.sha256(
        json.dumps(identity, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return f"{prefix}:{digest}"


def update_claim(key: str, remove: bool = False) -> bool:
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    with STATE_FILE.open("a+", encoding="utf-8") as handle:
        os.chmod(STATE_FILE, 0o600)
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        handle.seek(0)
        try:
            state = json.load(handle)
        except (json.JSONDecodeError, TypeError):
            state = {}
        cutoff = time.time() - 86400
        state = {name: ts for name, ts in state.items() if float(ts) >= cutoff}
        if remove:
            state.pop(key, None)
            claimed = True
        elif key in state:
            claimed = False
        else:
            state[key] = time.time()
            claimed = True
        handle.seek(0)
        handle.truncate()
        json.dump(state, handle, separators=(",", ":"))
        handle.flush()
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    return claimed


def send_bark(body: str, urgent: bool) -> bool:
    push_url = get_push_url()
    if not push_url:
        return False
    fields = {
        "title": "Codex",
        "body": body,
        "group": "Codex",
        "sound": "healthnotification" if urgent else "paymentsuccess",
        "level": "timeSensitive" if urgent else "active",
        "isArchive": "1",
        "url": CHATGPT_URL,
    }
    custom_icon = icon_url()
    if custom_icon:
        fields["icon"] = custom_icon
    request = urllib.request.Request(
        push_url,
        data=urllib.parse.urlencode(fields).encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            raw = response.read(4096)
            if not 200 <= response.status < 300:
                return False
    except (OSError, urllib.error.URLError):
        return False
    try:
        decoded = json.loads(raw.decode("utf-8"))
        return int(decoded.get("code", 200)) == 200
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
        return True


def forward_existing_notify(raw_payload: str) -> None:
    try:
        parts = json.loads(PREVIOUS_NOTIFY_FILE.read_text(encoding="utf-8"))
        if not isinstance(parts, list) or not parts:
            return
        subprocess.run(
            [str(part) for part in parts] + [raw_payload],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return


def handle_notify(raw_payload: str) -> None:
    forward_existing_notify(raw_payload)
    try:
        payload = json.loads(raw_payload)
    except (json.JSONDecodeError, TypeError):
        return
    if payload.get("type") != "agent-turn-complete":
        return
    if not is_user_turn(payload):
        return
    key = event_key("complete", payload)
    if not update_claim(key):
        return
    task = task_name(payload)
    waiting = needs_input(clean_text(payload.get("last-assistant-message"), 180))
    if waiting:
        body = f"💬「{task}」等待回复"
    else:
        body = f"✅「{task}」已完成"
    if not send_bark(body, waiting):
        update_claim(key, remove=True)


def handle_permission_request(raw_payload: str) -> None:
    try:
        payload = json.loads(raw_payload)
    except (json.JSONDecodeError, TypeError):
        return
    if not manual_approval_required(payload):
        return
    key = event_key("permission", payload)
    if not update_claim(key):
        return
    body = f"⚠️「{task_name(payload)}」需要批准"
    if not send_bark(body, True):
        update_claim(key, remove=True)


def handle_input_request(raw_payload: str) -> None:
    try:
        payload = json.loads(raw_payload)
    except (json.JSONDecodeError, TypeError):
        return
    if payload.get("tool_name") != "request_user_input":
        return
    if not is_user_thread(event_thread_id(payload)):
        return
    key = event_key("input", payload)
    if not update_claim(key):
        return
    body = f"💬「{task_name(payload)}」等待回复"
    if not send_bark(body, True):
        update_claim(key, remove=True)


class QuietIconHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, _format: str, *args: object) -> None:
        return


def serve_icon() -> int:
    icon_file = active_icon_file()
    if not icon_file.is_file():
        print(f"Missing icon: {ICON_FILE}", file=sys.stderr)
        return 1
    os.chdir(icon_file.parent)

    class IconHandler(QuietIconHandler):
        def translate_path(self, path: str) -> str:
            if urllib.parse.urlsplit(path).path == "/codex-icon.png":
                return str(icon_file)
            return str(icon_file.parent / "__not_found__")

    server = http.server.ThreadingHTTPServer(("0.0.0.0", ICON_PORT), IconHandler)
    print(f"Temporary icon server on port {ICON_PORT}; press Control-C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def test_notification(kind: str) -> int:
    examples = {
        "complete": ("✅「Bark 通知测试」已完成", False),
        "approval": ("⚠️「Bark 通知测试」需要批准", True),
        "input": ("💬「Bark 通知测试」等待回复", True),
    }
    body, urgent = examples[kind]
    if send_bark(body, urgent):
        print(f"Sent {kind} test notification.")
        return 0
    print("Send failed. Run setup again and check network access.", file=sys.stderr)
    return 1


def self_test() -> int:
    assert normalize_push_url("https://api.day.app/abc/example") == "https://api.day.app/abc"
    assert task_name({"cwd": "/tmp/Codex-Bark-Notifier"}) == "Codex-Bark-Notifier"
    assert needs_input("请选择下一步？")
    assert not needs_input("任务已经完成。")
    sample = (
        "x conversationId=abc resolvedApprovalPolicy=on-request "
        "resolvedApprovalsReviewer=user y"
    )
    assert reviewer_from_log_text(sample, "abc") == "user"
    full_access = (
        "x conversationId=abc resolvedApprovalPolicy=never "
        "resolvedApprovalsReviewer=user y"
    )
    assert reviewer_from_log_text(full_access, "abc") is None
    print("Self-test passed.")
    return 0


def main() -> int:
    try:
        mode = sys.argv[1] if len(sys.argv) > 1 else "check"
        if mode == "notify":
            handle_notify(sys.argv[2] if len(sys.argv) > 2 else "{}")
            return 0
        if mode == "permission-request":
            handle_permission_request(sys.stdin.read())
            return 0
        if mode == "input-request":
            handle_input_request(sys.stdin.read())
            return 0
        if mode == "configure":
            return configure_keychain()
        if mode == "serve-icon":
            return serve_icon()
        if mode == "test-complete":
            return test_notification("complete")
        if mode == "test-approval":
            return test_notification("approval")
        if mode == "test-input":
            return test_notification("input")
        if mode == "self-test":
            return self_test()
        if mode == "check":
            print("Bark secret:", "configured" if get_push_url() else "missing or invalid")
            print("Codex icon:", "ready" if active_icon_file().is_file() else "missing")
            if icon_url():
                print("Icon URL:", icon_url())
            return 0
        print(f"Unknown mode: {mode}", file=sys.stderr)
        return 2
    except Exception as error:
        if len(sys.argv) > 1 and sys.argv[1] in {"notify", "permission-request", "input-request"}:
            return 0
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
