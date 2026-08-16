from __future__ import annotations

import json
from pathlib import Path

from .db import Catalog
from .exceptions import RepositoryNotInitializedError
from .storage import ObjectStorage

REPOSITORY_FILE = "repository.json"
DATABASE_FILE = "catalog.sqlite3"
OBJECTS_DIR = "objects"
FORMAT_VERSION = 1


class Repository:
    def __init__(self, root: Path):
        self.root = root.expanduser().resolve()
        self.catalog = Catalog(self.root / DATABASE_FILE)
        self.storage = ObjectStorage(self.root / OBJECTS_DIR)

    def initialize(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / OBJECTS_DIR).mkdir(parents=True, exist_ok=True)
        metadata_path = self.root / REPOSITORY_FILE
        if not metadata_path.exists():
            metadata_path.write_text(
                json.dumps({"format_version": FORMAT_VERSION}, indent=2),
                encoding="utf-8",
            )
        self.catalog.initialize()

    def assert_initialized(self) -> None:
        metadata_path = self.root / REPOSITORY_FILE
        database_path = self.root / DATABASE_FILE
        if not metadata_path.is_file() or not database_path.is_file():
            raise RepositoryNotInitializedError(
                f"Repository is not initialized: {self.root}. Run the init command first."
            )
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata.get("format_version") != FORMAT_VERSION:
            raise RepositoryNotInitializedError("Unsupported repository format version")
