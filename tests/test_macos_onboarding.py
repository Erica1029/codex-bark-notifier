"""Offline first-run tests for the macOS installer."""
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "plugins/codex-bark-notifier/scripts/setup-macos.py"
URL = "https://api.day.app/" + "X" * 22
SECOND = "https://api.day.app/" + "Y" * 22
POLICY = 'approval_policy = "on-request"\napprovals_reviewer = "auto_review"\nsandbox_mode = "workspace-write"\n'
EXISTING = {"matcher": "^Bash$", "hooks": [{"type": "command", "command": "old-command"}]}


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        base = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.home = base / "临时 Codex"
        self.home.mkdir()
        self.files = self.home / "notifications"
        self.config = self.home / "config.toml"
        self.hooks = self.home / "hooks.json"
        self.config.write_text(POLICY + 'notify = ["old", "arg"]\n[features]\nhooks = false\n')
        self.hooks.write_text(json.dumps({"hooks": {"PreToolUse": [EXISTING]}}))
        stack.enter_context(patch.dict(os.environ, {"HOME": str(base), "CODEX_HOME": str(self.home)}, clear=True))
        stack.enter_context(patch("urllib.request.urlopen", side_effect=AssertionError("Unexpected HTTP")))
        spec = importlib.util.spec_from_file_location("setup_onboarding", SCRIPT)
        setup = self.setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(setup)
        self.ask = stack.enter_context(patch.object(setup, "ask_address", side_effect=[URL, None]))
        self.confirm = stack.enter_context(patch.object(setup, "confirm_delivery", return_value="install"))
        self.finish = stack.enter_context(patch.object(setup, "finish", create=True))
        self.send = stack.enter_context(patch.object(setup.notifier, "send_bark", return_value=True))
        self.saved = None
        self.save = stack.enter_context(patch.object(setup.notifier, "save_push_url", side_effect=self.store))
        stack.enter_context(patch.object(setup.notifier, "get_push_url", side_effect=lambda: self.saved))

    def store(self, url):
        self.saved = url
        return True

    def snapshot(self):
        return {p.relative_to(self.home): p.read_bytes() for p in self.home.rglob("*")
                if p.is_file() and "backups" not in p.relative_to(self.home).parts}

    def install(self, expected, allow_error=False):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            try:
                result = self.setup.install(self.home)
            except (OSError, RuntimeError, ValueError) as exc:
                if not allow_error:
                    raise
                result = 1
                print(exc)
        self.assertEqual(result, expected)
        for key in ("X" * 22, "Y" * 22):
            self.assertNotIn(key, output.getvalue() + str(self.finish.call_args_list))
            for path in self.home.rglob("*"):
                if path.is_file():
                    self.assertFalse(key.encode() in path.read_bytes(), str(path))

    def test_cancel_before_network(self):
        before = self.snapshot()
        self.ask.side_effect = [None]
        self.install(1)
        self.send.assert_not_called()
        self.save.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_failed_delivery_leaves_original_files(self):
        before = self.snapshot()
        self.send.return_value = False
        self.install(1, allow_error=True)
        self.send.assert_called_once()
        self.confirm.assert_not_called()
        self.save.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_retry_then_cancel_keeps_prior_device(self):
        self.saved = SECOND
        before = self.snapshot()
        self.ask.side_effect = [URL, SECOND, None]
        self.confirm.side_effect = ["retry", "cancel"]
        self.install(1)
        self.assertEqual([call.kwargs["push_url"] for call in self.send.call_args_list], [URL, SECOND])
        self.save.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_keychain_failure_restores_previous_installation(self):
        self.files.mkdir()
        for name in ("codex_bark.py", "codex-icon.png", "previous-notify.json"):
            (self.files / name).write_bytes(b"original")
        before = self.snapshot()
        self.save.side_effect = None
        self.save.return_value = False
        self.install(1, allow_error=True)
        self.save.assert_called_with(URL)
        self.assertEqual(self.snapshot(), before)

    def test_confirmed_install_preserves_commands_permissions_and_other_hooks(self):
        self.ask.side_effect = [URL, URL, None]
        self.confirm.side_effect = ["install", "install"]
        self.install(0)
        self.assertEqual(self.saved, URL)
        self.assertEqual(self.send.call_args.kwargs["push_url"], URL)
        self.assertEqual(json.loads((self.files / "previous-notify.json").read_text()), ["old", "arg"])
        installed = self.snapshot()
        self.install(0)
        self.assertEqual(self.snapshot(), installed)
        self.assertIn(POLICY, self.config.read_text())
        self.assertEqual(self.config.read_text().count("codex_bark.py"), 1)
        hooks = json.loads(self.hooks.read_text())["hooks"]
        self.assertIn(EXISTING, hooks["PreToolUse"])
        self.assertEqual(json.dumps(hooks["PreToolUse"]).count("input-request"), 1)
        self.assertEqual(json.dumps(hooks["PermissionRequest"]).count("permission-request"), 1)


if __name__ == "__main__":
    unittest.main()
