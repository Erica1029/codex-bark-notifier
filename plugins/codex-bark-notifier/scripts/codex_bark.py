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
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, Optional, Tuple


CODEX_HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
BASE_DIR = CODEX_HOME / "notifications"
ICON_FILE = BASE_DIR / "codex-icon.png"
LEGACY_ICON_FILE = BASE_DIR / "icon" / "codex-icon.png"
SETTINGS_FILE = BASE_DIR / "settings.json"
FALLBACK_NAMES_FILE = BASE_DIR / "project-names.json"
STATE_FILE = BASE_DIR / "state.json"
PREVIOUS_NOTIFY_FILE = BASE_DIR / "previous-notify.json"
KEYCHAIN_SERVICE = "codex-bark-notifier"
LEGACY_KEYCHAIN_SERVICE = "codex-bark"
KEYCHAIN_ACCOUNT = "push-url"
CHATGPT_URL = "chatgpt://"
ICON_PORT = 8765
CODEX_ICON_URL = (
    "https://raw.githubusercontent.com/Erica1029/codex-bark-notifier/"
    "v0.2.2/plugins/codex-bark-notifier/assets/codex-icon.png"
)
DESKTOP_LOG_ROOT = Path.home() / "Library" / "Logs" / "com.openai.codex"
MANUAL_REVIEWER = "user"
THREAD_ID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def normalize_push_url(raw_url: str) -> str:
    """Accept the iPhone copy action or a default Bark short UUID, never a command."""
    value = raw_url.strip()
    if re.fullmatch(r"[2-9A-HJ-NP-Za-km-z]{13,22}", value):
        value = "https://api.day.app/" + value
    invalid = "请复制 Bark 的「地址和 Key」，或只输入默认服务器的设备 Key。"
    if (not value.lower().startswith("https://") or len(value) > 1024
            or re.search(r"[\s\x00-\x1f\\<>\x22\x27]", value)):
        raise ValueError(invalid)
    try:
        parsed = urllib.parse.urlsplit(value)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        raise ValueError(invalid) from None
    if not host or not parsed.netloc.isascii() or "@" in parsed.netloc or port == 0:
        raise ValueError(invalid)
    key = parsed.path.strip("/").split("/", 1)[0]
    if (not re.fullmatch(r"[a-zA-Z0-9_-]{1,256}", key)
            or key.lower() in {"push", "register", "ping", "device_key", "your_key"}
            or key.startswith(("sk-", "ghp_", "github_pat_"))):
        raise ValueError(invalid)
    return urllib.parse.urlunsplit(("https", parsed.netloc, "/" + key, "", ""))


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
    if not save_push_url(push_url):
        print("Keychain write verification failed.", file=sys.stderr)
        return 1
    print("Bark push URL saved in macOS Keychain.")
    return 0


def save_push_url(push_url: str) -> bool:
    # security's interactive mode reads the command from a pipe. Passing the data
    # as hex keeps it out of argv and prevents the value from changing the command.
    encoded = normalize_push_url(push_url).encode("utf-8").hex()
    command = (f"add-generic-password -U -a {KEYCHAIN_ACCOUNT} -s {KEYCHAIN_SERVICE} "
               f"-X {encoded}\n")
    try:
        result = subprocess.run(["/usr/bin/security", "-i"], input=command,
                                text=True, capture_output=True, timeout=45)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and get_push_url() == push_url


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


def as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def read_object(path: Path) -> dict:
    try:
        return as_dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, RecursionError):
        return {}


def update_preference(path: Path, changes: dict) -> None:
    """Preserve unrelated keys and refuse to overwrite damaged preferences."""
    current = json.loads(path.read_text("utf-8")) if path.exists() else {}
    if not isinstance(current, dict):
        raise ValueError("原设置文件格式无效，未修改。")
    current.update(changes)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as handle:
        json.dump(current, handle, ensure_ascii=False, indent=2)
    os.replace(handle.name, path)


