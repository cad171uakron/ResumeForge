from __future__ import annotations

import os
import secrets
import stat
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile

from .docx_security import UploadTooLargeError


UPLOAD_PREFIX = "resumeforge-upload-"
UPLOAD_SUFFIX = ".docx"
UPLOAD_CHUNK_BYTES = 64 * 1024


@dataclass(frozen=True, slots=True)
class StagedUpload:
    path: Path
    size: int


def default_upload_directory() -> Path:
    """Return a dedicated nonpersistent directory under the system temp root."""
    return Path(tempfile.gettempdir()) / "resumeforge-uploads"


def _ensure_secure_upload_directory(directory: Path) -> None:
    """Create a private directory and reject redirecting filesystem objects."""
    try:
        existing = directory.lstat()
    except FileNotFoundError:
        try:
            directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        except FileExistsError:
            # Another worker may have created the shared private directory
            # after our lstat. Validate that object below before using it.
            pass
        existing = directory.lstat()
    if stat.S_ISLNK(existing.st_mode) or not stat.S_ISDIR(existing.st_mode):
        raise OSError("The temporary upload location is not a safe directory.")
    try:
        directory.chmod(0o700)
    except OSError:
        # Some Windows filesystems do not expose POSIX modes. Exclusive file
        # creation and the randomized basename remain mandatory below.
        if os.name != "nt":
            raise


def _create_secure_upload_file(directory: Path) -> tuple[Path, int]:
    _ensure_secure_upload_directory(directory)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY

    for _attempt in range(10):
        path = directory / (
            f"{UPLOAD_PREFIX}{secrets.token_hex(16)}{UPLOAD_SUFFIX}"
        )
        try:
            descriptor = os.open(path, flags, 0o600)
        except FileExistsError:
            continue
        return path, descriptor
    raise OSError("Could not allocate a secure temporary upload file.")


async def stage_docx_upload(
    upload: UploadFile,
    *,
    max_bytes: int,
    directory: Path | None = None,
) -> StagedUpload:
    """Stream a bounded upload to a randomized, private temporary file."""
    target_directory = directory or default_upload_directory()
    path, descriptor = _create_secure_upload_file(target_directory)
    total = 0
    try:
        with os.fdopen(descriptor, "wb") as destination:
            while chunk := await upload.read(UPLOAD_CHUNK_BYTES):
                total += len(chunk)
                if total > max_bytes:
                    raise UploadTooLargeError(
                        f"Uploaded resume exceeds the {max_bytes}-byte limit."
                    )
                destination.write(chunk)
        return StagedUpload(path=path, size=total)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def delete_staged_upload(path: Path) -> bool:
    """Delete a staged upload, returning whether a file was removed."""
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    return True


def cleanup_abandoned_uploads(
    *,
    ttl_minutes: int,
    directory: Path | None = None,
    now_timestamp: float | None = None,
) -> int:
    """Remove only expired files created by ResumeForge's upload staging."""
    target_directory = directory or default_upload_directory()
    if not target_directory.exists():
        return 0
    directory_metadata = target_directory.lstat()
    if stat.S_ISLNK(directory_metadata.st_mode) or not stat.S_ISDIR(
        directory_metadata.st_mode
    ):
        raise OSError("The temporary upload location is not a safe directory.")

    now = time.time() if now_timestamp is None else now_timestamp
    cutoff = now - (ttl_minutes * 60)
    removed = 0
    for path in target_directory.glob(f"{UPLOAD_PREFIX}*{UPLOAD_SUFFIX}"):
        try:
            if path.stat(follow_symlinks=False).st_mtime > cutoff:
                continue
            path.unlink()
        except FileNotFoundError:
            continue
        removed += 1
    return removed
