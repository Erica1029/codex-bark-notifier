#!/usr/bin/env python3
"""Offline project-name resolution tests for the macOS notification runtime."""
from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch


RUNTIME = Path(__file__).resolve().parents[1] / "plugins/codex-bark-notifier/scripts/codex_bark.py"
THREAD = "11111111-2222-4333-8444-555555555555"


class ProjectNameTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.root = str(self.home / "private-folder")
        self.state = self.home / ".codex-global-state.json"
        self.db = self.home / "state_5.sqlite"
        env = patch.dict(os.environ, {"HOME": str(self.home), "CODEX_HOME": str(self.home)}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.load_runtime()

    def load_runtime(self):
        spec = importlib.util.spec_from_file_location("codex_bark_projects", RUNTIME)
        self.runtime = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.runtime)
        self.runtime.CODEX_HOME = self.home

    def save(self, state):
        self.state.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")

    def name(self, cwd=None):
        return self.runtime.task_name({"thread-id": THREAD, "cwd": cwd or self.root})

    def assignment(self, name):
        return {
            "local-projects": {"a": {"id": "a", "name": name, "rootPaths": [self.root + "-original"]}},
            "thread-project-assignments": {THREAD: {"projectKind": "local", "projectId": "a"}},
        }

    def database(self, assigned=True):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.executescript("""
                CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT);
                CREATE TABLE threads (id TEXT PRIMARY KEY, project_id TEXT, title TEXT);
                CREATE TABLE project_roots (project_id TEXT, position INTEGER, path TEXT);
                INSERT INTO projects VALUES ('server-id', 'DB Project');
            """)
            conn.execute("INSERT INTO threads VALUES (?, ?, 'Private chat')",
                         (THREAD, "server-id" if assigned else None))
            conn.execute("INSERT INTO project_roots VALUES ('server-id', 0, ?)", (self.root,))

    def test_active_assignment_wins_over_cwd_and_tracks_renames(self):
        state = self.assignment("设计研究")
        state["local-projects"]["b"] = {"id": "b", "name": "Wrong", "rootPaths": [self.root]}
        self.save(state)
        self.assertEqual(self.name(), "设计研究")
        state["local-projects"]["a"]["name"] = "设计研究 II"
        self.save(state)
        self.assertEqual(self.name(), "设计研究 II")
        self.assertEqual(self.runtime.task_name({"session_id": THREAD}), "设计研究 II")

    def test_inactive_account_and_chat_title_are_not_project_names(self):
        self.save({"electron-account-renderer-state-v1": {"inactive": {"other": self.assignment("Other")}}})
        payload = {"thread-id": THREAD, "cwd": self.root, "title": "Private chat"}
        self.assertEqual(self.runtime.task_name(payload), "Codex")

    def test_deepest_root_and_path_component_boundaries(self):
        self.save({"local-projects": {
            "a": {"name": "Parent", "rootPaths": [self.root]},
            "b": {"name": "Child", "rootPaths": [self.root + "/sub"]},
        }})
        self.assertEqual(self.name(self.root + "/sub/docs"), "Child")
        self.assertEqual(self.name(self.root + "/submarine"), "Parent")
        self.assertEqual(self.name(self.root + "-copy"), "Codex")

    def test_ambiguous_roots_do_not_choose_by_insertion_order(self):
        self.save({"local-projects": {
            key: {"name": key, "rootPaths": [self.root]} for key in ("One", "Two")
        }})
        self.assertEqual(self.name(), "Codex")

    def test_legacy_hint_for_linked_worktree_and_direct_label(self):
        self.save({"electron-workspace-root-labels": {self.root: "Workspace"},
                   "thread-workspace-root-hints": {THREAD: self.root}})
        self.assertEqual(self.name(str(self.home / "worktrees/tmp")), "Workspace")
        self.assertEqual(self.runtime.task_name({"cwd": self.root}), "Workspace")

    def test_writable_roots(self):
        self.save({"local-projects": {"a": {"id": "a", "name": "Attached"}},
                   "project-writable-roots": {"a": [{"kind": "local", "path": self.root}]}})
        self.assertEqual(self.name(self.root + "/src"), "Attached")

    def test_projectless_thread_is_not_assigned_by_path(self):
        self.save({"projectless-thread-ids": [THREAD],
                   "electron-workspace-root-labels": {self.root: "Unrelated"}})
        self.assertEqual(self.name(), "Codex")

    def test_no_data_does_not_expose_folder_or_create_database(self):
        self.assertEqual(self.name(), "Codex")
        self.assertEqual(self.runtime.task_name({}), "Codex")
        self.assertFalse(self.db.exists())

    def test_malformed_state_is_private(self):
        for state in ([], {"local-projects": 7}, {"thread-project-assignments": {THREAD: []}},
                      self.assignment({"bad": 1}), self.assignment("  ")):
            with self.subTest(state=state):
                self.save(state)
                self.assertEqual(self.name(), "Codex")
        self.state.write_bytes(b"{")
        self.db.write_bytes(b"invalid")
        self.assertEqual(self.name(), "Codex")

    def test_sqlite_assignment_works_outside_root_without_writes(self):
        self.database()
        before = self.db.read_bytes()
        self.assertEqual(self.name(self.root + "-other"), "DB Project")
        self.assertEqual(self.db.read_bytes(), before)

    def test_sqlite_root_if_assignment_is_null(self):
        self.database(assigned=False)
        self.assertEqual(self.name(self.root + "/src"), "DB Project")
        self.assertEqual(self.name(self.root + "-copy"), "Codex")

    def test_sqlite_home_override(self):
        self.db = self.home / "alternate" / "state_5.sqlite"
        self.db.parent.mkdir()
        self.database()
        with patch.dict(os.environ, {"CODEX_SQLITE_HOME": str(self.db.parent)}):
            self.load_runtime()
            self.assertEqual(self.name(), "DB Project")
        self.assertFalse((self.home / "state_5.sqlite").exists())

    def test_active_desktop_assignment_overrides_database(self):
        self.database()
        self.save(self.assignment("Sidebar"))
        self.assertEqual(self.name(), "Sidebar")

    def test_sanitizes_display_names(self):
        self.save(self.assignment("Lab\n  token=fixture https://example.invalid/private"))
        label = self.name()
        self.assertTrue(label.startswith("Lab"))
        for fragment in ("fixture", "example.invalid", "\n"):
            self.assertNotIn(fragment, label)

    def test_new_label_after_app_server_migration(self):
        self.database()
        self.save({
            "local-projects": {"legacy-id": {"name": "Current label"}},
            "app-server-project-id-by-legacy-project-id-by-host": {
                f"local:{self.home.resolve()}": {"legacy-id": "server-id"},
                "remote": {"wrong": "server-id"},
            },
        })
        self.assertEqual(self.name(), "Current label")

    def test_local_fallback_never_overrides_the_live_sidebar(self):
        names = self.runtime.FALLBACK_NAMES_FILE
        names.parent.mkdir()
        self.runtime.update_preference(names, {self.root: "备用名"})
        self.assertEqual(self.name(self.root + "/src"), "备用名")
        self.assertEqual(self.name(self.root + "-copy"), "Codex")
        self.save(self.assignment("真实侧栏名"))
        self.assertEqual(self.name(), "真实侧栏名")
        self.assertEqual(names.stat().st_mode & 0o077, 0)

    def test_path_like_display_label_and_wrong_host_are_suppressed(self):
        for title in (self.root, "file:///Users/example", "~/Documents/private"):
            self.save(self.assignment(title))
            self.assertEqual(self.name(), "Codex")
        self.save({**self.assignment("Wrong"), "thread-project-membership-host-ids": {THREAD: "remote"}})
        self.assertEqual(self.name(), "Codex")

    def test_broken_settings_survive_optional_edits(self):
        prefs = self.runtime.SETTINGS_FILE
        prefs.parent.mkdir()
        prefs.write_bytes(b"{bad")
        with self.assertRaises(ValueError):
            self.runtime.update_preference(prefs, {"icon_source": "lan"})
        self.assertEqual(prefs.read_bytes(), b"{bad")
        self.assertEqual(self.runtime.icon_url(), self.runtime.CODEX_ICON_URL)


if __name__ == "__main__":
    unittest.main()
