from dataclasses import dataclass


@dataclass(frozen=True)
class FileRecord:
    path: str
    object_hash: str
    size: int
    mtime_ns: int
    mode: int


@dataclass(frozen=True)
class Snapshot:
    id: str
    created_at: str
    source: str
    name: str | None
    total_files: int
    total_bytes: int


@dataclass(frozen=True)
class BackupResult:
    snapshot_id: str
    scanned_files: int
    total_bytes: int
    new_objects: int
    reused_objects: int
    new_stored_bytes: int


@dataclass(frozen=True)
class VerifyResult:
    checked_objects: int
    missing_objects: tuple[str, ...]
    corrupted_objects: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.missing_objects and not self.corrupted_objects
