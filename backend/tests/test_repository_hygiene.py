from __future__ import annotations

import zipfile
from pathlib import Path, PurePosixPath

from scripts.check_repository_hygiene import content_violation, violation


def test_sqlite_content_is_rejected_after_extension_renaming(tmp_path: Path) -> None:
    disguised = tmp_path / "candidate-resume.db.backup"
    disguised.write_bytes(b"SQLite format 3\x00" + b"\x00" * 128)

    relative = PurePosixPath(disguised.name)
    assert violation(relative) is None
    assert content_violation(relative, project_root=tmp_path) == (
        "SQLite database content"
    )


def test_docx_content_is_rejected_after_extension_renaming(tmp_path: Path) -> None:
    disguised = tmp_path / "generated-resume.bin"
    with zipfile.ZipFile(disguised, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types />")
        archive.writestr("_rels/.rels", "<Relationships />")
        archive.writestr("word/document.xml", "<document />")

    relative = PurePosixPath(disguised.name)
    assert violation(relative) is None
    assert content_violation(relative, project_root=tmp_path) == (
        "DOCX/OOXML document content"
    )


def test_hygiene_content_scan_does_not_follow_symlinks(tmp_path: Path) -> None:
    target = tmp_path / "outside.db"
    target.write_bytes(b"SQLite format 3\x00" + b"\x00" * 128)
    link = tmp_path / "tracked-link"
    try:
        link.symlink_to(target)
    except OSError:
        return

    assert content_violation(
        PurePosixPath(link.name),
        project_root=tmp_path,
    ) is None