def display_name(value: Any) -> str:
    """Use only the named project field. Never stringify arbitrary metadata."""
    if not isinstance(value, str):
        return ""
    text = clean_text(value, 80)
    if text.startswith(("/", "~/", "file:", "\\")) or re.match(r"^[a-zA-Z]:[\\/]", text):
        return ""
    return re.sub(r"[\x00-\x1f\x7f\ud800-\udfff]", "", text).strip()


def local_path(value: Any) -> Optional[Path]:
    if not isinstance(value, str) or not value.startswith("/") or "\0" in value:
        return None
    return Path(unicodedata.normalize("NFC", os.path.normpath(value)))


def project_by_root(cwd: Any, *sources: list) -> Optional[str]:
    """Use the deepest matching component boundary. Never guess between two labels."""
    directory = local_path(cwd)
    if directory is None:
        return None
    parents = {directory, *directory.parents}
    matches = {}
    for position, roots in enumerate(sources):
        for path, name in roots:
            root = local_path(path)
            if root in parents and root.parent != root:
                rank = (len(root.parts), -position)
                matches.setdefault(rank, set()).add(display_name(name) or "Codex")
    if not matches:
        return None
    names = matches[max(matches)]
    return next(iter(names)) if len(names) == 1 else "Codex"


def desktop_roots(state: dict) -> list:
    roots = []
    writable = as_dict(state.get("project-writable-roots"))
    for project_id, project in as_dict(state.get("local-projects")).items():
        name = as_dict(project).get("name")
        for paths in (as_dict(project).get("rootPaths"), writable.get(project_id)):
            if not isinstance(paths, list):
                continue
            for entry in paths:
                if isinstance(entry, dict):
                    if entry.get("kind", "local") != "local":
                        continue
                    entry = entry.get("path")
                roots.append((entry, name))
    return roots


def database_projects(thread_id: str, state: dict) -> Tuple[Optional[str], list]:
    """Read only assignment and root metadata from a live, possibly WAL-backed DB."""
    home = Path(os.environ.get("CODEX_SQLITE_HOME") or CODEX_HOME).expanduser()
    database = home / "state_5.sqlite"
    try:
        uri = database.absolute().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.10)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            if thread_id:
                row = db.execute(
                    "SELECT p.id, p.name FROM threads t JOIN projects p ON t.project_id=p.id "
                    "WHERE t.id=?", (thread_id,),
                ).fetchone()
                if row:
                    server_id, name = row
                    # A migrated desktop may retain its own ID and a newer sidebar label.
                    hosts = as_dict(state.get("app-server-project-id-by-legacy-project-id-by-host"))
                    mapping = as_dict(hosts.get(f"local:{CODEX_HOME.resolve()}"))
                    projects = as_dict(state.get("local-projects"))
                    labels = {display_name(as_dict(projects[key]).get("name"))
                              for key, value in mapping.items() if value == server_id and key in projects}
                    if labels:
                        return (next(iter(labels)) if len(labels) == 1 else None) or "Codex", []
                    return display_name(name) or "Codex", []
            rows = db.execute(
                "SELECT r.path, p.name FROM project_roots r JOIN projects p ON r.project_id=p.id"
            ).fetchall()
            return None, rows
    except (sqlite3.Error, OSError, ValueError):
        return None, []


