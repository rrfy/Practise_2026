from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .engine import BackupEngine, human_bytes
from .exceptions import BackupError
from .repository import Repository


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="backup-system",
        description="Local deduplicating backup system",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path("./backup_repo"),
        help="backup repository path (default: ./backup_repo)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init", help="initialize repository")

    backup = subparsers.add_parser("backup", help="create a snapshot")
    backup.add_argument("source", type=Path)
    backup.add_argument("--name")
    backup.add_argument("--exclude", action="append", default=[])
    backup.add_argument("--no-default-excludes", action="store_true")
    backup.add_argument("--dry-run", action="store_true")

    subparsers.add_parser("list", help="list snapshots")

    show = subparsers.add_parser("show", help="show snapshot files")
    show.add_argument("snapshot_id")

    restore = subparsers.add_parser("restore", help="restore a snapshot")
    restore.add_argument("snapshot_id")
    restore.add_argument("target", type=Path)
    restore.add_argument("--path", help="restore only this relative path")

    verify = subparsers.add_parser("verify", help="verify backup object integrity")
    verify.add_argument("snapshot_id", nargs="?")

    prune = subparsers.add_parser("prune", help="delete old snapshots")
    prune.add_argument("--keep-last", type=int, required=True)
    prune.add_argument("--dry-run", action="store_true")

    subparsers.add_parser("stats", help="show repository statistics")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repository = Repository(args.repo)
    engine = BackupEngine(repository)

    try:
        if args.command == "init":
            repository.initialize()
            print(f"Repository initialized: {repository.root}")
            return 0

        repository.assert_initialized()

        if args.command == "backup":
            result = engine.backup(
                args.source,
                name=args.name,
                excludes=tuple(args.exclude),
                use_default_excludes=not args.no_default_excludes,
                dry_run=args.dry_run,
            )
            if args.dry_run:
                print("Dry run: nothing was written")
                print(f"Files: {result.scanned_files}")
                print(f"Logical size: {human_bytes(result.total_bytes)}")
            else:
                print(f"Snapshot: {result.snapshot_id}")
                print(f"Files: {result.scanned_files}")
                print(f"Logical size: {human_bytes(result.total_bytes)}")
                print(f"New objects: {result.new_objects}")
                print(f"Reused objects: {result.reused_objects}")
                print(f"New stored data: {human_bytes(result.new_stored_bytes)}")
            return 0

        if args.command == "list":
            snapshots = repository.catalog.list_snapshots()
            if not snapshots:
                print("No snapshots")
                return 0
            for item in snapshots:
                label = f" ({item.name})" if item.name else ""
                print(
                    f"{item.id}  {item.created_at}  files={item.total_files}  "
                    f"size={human_bytes(item.total_bytes)}{label}"
                )
            return 0

        if args.command == "show":
            snapshot = repository.catalog.get_snapshot(args.snapshot_id)
            if snapshot is None:
                raise BackupError(f"Snapshot not found: {args.snapshot_id}")
            print(f"Snapshot: {snapshot.id}")
            print(f"Created: {snapshot.created_at}")
            print(f"Source: {snapshot.source}")
            print(f"Name: {snapshot.name or '-'}")
            print(f"Files: {snapshot.total_files}")
            print(f"Size: {human_bytes(snapshot.total_bytes)}")
            print("---")
            for record in repository.catalog.list_files(snapshot.id):
                print(f"{record.object_hash[:12]}  {human_bytes(record.size):>10}  {record.path}")
            return 0

        if args.command == "restore":
            restored = engine.restore(args.snapshot_id, args.target, args.path)
            print(f"Restored files: {restored}")
            print(f"Target: {args.target.expanduser().resolve()}")
            return 0

        if args.command == "verify":
            result = engine.verify(args.snapshot_id)
            print(f"Checked objects: {result.checked_objects}")
            if result.missing_objects:
                print("Missing objects:")
                for value in result.missing_objects:
                    print(f"  {value}")
            if result.corrupted_objects:
                print("Corrupted objects:")
                for value in result.corrupted_objects:
                    print(f"  {value}")
            if result.ok:
                print("Integrity check: OK")
                return 0
            print("Integrity check: FAILED")
            return 2

        if args.command == "prune":
            deleted = engine.prune(args.keep_last, args.dry_run)
            prefix = "Would delete" if args.dry_run else "Deleted"
            print(f"{prefix} snapshots: {len(deleted)}")
            for snapshot_id in deleted:
                print(f"  {snapshot_id}")
            return 0

        if args.command == "stats":
            stats = repository.catalog.stats()
            logical = stats["logical_bytes"]
            unique = stats["unique_original_bytes"]
            stored = stats["stored_bytes"]
            dedup_ratio = (logical / unique) if unique else 1.0
            compression_ratio = (unique / stored) if stored else 1.0
            print(f"Snapshots: {stats['snapshots']}")
            print(f"File entries: {stats['file_entries']}")
            print(f"Unique objects: {stats['objects']}")
            print(f"Logical data: {human_bytes(logical)}")
            print(f"Unique source data: {human_bytes(unique)}")
            print(f"Stored compressed data: {human_bytes(stored)}")
            print(f"Dedup ratio: {dedup_ratio:.2f}x")
            print(f"Compression ratio: {compression_ratio:.2f}x")
            return 0

        parser.error("Unknown command")
        return 2
    except (BackupError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
