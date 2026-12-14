"""Verify the downloaded Mac package and all local pieces of the first run."""
import importlib.util
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/codex-bark-notifier"
SCRIPTS = PLUGIN / "scripts"
ARCHIVE = ROOT / "downloads/Codex-Bark-Mac.zip"
FAKE_KEY = "xY" * 11
FAKE_URL = "https://api.day.app/" + FAKE_KEY


def load(file):
    spec = importlib.util.spec_from_file_location("installer_test", file)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


class MacBootstrap(unittest.TestCase):
    def test_clipboard_input(self):
        runtime = load(SCRIPTS / "codex_bark.py")
        for value in [FAKE_KEY, FAKE_URL + "/", "  " + FAKE_URL, FAKE_URL + "/title/body?group=work"]:
            self.assertEqual(runtime.normalize_push_url(value), FAKE_URL)
        for value in ["", "https://api.day.app/", "https://api.day.app/push", "http://example.invalid/abc",
                      "curl -X GET " + FAKE_URL, "sk-" + FAKE_KEY, "https://user@host.example/secret",
                      "https://a.invalid:bad/value", "https://host.invalid/<key>"]:
            with self.assertRaises(ValueError) as err:
                runtime.normalize_push_url(value)
            self.assertNotIn(FAKE_KEY, str(err.exception))

    def test_keychain_private_input(self):
        runtime = load(SCRIPTS / "codex_bark.py")
        with patch.object(subprocess, "run") as run, patch.object(runtime, "get_push_url", return_value=FAKE_URL):
            run.return_value.returncode = 0
            self.assertTrue(runtime.save_push_url(FAKE_URL))
            self.assertEqual(run.call_args.args[0], ["/usr/bin/security", "-i"])
            self.assertIn(FAKE_URL.encode().hex(), run.call_args.kwargs["input"])
            self.assertNotIn(FAKE_KEY, str(run.call_args.args))

    def test_probe_requires_positive_ack(self):
        runtime = load(SCRIPTS / "codex_bark.py")
        with patch("urllib.request.urlopen") as endpoint:
            response = endpoint.return_value.__enter__.return_value
            for http, data in [(200, b"{}"), (200, b"[]"), (200, b"html"), (503, b'{"code":200}'),
                               (200, b'{"code":400}'), (200, b'{"code":200}')]:
                response.status, response.read.return_value = http, data
                ok = runtime.send_bark("Test", False, icon=runtime.CODEX_ICON_URL, push_url=FAKE_URL)
                self.assertEqual(ok, http == 200 and data == b'{"code":200}')

    def test_archive_matches_sources_and_one_launcher(self):
        with zipfile.ZipFile(ARCHIVE) as z:
            self.assertIsNone(z.testzip())
            names = z.namelist()
            self.assertEqual(len(names), len(set(names)))
            items = [Path(path) for path in names]
            launchers = [p.name for p in items if len(p.parts) == 2 and p.suffix == ".command"]
            self.assertEqual(launchers, ["install-macos.command"])
            for member in items:
                self.assertEqual(member.parts[0], "Codex-Bark-Mac")
                self.assertNotIn("..", member.parts)
                source = ROOT.joinpath(*member.parts[1:])
                self.assertTrue(source.is_file())
                self.assertEqual(z.read(member.as_posix()), source.read_bytes())
                if source.suffix == ".command":
                    self.assertTrue(z.getinfo(member.as_posix()).external_attr >> 16 & 0o111)
                    if sys.platform == "darwin":
                        subprocess.run(["/bin/zsh", "-n", str(source)], check=True)
            for filename in ("setup-macos.py", "codex_bark.py", "mac_config.py"):
                self.assertIn("Codex-Bark-Mac/" + (SCRIPTS / filename).relative_to(ROOT).as_posix(), names)

    def test_extracted_first_run_without_codex_config(self):
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(ARCHIVE) as z:
            z.extractall(tmp)
            home = Path(tmp) / "Test Mac" / ".codex"
            pkg = Path(tmp) / "Codex-Bark-Mac"
            installer = pkg / SCRIPTS.relative_to(ROOT) / "setup-macos.py"
            with patch.dict(os.environ, {"CODEX_HOME": str(home)}), patch.dict(sys.modules):
                sys.modules.pop("codex_bark", None)
                sys.modules.pop("mac_config", None)
                setup = load(installer)
                # macOS may expose the same temporary directory under /var and /private/var.
                self.assertTrue(Path(setup.notifier.__file__).samefile(installer.with_name("codex_bark.py")))
                self.assertTrue(Path(sys.modules["mac_config"].__file__).samefile(installer.with_name("mac_config.py")))
                with patch.object(setup, "dialog", side_effect=[FAKE_KEY, "收到并安装", None]), \
                        patch("urllib.request.urlopen") as http, \
                        patch.object(setup.notifier, "save_push_url", return_value=True):
                    resp = http.return_value.__enter__.return_value
                    resp.status, resp.read.return_value = 200, b'{"code":200}'
                    self.assertEqual(setup.install(home), 0)
                    self.assertEqual(http.call_count, 1)
                    request = http.call_args.args[0]
                    self.assertEqual(request.full_url, FAKE_URL)
                    self.assertEqual(urllib.parse.parse_qs(request.data.decode())["title"], ["Codex · 连接测试"])
            runtime = home / "notifications/codex_bark.py"
            config = (home / "config.toml").read_text(encoding="utf-8")
            self.assertIn(json.dumps([setup.PYTHON, str(runtime), "notify"], ensure_ascii=False), config)
            hooks = json.loads((home / "hooks.json").read_bytes())["hooks"]
            for name, mode in (("PreToolUse", "input-request"), ("PermissionRequest", "permission-request")):
                argv = shlex.split(hooks[name][0]["hooks"][0]["command"])
                self.assertEqual(argv, [setup.PYTHON, str(runtime), mode])
            subprocess.run([sys.executable, str(runtime), "self-test"], check=True, capture_output=True)
            for p in home.rglob("*"):
                if p.is_file():
                    self.assertNotIn(FAKE_KEY.encode(), p.read_bytes())

    @unittest.skipUnless(sys.platform == "darwin", "AppleScript requires macOS")
    def test_native_dialog_syntax(self):
        setup = load(SCRIPTS / "setup-macos.py")
        with tempfile.TemporaryDirectory() as tmp:
            for index, script in enumerate([setup.ADDRESS_SCRIPT, setup.CONFIRM_SCRIPT, setup.FINISH_SCRIPT]):
                subprocess.run(["/usr/bin/osacompile", "-o", str(Path(tmp) / f"dialog{index}.scpt"),
                                "-e", script], check=True, timeout=30)

    @unittest.skipUnless(sys.platform == "darwin" and os.getenv("GITHUB_ACTIONS") == "true",
                         "Temporary test keychain runs on hosted Mac CI")
    def test_native_keychain_roundtrip_in_temporary_keychain(self):
        runtime = load(SCRIPTS / "codex_bark.py")
        security = "/usr/bin/security"
        real_run = subprocess.run
        with tempfile.TemporaryDirectory() as tmp:
            keychain = str(Path(tmp) / "isolated-test.keychain-db")
            password = os.urandom(16).hex()
            real_run([security, "create-keychain", "-p", password, keychain], check=True, timeout=15)
            try:
                real_run([security, "unlock-keychain", "-p", password, keychain], check=True, timeout=15)

                def run_isolated(args, **kwargs):
                    self.assertEqual(args[0], security)
                    if args[1] == "-i":
                        kwargs["input"] = kwargs["input"].rstrip() + ' "' + keychain + '"\n'
                    else:
                        self.assertEqual(args[1], "find-generic-password")
                        args = args + [keychain]
                    return real_run(args, **kwargs)

                with patch.object(subprocess, "run", side_effect=run_isolated):
                    for token in ("A", "B"):
                        address = "https://example.invalid/" + token * 22
                        self.assertTrue(runtime.save_push_url(address))
                        self.assertEqual(runtime.get_push_url(), address)
            finally:
                real_run([security, "delete-keychain", keychain], check=True, timeout=15)


if __name__ == "__main__":
    unittest.main()