def task_name(payload: Dict[str, Any]) -> str:
    """Resolve the current sidebar label without using a chat title or directory basename."""
    thread_id = event_thread_id(payload)
    state = read_object(CODEX_HOME / ".codex-global-state.json")
    # Only the top-level active account is in scope, never saved inactive accounts.
    projectless = state.get("projectless-thread-ids")
    if isinstance(projectless, list) and thread_id in projectless:
        return "Codex"
    host = as_dict(state.get("thread-project-membership-host-ids")).get(thread_id)
    if host and host not in ("local", f"local:{CODEX_HOME.resolve()}"):
        return "Codex"
    assignments = as_dict(state.get("thread-project-assignments"))
    if thread_id and thread_id in assignments:
        assignment = assignments[thread_id]
        if isinstance(assignment, str):
            assignment = {"projectId": assignment}
        project_id = as_dict(assignment).get("projectId")
        if not isinstance(project_id, str) or not project_id or assignment.get("projectKind", "local") != "local":
            return "Codex"
        project = as_dict(state.get("local-projects")).get(project_id)
        if project is not None:
            return display_name(as_dict(project).get("name")) or "Codex"
        # An unresolved explicit assignment must not silently switch to a different folder.
        return database_projects(thread_id, state)[0] or "Codex"

    assigned, db_roots = database_projects(thread_id, state)
    if assigned:
        return assigned
    hint = as_dict(state.get("thread-workspace-root-hints")).get(thread_id)
    current = desktop_roots(state)
    legacy = list(as_dict(state.get("electron-workspace-root-labels")).items())
    for directory in (hint, payload.get("cwd")):
        match = project_by_root(directory, current, legacy, db_roots)
        if match:
            return match
    # Optional, user-supplied labels for projects whose names are only visible on the web.
    fallback = list(read_object(FALLBACK_NAMES_FILE).items())
    return project_by_root(payload.get("cwd"), fallback) or "Codex"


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
    return str(payload.get("session_id") or payload.get("thread-id") or payload.get("thread_id") or "")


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
    return desktop_reviewer(event_thread_id(payload)) == MANUAL_REVIEWER


def icon_url() -> str:
    # An old phone's cached LAN URL is normally unreachable on a replacement phone.
    # Only reuse the LAN cache after an explicit opt-in on this version.
    data = read_object(SETTINGS_FILE)
    if data.get("icon_source") == "lan" and isinstance(data.get("icon_url"), str):
        return data["icon_url"] or CODEX_ICON_URL
    return CODEX_ICON_URL


def active_icon_file() -> Path:
    return ICON_FILE if ICON_FILE.is_file() else LEGACY_ICON_FILE


def event_key(prefix: str, payload: Dict[str, Any]) -> str:
    identity = {
        "session": event_thread_id(payload),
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


def send_bark(body: str, urgent: bool, title: str = "Codex", *, icon: str = "",
              push_url: Optional[str] = None) -> bool:
    # The first-run probe must reach the proposed phone before touching Keychain.
    setup_test = push_url is not None
    if not setup_test:
        push_url = get_push_url()
    if not push_url:
        return False
    fields = {
        "title": title,
        "body": body,
        "icon": icon or icon_url(),
        "group": "Codex",
        "sound": "healthnotification" if urgent else "paymentsuccess",
        "level": "timeSensitive" if urgent else "active",
        "isArchive": "1",
        "url": CHATGPT_URL,
    }
    request = urllib.request.Request(
        push_url,
        data=urllib.parse.urlencode(fields).encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=12 if setup_test else 3) as response:
            raw = response.read(4096)
            if not 200 <= response.status < 300:
                return False
    except (OSError, urllib.error.URLError):
        return False
    try:
        decoded = json.loads(raw.decode("utf-8"))
        return isinstance(decoded, dict) and decoded.get("code") in (200, "200")
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
        return False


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
    body = "💬 等待回复" if waiting else "✅ 已完成"
    if not send_bark(body, waiting, title=task):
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
    if not send_bark("⚠️ 需要批准", True, title=task_name(payload)):
        update_claim(key, remove=True)


def handle_input_request(raw_payload: str) -> None:
    try:
        payload = json.loads(raw_payload)
    except (json.JSONDecodeError, TypeError):
        return
    tool = payload.get("tool_name")
    if tool not in ("request_user_input", "request_user_input_async"):
        return
    if payload.get("agent_id") or payload.get("agent_type") or payload.get("review_only"):
        return
    if not is_user_thread(event_thread_id(payload)):
        return
    key = event_key("input", payload)
    if not update_claim(key):
        return
    body = "💬 有新问题" if tool == "request_user_input_async" else "💬 等待回复"
    if not send_bark(body, True, title=task_name(payload)):
        update_claim(key, remove=True)


def bonjour_name() -> str:
    try:
        name = subprocess.check_output(
            ["/usr/sbin/scutil", "--get", "LocalHostName"],
            text=True, timeout=2, stderr=subprocess.DEVNULL,
        ).strip()
        if re.fullmatch(r"[A-Za-z0-9-]+", name):
            return name
    except (OSError, subprocess.SubprocessError):
        pass
    return socket.gethostname().split(".")[0]


def serve_icon(cache: bool = False) -> int:
    icon_file = active_icon_file()
    if icon_file.is_symlink() or not icon_file.is_file():
        print(f"Missing icon: {ICON_FILE}", file=sys.stderr)
        return 1
    data = icon_file.read_bytes()

    class IconHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, _format: str, *args: object) -> None:
            pass

        def do_GET(self) -> None:
            if urllib.parse.urlsplit(self.path).path != "/codex-icon.png":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with http.server.ThreadingHTTPServer(("0.0.0.0", ICON_PORT), IconHandler) as server:
        if not cache:
            print(f"Temporary icon server on port {ICON_PORT}. Press Control-C to stop.")
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            return 0
        hostname = bonjour_name()
        address = f"http://{hostname}.local:{server.server_port}/codex-icon.png"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            if not send_bark("局域网图标测试", False, icon=address):
                print("请求失败，已保留原设置。")
                return 1
            if input("请查看新通知。看到 Codex 图标后输入 y 并回车，直接回车取消。").strip().lower() != "y":
                return 0
        finally:
            server.shutdown()
    update_preference(SETTINGS_FILE, {"icon_source": "lan", "icon_url": address})
    print("后续通知使用这台手机已缓存的图标。")
    return 0


