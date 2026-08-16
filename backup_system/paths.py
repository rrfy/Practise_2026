from __future__ import annotations

import fnmatch
import os
from pathlib import Path
from typing import Iterator

DEFAULT_EXCLUDES = (
    ".git/*",
    "__pycache__/*",
    "*.pyc",
    "*.tmp",
    "*.swp",
)


def normalize_relative(path: Path) -> str:
    return path.as_posix()


def is_excluded(relative_path: str, patterns: tuple[str, ...]) -> bool:
    name = Path(relative_path).name
    return any(
        fnmatch.fnmatch(relative_path, pattern) or fnmatch.fnmatch(name, pattern)
        for pattern in patterns
    )


def iter_regular_files(source: Path, patterns: tuple[str, ...]) -> Iterator[tuple[Path, str]]:
    source = source.resolve()
    for current_root, dirs, filenames in os.walk(source, followlinks=False):
        root_path = Path(current_root)

        kept_dirs = []
        for directory in dirs:
            candidate = root_path / directory
            rel = normalize_relative(candidate.relative_to(source)) + "/"
            if candidate.is_symlink() or is_excluded(rel, patterns):
                continue
            kept_dirs.append(directory)
        dirs[:] = kept_dirs

        for filename in filenames:
            absolute = root_path / filename
            if absolute.is_symlink() or not absolute.is_file():
                continue
            relative = normalize_relative(absolute.relative_to(source))
            if is_excluded(relative, patterns):
                continue
            yield absolute, relative


def safe_restore_path(target_root: Path, relative_path: str) -> Path:
    relative = Path(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Unsafe path in snapshot: {relative_path}")
    target_root = target_root.resolve()
    destination = (target_root / relative).resolve()
    if target_root != destination and target_root not in destination.parents:
        raise ValueError(f"Path escapes restore directory: {relative_path}")
    return destination
