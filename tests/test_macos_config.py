"""Exercise the installer config editor with both Python 3.9 and 3.11+ paths."""
import importlib.util
import json
import unittest
from pathlib import Path
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "plugins/codex-bark-notifier/scripts/mac_config.py"
SPEC = importlib.util.spec_from_file_location("mac_config", PATH)
editor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(editor)
COMMAND = ["/usr/bin/python3", '/测试/Project A "B"/codex_bark.py', "notify"]


class ConfigTests(unittest.TestCase):
    def check(self, original, previous=None):
        result, old = editor.prepare_config(original, COMMAND)
        self.assertEqual(old, previous)
        self.assertIn(json.dumps(COMMAND, ensure_ascii=False), result)
        self.assertEqual(editor.prepare_config(result, COMMAND), (result, None))
        with patch.object(editor, "tomllib", None):
            self.assertEqual(editor.prepare_config(original, COMMAND), (result, previous))
            self.assertEqual(editor.prepare_config(result, COMMAND), (result, None))
        return result

    def test_fresh_and_empty_config(self):
        for source in ("", "# header", "notify = []", "[features] # comment"):
            result = self.check(source)
            self.assertEqual(result.count("[features]"), 1)
            self.assertEqual(result.count("hooks = true"), 1)

    def test_multiline_external_command_and_comments(self):
        original = """# intro
notify = [
  'elsewhere', # keep this
  "the # key", # also this
  '文件夹 path',
] # last comment
model = "abc#foo"
[features]  # keep section
  hooks  =  false    # toggle
  other = true
"""
        result = self.check(original, ["elsewhere", "the # key", "文件夹 path"])
        self.assertTrue(result.startswith("# intro\n# keep this\n# also this\nnotify = ["))
        self.assertIn('] # last comment\nmodel = "abc#foo"', result)
        self.assertIn("[features]  # keep section\n  hooks  =  true    # toggle\n  other = true", result)

    def test_nested_tables_do_not_modify_local_keys(self):
        nested = """[projects."/文档/项目 # 1"]
notify = ["nested"]
hooks = false
[[profiles.commands]]
args = [
  "[features]", "not a hook", "notify = []", # decoys
]
"""
        self.assertIn(nested, self.check(nested))

    def test_preserve_permissions_and_newline_style(self):
        original = 'approval_policy = "on-request"\r\n[features] # x\r\nother = true\r\n[last]\r\nenabled = false'
        result = self.check(original)
        self.assertTrue(result.endswith(original.replace("other = true", "hooks = true\r\nother = true")))
        self.assertNotIn("\n", result.replace("\r\n", ""))

    def test_existing_notifier_does_not_forward_to_itself(self):
        self.check("notify = ['python3','/old/codex_bark.py','notify']")
        self.check('notify = ["bash", "-c", "python3 /path/codex_bark.py notify"]')

    def test_quoted_keys_and_empty_arg(self):
        self.check('"notify" = ["old", ""]\n[ "features" ]\n\'hooks\' = false', ["old", ""])

    def test_aborts_safely(self):
        for source in (
            'notify = "invalid"', 'notify = ["unclosed"', "notify = [7]",
            'notify = ["a" "b"]', "notify = []\nnotify = []", "features = { x = true }",
            "features.hooks = false", "[features]\nhooks = 1", "[features]\n[features]",
            'instructions = """test\nnotify = ["decoy"]\n"""', "[features.hooks]", "[notify]",
        ):
            for parser in (editor.tomllib, None):
                with self.subTest(source=source), patch.object(editor, "tomllib", parser):
                    with self.assertRaises(ValueError) as err:
                        editor.prepare_config('model = "private_value"\n' + source, COMMAND)
                    self.assertNotIn("private_value", str(err.exception))


if __name__ == "__main__":
    unittest.main()