def test_notification(kind: str) -> int:
    examples = {
        "complete": ("✅ 已完成（测试）", False),
        "approval": ("⚠️ 需要批准（测试）", True),
        "input": ("💬 等待回复（测试）", True),
        "project": ("✅ Codex 图标与项目名测试", False),
    }
    body, urgent = examples[kind]
    title = task_name({"cwd": os.getcwd()})
    if send_bark(body, urgent, title=title):
        print(f"Sent {kind} test notification.")
        return 0
    print("Send failed. Run setup again and check network access.", file=sys.stderr)
    return 1


def self_test() -> int:
    assert normalize_push_url("https://api.day.app/abc/example") == "https://api.day.app/abc"
    assert project_by_root("/demo/work", [("/demo", "My Project")]) == "My Project"
    assert project_by_root("/demo-private", [("/demo", "Project")]) is None
    assert CODEX_ICON_URL.startswith("https://") and CODEX_ICON_URL.endswith("/codex-icon.png")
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
        if mode == "cache-icon":
            return serve_icon(cache=True)
        if mode == "set-fallback":
            folder = Path.cwd()
            if folder == Path.home() or folder.parent == folder:
                print("请选择具体项目文件夹。")
                return 1
            print("侧栏没有提供项目名时，通知将使用你输入的名字。此操作不会重命名文件夹。")
            name = display_name(input("请输入备用名称，直接回车取消。"))
            if not name:
                return 0
            update_preference(FALLBACK_NAMES_FILE, {str(folder): name})
            print("备用名称已保存。将发送一条测试通知，已识别的桌面项目名仍优先。")
            return test_notification("project")
        if mode == "test-complete":
            return test_notification("complete")
        if mode == "test-approval":
            return test_notification("approval")
        if mode == "test-input":
            return test_notification("input")
        if mode == "test-project":
            return test_notification("project")
        if mode == "self-test":
            return self_test()
        if mode == "check":
            print("Bark secret:", "configured" if get_push_url() else "missing or invalid")
            print("Codex icon:", "HTTPS" if icon_url() == CODEX_ICON_URL else "LAN cache")
            print("Project label for this directory:", task_name({"cwd": os.getcwd()}))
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
