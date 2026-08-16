from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable

from .models import FileRecord, Snapshot

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    source TEXT NOT NULL,
    name TEXT,
    total_files INTEGER NOT NULL DEFAULT 0,
    total_bytes INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS objects (
    hash TEXT PRIMARY KEY,
    original_size INTEGER NOT NULL,
    compressed_size INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS files (
    snapshot_id TEXT NOT NULL,
    path TEXT NOT NULL,
    object_hash TEXT NOT NULL,
    size INTEGER NOT NULL,
    mtime_ns INTEGER NOT NULL,
    mode INTEGER NOT NULL,
    PRIMARY KEY (snapshot_id, path),
    FOREIGN KEY (snapshot_id) REFERENCES snapshots(id) ON DELETE CASCADE,
    FOREIGN KEY (object_hash) REFERENCES objects(hash)
);

CREATE INDEX IF NOT EXISTS idx_files_hash ON files(object_hash);
CREATE INDEX IF NOT EXISTS idx_snapshots_created ON snapshots(created_at DESC);
"""


class Catalog:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def session(self):
        connection = self.connect()
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self.session() as connection:
            connection.executescript(SCHEMA)

    def create_snapshot(self, snapshot_id: str, created_at: str, source: str, name: str | None) -> None:
        with self.session() as connection:
            connection.execute(
                "INSERT INTO snapshots(id, created_at, source, name) VALUES (?, ?, ?, ?)",
                (snapshot_id, created_at, source, name),
            )

    def delete_snapshot(self, snapshot_id: str) -> None:
        with self.session() as connection:
            connection.execute("DELETE FROM snapshots WHERE id = ?", (snapshot_id,))

    def finalize_snapshot(self, snapshot_id: str, total_files: int, total_bytes: int) -> None:
        with self.session() as connection:
            connection.execute(
                "UPDATE snapshots SET total_files = ?, total_bytes = ? WHERE id = ?",
                (total_files, total_bytes, snapshot_id),
            )

    def object_exists(self, object_hash: str) -> bool:
        with self.session() as connection:
            row = connection.execute(
                "SELECT 1 FROM objects WHERE hash = ?", (object_hash,)
            ).fetchone()
            return row is not None

    def add_object(self, object_hash: str, original_size: int, compressed_size: int, created_at: str) -> None:
        with self.session() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO objects(hash, original_size, compressed_size, created_at) VALUES (?, ?, ?, ?)",
                (object_hash, original_size, compressed_size, created_at),
            )

    def add_file(self, snapshot_id: str, record: FileRecord) -> None:
        with self.session() as connection:
            connection.execute(
                """
                INSERT INTO files(snapshot_id, path, object_hash, size, mtime_ns, mode)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot_id,
                    record.path,
                    record.object_hash,
                    record.size,
                    record.mtime_ns,
                    record.mode,
                ),
            )

    def list_snapshots(self) -> list[Snapshot]:
        with self.session() as connection:
            rows = connection.execute(
                "SELECT * FROM snapshots ORDER BY created_at DESC, id DESC"
            ).fetchall()
        return [self._row_to_snapshot(row) for row in rows]

    def get_snapshot(self, snapshot_id: str) -> Snapshot | None:
        with self.session() as connection:
            row = connection.execute(
                "SELECT * FROM snapshots WHERE id = ?", (snapshot_id,)
            ).fetchone()
        return self._row_to_snapshot(row) if row else None

    def list_files(self, snapshot_id: str) -> list[FileRecord]:
        with self.session() as connection:
            rows = connection.execute(
                "SELECT path, object_hash, size, mtime_ns, mode FROM files WHERE snapshot_id = ? ORDER BY path",
                (snapshot_id,),
            ).fetchall()
        return [
            FileRecord(
                path=row["path"],
                object_hash=row["object_hash"],
                size=row["size"],
                mtime_ns=row["mtime_ns"],
                mode=row["mode"],
            )
            for row in rows
        ]

    def list_hashes_for_snapshot(self, snapshot_id: str) -> list[str]:
        with self.session() as connection:
            rows = connection.execute(
                "SELECT DISTINCT object_hash FROM files WHERE snapshot_id = ? ORDER BY object_hash",
                (snapshot_id,),
            ).fetchall()
        return [row[0] for row in rows]

    def list_referenced_hashes(self) -> list[str]:
        with self.session() as connection:
            rows = connection.execute(
                "SELECT DISTINCT object_hash FROM files ORDER BY object_hash"
            ).fetchall()
        return [row[0] for row in rows]

    def list_unreferenced_objects(self) -> list[str]:
        with self.session() as connection:
            rows = connection.execute(
                """
                SELECT o.hash
                FROM objects o
                LEFT JOIN files f ON f.object_hash = o.hash
                WHERE f.object_hash IS NULL
                ORDER BY o.hash
                """
            ).fetchall()
        return [row[0] for row in rows]

    def remove_objects(self, hashes: Iterable[str]) -> None:
        values = [(value,) for value in hashes]
        if not values:
            return
        with self.session() as connection:
            connection.executemany("DELETE FROM objects WHERE hash = ?", values)

    def stats(self) -> dict[str, int]:
        with self.session() as connection:
            snapshots = connection.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]
            logical = connection.execute("SELECT COALESCE(SUM(size), 0) FROM files").fetchone()[0]
            unique_original = connection.execute(
                "SELECT COALESCE(SUM(original_size), 0) FROM objects"
            ).fetchone()[0]
            stored = connection.execute(
                "SELECT COALESCE(SUM(compressed_size), 0) FROM objects"
            ).fetchone()[0]
            objects = connection.execute("SELECT COUNT(*) FROM objects").fetchone()[0]
            files = connection.execute("SELECT COUNT(*) FROM files").fetchone()[0]
        return {
            "snapshots": snapshots,
            "file_entries": files,
            "logical_bytes": logical,
            "unique_original_bytes": unique_original,
            "stored_bytes": stored,
            "objects": objects,
        }

    @staticmethod
    def _row_to_snapshot(row: sqlite3.Row) -> Snapshot:
        return Snapshot(
            id=row["id"],
            created_at=row["created_at"],
            source=row["source"],
            name=row["name"],
            total_files=row["total_files"],
            total_bytes=row["total_bytes"],
        )
