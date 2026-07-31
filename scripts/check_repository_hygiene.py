"""Fail when tracked files could leak secrets or generated candidate data."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ALLOWED_ENV_FILES = {
    ".env.example",
    ".env.compose.example",
    ".env.production.example",
    ".env.test.example",
}
GENERATED_DIRECTORIES = {
    ".artifacts",
    ".tmp",
    "tmp",
    "evaluation/output",
}
DATABASE_SUFFIXES = {".db", ".sqlite", ".sqlite3"}
DOCUMENT_SUFFIXES = {".doc", ".docx", ".odt", ".pdf", ".rtf"}
SECRET_SUFFIXES = {".key", ".pem", ".p12", ".pfx", ".jks"}
SECRET_FILENAMES = {
    "credentials.json",
    "service-account.json",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "id_rsa",
}
SQLITE_HEADER = b"SQLite format 3\x00"
PDF_HEADER = b"%PDF-"
LEGACY_OFFICE_HEADER = bytes.fromhex("D0CF11E0A1B11AE1")
RTF_HEADER = b"{\\rtf"
OOXML_REQUIRED_PARTS = {
    "[Content_Types].xml",
    "_rels/.rels",
    "word/document.xml",
}


def tracked_paths() -> list[PurePosixPath]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=PROJECT_ROOT,
        check=True,
        capture_output=True,
    )
    return [
        PurePosixPath(raw.decode("utf-8"))
        for raw in result.stdout.split(b"\0")
        if raw
    ]


def violation(path: PurePosixPath) -> str | None:
    value = path.as_posix()
    name = path.name.lower()
    suffix = path.suffix.lower()

    if name == ".env" or name.startswith(".env."):
        if value not in ALLOWED_ENV_FILES:
            return "environment file"

    if any(
        value == directory or value.startswith(f"{directory}/")
        for directory in GENERATED_DIRECTORIES
    ):
        return "temporary/generated output directory"

    if suffix in DATABASE_SUFFIXES or any(
        value.lower().endswith(f"{database_suffix}{tail}")
        for database_suffix in DATABASE_SUFFIXES
        for tail in ("-journal", "-shm", "-wal")
    ):
        return "local database artifact"

    if suffix in DOCUMENT_SUFFIXES:
        return "generated résumé/document artifact"

    if suffix in SECRET_SUFFIXES or name in SECRET_FILENAMES:
        return "credential/private-key file"

    return None


def content_violation(
    path: PurePosixPath,
    *,
    project_root: Path = PROJECT_ROOT,
) -> str | None:
    """Identify database/document artifacts even after extension renaming."""
    absolute_path = project_root.joinpath(*path.parts)
    try:
        metadata = absolute_path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        return None

    flags = os.O_RDONLY
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(absolute_path, flags)
        with os.fdopen(descriptor, "rb") as tracked_file:
            header = tracked_file.read(16)
            if header.startswith(SQLITE_HEADER):
                return "SQLite database content"
            if header.startswith(PDF_HEADER):
                return "PDF document content"
            if header.startswith(LEGACY_OFFICE_HEADER):
                return "legacy Office document content"
            if header.startswith(RTF_HEADER):
                return "RTF document content"
            if header.startswith(b"PK"):
                tracked_file.seek(0)
                try:
                    with zipfile.ZipFile(tracked_file) as archive:
                        names = set(archive.namelist())
                except (zipfile.BadZipFile, zipfile.LargeZipFile):
                    return None
                if OOXML_REQUIRED_PARTS.issubset(names):
                    return "DOCX/OOXML document content"
    except OSError:
        return None
    return None


def main() -> int:
    violations = []
    for path in tracked_paths():
        reason = violation(path) or content_violation(path)
        if reason is not None:
            violations.append((path, reason))
    if violations:
        print("Tracked repository hygiene violations:", file=sys.stderr)
        for path, reason in violations:
            print(f"- {path.as_posix()}: {reason}", file=sys.stderr)
        return 1

    print("Tracked repository hygiene: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
