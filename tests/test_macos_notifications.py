"""Delivery through the Mac event handlers with a fake Keychain and no public HTTP calls."""
import importlib.util
import json
import os
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest.mock import patch


PLUGIN = Path(__file__).resolve().parents[1] / "plugins/codex-bark-notifier"
THREAD = "22222222-2222-4333-8444-555555555555"


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        spec = importlib.util.spec_from_file_location("test_notifier", PLUGIN / "scripts/codex_bark.py")
        runtime = self.runtime = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, {"CODEX_HOME": tmp.name}, clear=True):
            spec.loader.exec_module(runtime)
        runtime.BASE_DIR.mkdir()
        runtime.SETTINGS_FILE.write_text('{"icon_url":"http://old.local:8765/codex-icon.png","other":1}')
        runtime.get_push_url = lambda: "https://example.invalid/fixture"
        (self.home / "sessions").mkdir()
        (self.home / "sessions" / f"test-{THREAD}.jsonl").write_text(json.dumps({
            "type": "session_meta", "payload": {"id": THREAD, "thread_source": "user"}
        }))
        (self.home / ".codex-global-state.json").write_text(json.dumps({
            "thread-project-assignments": {THREAD: {"projectId": "local", "projectKind": "local"}},
            "local-projects": {"local": {"name": "HRI 研究"}},
        }))

    def test_live_events_have_project_title_icon_and_status_only(self):
        runtime = self.runtime
        payload = {"session_id": THREAD, "turn_id": "1", "cwd": "/local/private-folder",
                   "tool_name": "request_user_input", "tool_use_id": "q-1",
                   "tool_input": {"question": "secret question"}}
        runtime.desktop_reviewer = lambda _: "user"
        with patch.object(urllib.request, "urlopen") as endpoint:
            response = endpoint.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = b'{"code":200}'
            runtime.handle_input_request(json.dumps(payload))
            runtime.handle_input_request(json.dumps(payload))
            runtime.handle_permission_request(json.dumps({**payload, "tool_name": "Bash"}))
            runtime.handle_notify(json.dumps({
                "type": "agent-turn-complete", "thread-id": THREAD, "turn-id": "1",
                "cwd": payload["cwd"], "last-assistant-message": "private response",
            }))
            self.assertEqual(endpoint.call_count, 3)
            for call, status in zip(endpoint.call_args_list, ("💬 等待回复", "⚠️ 需要批准", "✅ 已完成")):
                form = urllib.parse.parse_qs(call.args[0].data.decode())
                self.assertEqual(form["title"], ["HRI 研究"])
                self.assertEqual(form["body"], [status])
                self.assertEqual(form["icon"], [runtime.CODEX_ICON_URL])
                self.assertEqual(form["url"], ["chatgpt://"])
                self.assertEqual(form["group"], ["Codex"])
                for text in ("secret question", "private-folder", "private response", THREAD):
                    self.assertNotIn(text, str(form))

    def test_local_cache_serves_only_the_icon_and_preserves_settings(self):
        runtime = self.runtime
        data = (PLUGIN / "assets/codex-icon.png").read_bytes()
        runtime.ICON_FILE.write_bytes(data)
        runtime.ICON_PORT = 0
        runtime.bonjour_name = lambda: "test-mac"
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def fake_push(body, urgent, icon):
            url = icon.replace("test-mac.local", "127.0.0.1")
            with client.open(url, timeout=2) as response:
                self.assertEqual(response.read(), data)
            with self.assertRaises(urllib.error.HTTPError) as error:
                client.open(url.replace("codex-icon.png", "settings.json"), timeout=2)
            self.assertEqual(error.exception.code, 404)
            return True

        runtime.send_bark = fake_push
        before = runtime.SETTINGS_FILE.read_bytes()
        with patch("builtins.input", return_value=""):
            self.assertEqual(runtime.serve_icon(cache=True), 0)
        self.assertEqual(before, runtime.SETTINGS_FILE.read_bytes())
        with patch("builtins.input", return_value="y"):
            self.assertEqual(runtime.serve_icon(cache=True), 0)
        self.assertTrue(runtime.icon_url().startswith("http://test-mac.local:"))
        self.assertEqual(runtime.read_object(runtime.SETTINGS_FILE)["other"], 1)


if __name__ == "__main__":
    unittest.main()
