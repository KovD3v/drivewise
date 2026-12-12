"""File mechanics shared by the offline collectors and the catalog writer."""

import hashlib
import os
import stat
import tempfile
from pathlib import Path, PurePosixPath

from app.catalog.contract import CatalogValidationError
from app.ingestion.catalog_v2 import CatalogV2, SourceSnapshot

# Never follow a symlink, never block on a FIFO or device, never leak the fd.
_OPEN_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)


def write_atomic(path: Path, data: bytes) -> None:
    """Write a file whole or not at all: a temporary sibling, then an atomic rename.

    The temporary name never ends in .json, so no bundle glob can read it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # An exclusively created temporary file: a planted .tmp symlink is never followed.
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False
    ) as temporary:
        try:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
        except BaseException:
            os.unlink(temporary.name)
            raise
    try:
        os.replace(temporary.name, path)
    except BaseException:
        os.unlink(temporary.name)
        raise


def _open_beneath(root_fd: int, relative: str) -> int:
    """Open a regular file below root_fd, walking each component without symlinks.

    O_NOFOLLOW guards only the last component, so every directory is opened
    relative to its parent's descriptor: a swapped-in symlink fails closed.
    """
    parts = PurePosixPath(relative).parts
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise ValueError("unsafe artifact path")
    current = root_fd
    try:
        for part in parts[:-1]:
            child = os.open(part, _OPEN_FLAGS | os.O_DIRECTORY, dir_fd=current)
            if current != root_fd:
                os.close(current)
            current = child
        fd = os.open(parts[-1], _OPEN_FLAGS, dir_fd=current)
    finally:
        if current != root_fd:
            os.close(current)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("artifact is not a regular file")
    return fd


def read_artifact(artifact_root: Path, snapshot: SourceSnapshot) -> bytes:
    """The snapshot's artifact bytes, only when they hash to its content_sha256."""
    root_fd = os.open(
        artifact_root.resolve(strict=True),
        os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_CLOEXEC", 0),
    )
    try:
        fd = _open_beneath(root_fd, snapshot.artifact_path)
    finally:
        os.close(root_fd)
    with os.fdopen(fd, "rb") as stream:
        raw = stream.read()
    if hashlib.sha256(raw).hexdigest() != snapshot.content_sha256:
        raise ValueError("capture hash mismatch")
    return raw


def verify_artifacts(payload: CatalogV2, artifact_root: Path) -> None:
    root = artifact_root.resolve(strict=True)
    for snapshot in payload.snapshots:
        try:
            read_artifact(root, snapshot)
        except (OSError, ValueError) as error:
            raise CatalogValidationError(
                f"Missing, unsafe or hash-mismatched artifact for snapshot {snapshot.id}."
            ) from error
