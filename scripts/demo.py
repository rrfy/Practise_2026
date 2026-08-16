from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from backup_system.engine import BackupEngine
from backup_system.repository import Repository


def main() -> None:
    workspace = Path(tempfile.mkdtemp(prefix="backup-demo-"))
    try:
        source = workspace / "source"
        restore = workspace / "restored"
        repo_path = workspace / "repository"
        source.mkdir()

        (source / "hello.txt").write_text("Hello from backup demo!\n", encoding="utf-8")
        (source / "unchanged.txt").write_text("I stay the same.\n", encoding="utf-8")

        repository = Repository(repo_path)
        repository.initialize()
        engine = BackupEngine(repository)

        first = engine.backup(source, name="first")
        print("First snapshot:", first)

        (source / "hello.txt").write_text("Changed content.\n", encoding="utf-8")
        second = engine.backup(source, name="second")
        print("Second snapshot:", second)

        engine.restore(first.snapshot_id, restore)
        print("Restored first hello.txt:", (restore / "hello.txt").read_text(encoding="utf-8").strip())

        print("Verification OK:", engine.verify().ok)
        print("Repository stats:", repository.catalog.stats())
        print("Demo workspace:", workspace)
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


if __name__ == "__main__":
    main()
