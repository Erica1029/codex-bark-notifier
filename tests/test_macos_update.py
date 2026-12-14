#!/usr/bin/env python3
"""Offline integration checks using only temporary installations and a fake runtime."""

import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "plugins" / "codex-bark-notifier" / "scripts" / "update-macos.py"
SPEC = importlib.util.spec_from_file_location("update_macos", PATH)
UPDATER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UPDATER)
OLD = b"# codex-bark-notifier\ndef send_bark(): pass\ndef handle_notify(): pass\n"
NEW = OLD + b"""
import os, sys
from pathlib import Path
with Path(os.environ["CODEX_HOME"], "calls").open("a") as log:
    print(sys.argv[1], Path.cwd(), file=log)
print("private-output")
sys.exit(1 if sys.argv[1] == os.environ.get("FAIL_MODE") else 0)
"""


class UpdateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.home = base / "自定义 home"
        self.target = self.home / "notifications" / "codex_bark.py"
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(OLD)
        self.icon = self.target.with_name("codex-icon.png")
        self.calls = self.home / "calls"
        self.backups = self.home / "backups" / "codex-bark-notifier-runtime"
        plugin = base / "fake plugin"
        (plugin / "scripts").mkdir(parents=True)
        (plugin / "scripts" / self.target.name).write_bytes(NEW)
        (plugin / "assets").mkdir()
        (plugin / "assets" / self.icon.name).write_bytes(b"sample icon")
        for context in (
            patch.object(UPDATER, "PLUGIN", plugin),
            patch.object(sys, "platform", "darwin"),
            patch.dict(os.environ, CODEX_HOME=str(self.home), FAIL_MODE=""),
        ):
            context.start()
            self.addCleanup(context.stop)

    def run_update(self, expected):
        output = io.StringIO()
        with redirect_stdout(output):
            result = UPDATER.main()
        self.assertEqual(result, expected, output.getvalue())
        self.assertNotIn("private-output", output.getvalue())
        self.assertFalse(list(self.target.parent.glob(".bark-update-*")))
        return output.getvalue()

    def test_success_preserves_settings_and_tests_in_caller_directory(self):
        protected = [self.home / name for name in (
            "config.toml", "hooks.json", "notifications/settings.json",
            "notifications/previous-notify.json", "notifications/state.json",
        )]
        for path in protected:
            path.write_bytes(b"untouched")
        self.run_update(0)
        self.assertEqual(self.calls.read_text().splitlines(),
                         [f"self-test {Path.cwd()}", f"test-project {Path.cwd()}"])
        self.assertEqual(self.target.read_bytes(), NEW)
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o700)
        self.assertEqual(self.icon.read_bytes(), b"sample icon")
        self.assertEqual([p.read_bytes() for p in self.backups.glob("*/codex_bark.py")], [OLD])
        for path in protected:
            self.assertEqual(path.read_bytes(), b"untouched")

    def test_older_install_gets_question_hook_diagnostic(self):
        self.assertIn("未找到交互提问提醒", self.run_update(0))
        hooks = self.home / "hooks.json"
        hooks.write_text('{"hooks":{"PreToolUse":[{"hooks":[{"command":"codex_bark.py input-request"}]}]}}')
        before = hooks.read_bytes()
        self.assertNotIn("未找到交互提问提醒", self.run_update(0))
        self.assertEqual(hooks.read_bytes(), before)

    def test_self_test_failure_preserves_live_file(self):
        os.environ["FAIL_MODE"] = "self-test"
        inode = self.target.stat().st_ino
        self.run_update(1)
        self.assertEqual(self.calls.read_text().splitlines(), [f"self-test {Path.cwd()}"])
        self.assertEqual(self.target.stat().st_ino, inode)
        self.assertEqual(self.target.read_bytes(), OLD)
        self.assertFalse(self.icon.exists())

    def test_unconfirmed_push_does_not_roll_back_or_replace_custom_icon(self):
        self.icon.write_bytes(b"custom")
        os.environ["FAIL_MODE"] = "test-project"
        output = self.run_update(1)
        self.assertIn(" configure", output)
        self.assertIn(" test-project", output)
        self.assertEqual(self.target.read_bytes(), NEW)
        self.assertEqual(self.icon.read_bytes(), b"custom")

    def test_missing_unrelated_or_symlinked_target_requires_install(self):
        self.target.unlink()
        self.assertIn("install-macos.command", self.run_update(1))
        self.target.write_bytes(b"unrelated")
        self.assertIn("install-macos.command", self.run_update(1))
        self.assertEqual(self.target.read_bytes(), b"unrelated")
        self.target.unlink()
        source = self.home / "original.py"
        source.write_bytes(OLD)
        self.target.symlink_to(source)
        self.assertIn("install-macos.command", self.run_update(1))
        self.assertTrue(self.target.is_symlink())
        self.assertFalse(self.backups.exists())
        self.assertFalse(self.calls.exists())

    def test_self_test_timeout_does_not_modify_runtime(self):
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("test", 20)):
            self.run_update(1)
        self.assertEqual(self.target.read_bytes(), OLD)
        self.assertFalse(self.icon.exists())


if __name__ == "__main__":
    unittest.main()
