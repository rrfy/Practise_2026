from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backup_system.engine import BackupEngine
from backup_system.repository import Repository


class IntegrityAndRetentionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.repo_path = self.root / "repo"
        self.source.mkdir()
        (self.source / "data.txt").write_text("version one", encoding="utf-8")
        self.repo = Repository(self.repo_path)
        self.repo.initialize()
        self.engine = BackupEngine(self.repo)

    def tearDown(self):
        self.temp.cleanup()

    def test_corruption_is_detected(self):
        result = self.engine.backup(self.source)
        record = self.repo.catalog.list_files(result.snapshot_id)[0]
        object_path = self.repo.storage.object_path(record.object_hash)
        object_path.write_bytes(b"not-a-gzip-file")
        verification = self.engine.verify(result.snapshot_id)
        self.assertFalse(verification.ok)
        self.assertIn(record.object_hash, verification.corrupted_objects)

    def test_prune_removes_unreferenced_object(self):
        first = self.engine.backup(self.source, name="v1")
        first_hash = self.repo.catalog.list_files(first.snapshot_id)[0].object_hash

        (self.source / "data.txt").write_text("version two", encoding="utf-8")
        second = self.engine.backup(self.source, name="v2")
        second_hash = self.repo.catalog.list_files(second.snapshot_id)[0].object_hash
        self.assertNotEqual(first_hash, second_hash)

        deleted = self.engine.prune(keep_last=1)
        self.assertEqual(deleted, [first.snapshot_id])
        self.assertFalse(self.repo.storage.exists(first_hash))
        self.assertTrue(self.repo.storage.exists(second_hash))
        self.assertEqual(len(self.repo.catalog.list_snapshots()), 1)

    def test_prune_dry_run_changes_nothing(self):
        first = self.engine.backup(self.source, name="v1")
        (self.source / "data.txt").write_text("version two", encoding="utf-8")
        self.engine.backup(self.source, name="v2")
        deleted = self.engine.prune(keep_last=1, dry_run=True)
        self.assertEqual(deleted, [first.snapshot_id])
        self.assertEqual(len(self.repo.catalog.list_snapshots()), 2)


if __name__ == "__main__":
    unittest.main()
