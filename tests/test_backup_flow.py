from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backup_system.engine import BackupEngine
from backup_system.repository import Repository


class BackupFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.repo_path = self.root / "repo"
        self.restore_path = self.root / "restore"
        self.source.mkdir()
        (self.source / "nested").mkdir()
        (self.source / "a.txt").write_text("alpha\n", encoding="utf-8")
        (self.source / "nested" / "b.txt").write_text("beta\n", encoding="utf-8")

        self.repo = Repository(self.repo_path)
        self.repo.initialize()
        self.engine = BackupEngine(self.repo)

    def tearDown(self):
        self.temp.cleanup()

    def test_backup_and_restore(self):
        result = self.engine.backup(self.source, name="first")
        self.assertEqual(result.scanned_files, 2)
        self.assertEqual(result.new_objects, 2)

        restored = self.engine.restore(result.snapshot_id, self.restore_path)
        self.assertEqual(restored, 2)
        self.assertEqual((self.restore_path / "a.txt").read_text(encoding="utf-8"), "alpha\n")
        self.assertEqual(
            (self.restore_path / "nested" / "b.txt").read_text(encoding="utf-8"),
            "beta\n",
        )

    def test_deduplication_reuses_objects(self):
        first = self.engine.backup(self.source, name="first")
        second = self.engine.backup(self.source, name="second")
        self.assertEqual(first.new_objects, 2)
        self.assertEqual(second.new_objects, 0)
        self.assertEqual(second.reused_objects, 2)
        self.assertEqual(self.repo.catalog.stats()["objects"], 2)

    def test_changed_file_adds_one_object(self):
        self.engine.backup(self.source, name="first")
        (self.source / "a.txt").write_text("alpha changed\n", encoding="utf-8")
        result = self.engine.backup(self.source, name="second")
        self.assertEqual(result.new_objects, 1)
        self.assertEqual(result.reused_objects, 1)

    def test_verify_ok(self):
        self.engine.backup(self.source)
        verification = self.engine.verify()
        self.assertTrue(verification.ok)
        self.assertEqual(verification.checked_objects, 2)

    def test_restore_single_file(self):
        result = self.engine.backup(self.source)
        restored = self.engine.restore(result.snapshot_id, self.restore_path, "nested/b.txt")
        self.assertEqual(restored, 1)
        self.assertFalse((self.restore_path / "a.txt").exists())
        self.assertEqual(
            (self.restore_path / "nested" / "b.txt").read_text(encoding="utf-8"),
            "beta\n",
        )

    def test_exclude_pattern(self):
        (self.source / "ignore.tmp").write_text("temporary", encoding="utf-8")
        result = self.engine.backup(self.source)
        self.assertEqual(result.scanned_files, 2)


if __name__ == "__main__":
    unittest.main()
