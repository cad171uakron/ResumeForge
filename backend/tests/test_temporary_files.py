from __future__ import annotations

import os
import asyncio
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient

from backend import main as main_module
from backend.docx_security import DOCX_MEDIA_TYPE, UploadTooLargeError
from backend.temporary_files import (
    UPLOAD_PREFIX,
    UPLOAD_SUFFIX,
    cleanup_abandoned_uploads,
    delete_staged_upload,
    stage_docx_upload,
)


def test_upload_is_staged_under_a_random_name_not_the_client_filename(
    tmp_path: Path,
) -> None:
    client_name = "../../candidate-private-name.docx"
    upload = UploadFile(
        filename=client_name,
        file=BytesIO(b"bounded document bytes"),
    )

    staged = asyncio.run(
        stage_docx_upload(
            upload,
            max_bytes=1024,
            directory=tmp_path,
        )
    )
    try:
        assert staged.path.parent == tmp_path
        assert staged.path.name.startswith(UPLOAD_PREFIX)
        assert staged.path.name.endswith(UPLOAD_SUFFIX)
        assert "candidate" not in staged.path.name
        assert staged.size == len(b"bounded document bytes")
        assert staged.path.read_bytes() == b"bounded document bytes"
    finally:
        delete_staged_upload(staged.path)


def test_oversized_staging_deletes_the_partial_file(
    tmp_path: Path,
) -> None:
    upload = UploadFile(filename="resume.docx", file=BytesIO(b"x" * 2048))

    with pytest.raises(UploadTooLargeError):
        asyncio.run(
            stage_docx_upload(upload, max_bytes=100, directory=tmp_path)
        )

    assert list(tmp_path.iterdir()) == []


def test_delete_staged_upload_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / f"{UPLOAD_PREFIX}safe{UPLOAD_SUFFIX}"
    path.write_bytes(b"content")

    assert delete_staged_upload(path) is True
    assert delete_staged_upload(path) is False


def test_abandoned_cleanup_removes_only_expired_resumeforge_uploads(
    tmp_path: Path,
) -> None:
    expired = tmp_path / f"{UPLOAD_PREFIX}expired{UPLOAD_SUFFIX}"
    fresh = tmp_path / f"{UPLOAD_PREFIX}fresh{UPLOAD_SUFFIX}"
    unrelated = tmp_path / "someone-elses-file.docx"
    expired.write_bytes(b"expired")
    fresh.write_bytes(b"fresh")
    unrelated.write_bytes(b"unrelated")
    os.utime(expired, (0, 0))
    os.utime(fresh, (950, 950))
    os.utime(unrelated, (0, 0))

    removed = cleanup_abandoned_uploads(
        ttl_minutes=5,
        directory=tmp_path,
        now_timestamp=1000,
    )

    assert removed == 1
    assert not expired.exists()
    assert fresh.exists()
    assert unrelated.exists()


def test_abandoned_cleanup_honors_an_explicit_zero_timestamp(
    tmp_path: Path,
) -> None:
    future = tmp_path / f"{UPLOAD_PREFIX}future{UPLOAD_SUFFIX}"
    future.write_bytes(b"fresh")
    os.utime(future, (1, 1))

    removed = cleanup_abandoned_uploads(
        ttl_minutes=1,
        directory=tmp_path,
        now_timestamp=0,
    )

    assert removed == 0
    assert future.exists()


def _stage_in_directory(
    monkeypatch: pytest.MonkeyPatch,
    directory: Path,
) -> list[Path]:
    staged_paths: list[Path] = []

    async def stage_for_test(
        upload: UploadFile,
        *,
        max_bytes: int,
    ):
        staged = await stage_docx_upload(
            upload,
            max_bytes=max_bytes,
            directory=directory,
        )
        staged_paths.append(staged.path)
        return staged

    monkeypatch.setattr(main_module, "stage_docx_upload", stage_for_test)
    return staged_paths


def test_parse_route_deletes_randomized_upload_after_success(
    client: TestClient,
    alex_resume_path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stage_directory = tmp_path / "staged-success"
    staged_paths = _stage_in_directory(monkeypatch, stage_directory)

    with alex_resume_path.open("rb") as resume_file:
        response = client.post(
            "/api/resumes/parse",
            files={
                "file": (
                    "../../candidate-private-name.docx",
                    resume_file,
                    DOCX_MEDIA_TYPE,
                )
            },
        )

    assert response.status_code == 200, response.text
    assert len(staged_paths) == 1
    assert staged_paths[0].parent == stage_directory
    assert staged_paths[0].name.startswith(UPLOAD_PREFIX)
    assert "candidate" not in staged_paths[0].name
    assert not staged_paths[0].exists()
    assert list(stage_directory.iterdir()) == []


def test_parse_route_deletes_upload_after_docx_validation_failure(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stage_directory = tmp_path / "staged-invalid"
    staged_paths = _stage_in_directory(monkeypatch, stage_directory)

    response = client.post(
        "/api/resumes/parse",
        files={
            "file": (
                "resume.docx",
                BytesIO(b"PK-not-a-valid-docx"),
                DOCX_MEDIA_TYPE,
            )
        },
    )

    assert response.status_code == 422
    assert len(staged_paths) == 1
    assert not staged_paths[0].exists()
    assert list(stage_directory.iterdir()) == []


def test_parse_route_deletes_upload_after_persistence_failure(
    client: TestClient,
    alex_resume_path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stage_directory = tmp_path / "staged-persistence-error"
    staged_paths = _stage_in_directory(monkeypatch, stage_directory)

    def fail_persistence(*_args: Any, **_kwargs: Any):
        raise RuntimeError("simulated persistence failure")

    monkeypatch.setattr(
        main_module,
        "persist_resume_and_bank",
        fail_persistence,
    )
    with alex_resume_path.open("rb") as resume_file:
        response = client.post(
            "/api/resumes/parse",
            files={"file": ("resume.docx", resume_file, DOCX_MEDIA_TYPE)},
        )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_server_error"
    assert "persistence failure" not in response.text
    assert len(staged_paths) == 1
    assert not staged_paths[0].exists()
    assert list(stage_directory.iterdir()) == []
