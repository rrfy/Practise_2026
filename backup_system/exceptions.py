class BackupError(Exception):
    """Base application error."""


class RepositoryNotInitializedError(BackupError):
    """Raised when a path is not a valid backup repository."""


class SnapshotNotFoundError(BackupError):
    """Raised when a snapshot does not exist."""
