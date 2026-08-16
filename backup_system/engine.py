from __future__ import annotations

import os
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .exceptions import SnapshotNotFoundError
from .hashing import sha256_file
from .models import BackupResult, FileRecord, VerifyResult
from .paths import DEFAULT_EXCLUDES, iter_regular_files, safe_restore_path
from .repository import Repository


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def human_bytes(value: int) -> str:
    units = ["B", "KiB", "MiB", "GiB", "TiB"]
    size = float(value)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{value} B"


class BackupEngine:
    def __init__(self, repository: Repository):
        self.repository = repository

    def backup(
        self,
        source: Path,
        *,
        name: str | None = None,
        excludes: tuple[str, ...] = (),
        use_default_excludes: bool = True,
        dry_run: bool = False,
    ) -> BackupResult:
        self.repository.assert_initialized()
        source = source.expanduser().resolve()
        if not source.is_dir():
            raise ValueError(f"Source directory does not exist: {source}")

        patterns = (DEFAULT_EXCLUDES if use_default_excludes else ()) + excludes
        files = list(iter_regular_files(source, patterns))

        if dry_run:
            total_bytes = sum(path.stat().st_size for path, _ in files)
            return BackupResult(
                snapshot_id="DRY-RUN",
                scanned_files=len(files),
                total_bytes=total_bytes,
                new_objects=0,
                reused_objects=0,
                new_stored_bytes=0,
            )

        snapshot_id = uuid.uuid4().hex[:12]
        created_at = utc_now_iso()
        self.repository.catalog.create_snapshot(snapshot_id, created_at, str(source), name)

        total_bytes = 0
        new_objects = 0
        reused_objects = 0
        new_stored_bytes = 0

        try:
            for absolute, relative in files:
                file_stat = absolute.stat()
                object_hash = sha256_file(absolute)
                object_in_catalog = self.repository.catalog.object_exists(object_hash)
                object_on_disk = self.repository.storage.exists(object_hash)

                if not object_on_disk:
                    compressed_size = self.repository.storage.store(absolute, object_hash)
                    new_stored_bytes += compressed_size
                else:
                    compressed_size = self.repository.storage.object_path(object_hash).stat().st_size

                if not object_in_catalog:
                    self.repository.catalog.add_object(
                        object_hash=object_hash,
                        original_size=file_stat.st_size,
                        compressed_size=compressed_size,
                        created_at=created_at,
                    )
                    new_objects += 1
                else:
                    reused_objects += 1

                record = FileRecord(
                    path=relative,
                    object_hash=object_hash,
                    size=file_stat.st_size,
                    mtime_ns=file_stat.st_mtime_ns,
                    mode=stat.S_IMODE(file_stat.st_mode),
                )
                self.repository.catalog.add_file(snapshot_id, record)
                total_bytes += file_stat.st_size

            self.repository.catalog.finalize_snapshot(snapshot_id, len(files), total_bytes)
        except Exception:
            self.repository.catalog.delete_snapshot(snapshot_id)
            self.garbage_collect()
            raise

        return BackupResult(
            snapshot_id=snapshot_id,
            scanned_files=len(files),
            total_bytes=total_bytes,
            new_objects=new_objects,
            reused_objects=reused_objects,
            new_stored_bytes=new_stored_bytes,
        )

    def restore(self, snapshot_id: str, target: Path, one_path: str | None = None) -> int:
        self.repository.assert_initialized()
        snapshot = self.repository.catalog.get_snapshot(snapshot_id)
        if snapshot is None:
            raise SnapshotNotFoundError(f"Snapshot not found: {snapshot_id}")

        records = self.repository.catalog.list_files(snapshot_id)
        if one_path is not None:
            normalized = Path(one_path).as_posix().lstrip("./")
            records = [record for record in records if record.path == normalized]
            if not records:
                raise ValueError(f"Path not found in snapshot: {one_path}")

        target = target.expanduser().resolve()
        target.mkdir(parents=True, exist_ok=True)

        restored = 0
        for record in records:
            object_path = self.repository.storage.object_path(record.object_hash)
            if not object_path.is_file():
                raise FileNotFoundError(f"Backup object is missing: {record.object_hash}")
            destination = safe_restore_path(target, record.path)
            self.repository.storage.restore(record.object_hash, destination)
            try:
                os.chmod(destination, record.mode)
            except OSError:
                pass
            try:
                os.utime(destination, ns=(record.mtime_ns, record.mtime_ns))
            except OSError:
                pass
            restored += 1
        return restored

    def verify(self, snapshot_id: str | None = None) -> VerifyResult:
        self.repository.assert_initialized()
        if snapshot_id is not None:
            if self.repository.catalog.get_snapshot(snapshot_id) is None:
                raise SnapshotNotFoundError(f"Snapshot not found: {snapshot_id}")
            hashes = self.repository.catalog.list_hashes_for_snapshot(snapshot_id)
        else:
            hashes = self.repository.catalog.list_referenced_hashes()

        missing = []
        corrupted = []
        checked = 0
        for object_hash in hashes:
            if not self.repository.storage.exists(object_hash):
                missing.append(object_hash)
                continue
            try:
                actual = self.repository.storage.verify(object_hash)
            except (OSError, EOFError):
                corrupted.append(object_hash)
                continue
            checked += 1
            if actual != object_hash:
                corrupted.append(object_hash)

        return VerifyResult(
            checked_objects=checked,
            missing_objects=tuple(missing),
            corrupted_objects=tuple(corrupted),
        )

    def prune(self, keep_last: int, dry_run: bool = False) -> list[str]:
        self.repository.assert_initialized()
        if keep_last < 0:
            raise ValueError("keep_last must be >= 0")
        snapshots = self.repository.catalog.list_snapshots()
        to_delete = snapshots[keep_last:] if keep_last else snapshots
        ids = [snapshot.id for snapshot in to_delete]
        if dry_run:
            return ids
        for snapshot_id in ids:
            self.repository.catalog.delete_snapshot(snapshot_id)
        self.garbage_collect()
        return ids

    def garbage_collect(self) -> list[str]:
        hashes = self.repository.catalog.list_unreferenced_objects()
        for object_hash in hashes:
            self.repository.storage.delete(object_hash)
        self.repository.catalog.remove_objects(hashes)
        return hashes
