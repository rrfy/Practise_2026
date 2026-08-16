from __future__ import annotations

import gzip
import os
import tempfile
from pathlib import Path

from .hashing import CHUNK_SIZE, sha256_stream


class ObjectStorage:
    def __init__(self, objects_dir: Path):
        self.objects_dir = objects_dir

    def object_path(self, object_hash: str) -> Path:
        return self.objects_dir / object_hash[:2] / f"{object_hash}.gz"

    def exists(self, object_hash: str) -> bool:
        return self.object_path(object_hash).is_file()

    def store(self, source: Path, object_hash: str) -> int:
        destination = self.object_path(object_hash)
        if destination.exists():
            return destination.stat().st_size

        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix="backup-object-", dir=destination.parent)
        os.close(fd)
        temp_path = Path(temp_name)
        try:
            with source.open("rb") as src, gzip.open(temp_path, "wb", compresslevel=6) as dst:
                while chunk := src.read(CHUNK_SIZE):
                    dst.write(chunk)
            os.replace(temp_path, destination)
            return destination.stat().st_size
        finally:
            temp_path.unlink(missing_ok=True)

    def restore(self, object_hash: str, destination: Path) -> None:
        source = self.object_path(object_hash)
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix="restore-", dir=destination.parent)
        os.close(fd)
        temp_path = Path(temp_name)
        try:
            with gzip.open(source, "rb") as src, temp_path.open("wb") as dst:
                while chunk := src.read(CHUNK_SIZE):
                    dst.write(chunk)
            os.replace(temp_path, destination)
        finally:
            temp_path.unlink(missing_ok=True)

    def verify(self, object_hash: str) -> str:
        with gzip.open(self.object_path(object_hash), "rb") as stream:
            return sha256_stream(stream)

    def delete(self, object_hash: str) -> None:
        path = self.object_path(object_hash)
        path.unlink(missing_ok=True)
        parent = path.parent
        try:
            parent.rmdir()
        except OSError:
            pass
