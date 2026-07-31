from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient


FIXTURE_ROOT = Path(__file__).parent / "fixtures"
TEST_DATABASE_PATH = (
    Path(tempfile.gettempdir()) / f"resumeforge-pytest-{os.getpid()}.sqlite3"
)

# The backend creates its SQLAlchemy engine at import time. Point it at an
# isolated, disposable database before importing the application.
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DATABASE_PATH.as_posix()}"
os.environ["ENVIRONMENT"] = "test"
os.environ["FRONTEND_ORIGIN"] = "http://testserver"

from backend.main import app  # noqa: E402  (environment must be set first)


def read_job_fixture(name: str) -> str:
    return (FIXTURE_ROOT / "jobs" / name).read_text(encoding="utf-8")


def read_resume_fixture(name: str) -> dict:
    with (FIXTURE_ROOT / "resumes" / name).open(encoding="utf-8") as fixture_file:
        return json.load(fixture_file)


def build_resume_docx(specification: dict, destination: Path) -> Path:
    """Build a real DOCX from a reviewable synthetic JSON fixture."""
    document = Document()
    document.core_properties.title = f"{specification['filename']} test fixture"
    document.core_properties.author = "ResumeForge test suite"

    for section in specification["sections"]:
        heading = section["heading"]
        paragraphs = section["paragraphs"]
        normalized_heading = heading.casefold()

        # Candidate name and contact lines conventionally precede the first
        # semantic résumé heading.
        if normalized_heading in {"contact", "contact information"}:
            for index, text in enumerate(paragraphs):
                paragraph = document.add_paragraph(text)
                if index == 0:
                    paragraph.style = document.styles["Title"]
            continue

        document.add_heading(heading, level=1)
        for index, text in enumerate(paragraphs):
            is_bullet = False
            if "experience" in normalized_heading:
                is_bullet = " | " not in text
            elif "project" in normalized_heading:
                is_bullet = index > 0

            document.add_paragraph(text, style="List Bullet" if is_bullet else None)

    document.save(destination)
    return destination


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
    from backend.database import engine

    engine.dispose()
    TEST_DATABASE_PATH.unlink(missing_ok=True)


@pytest.fixture()
def alex_resume_path(tmp_path: Path) -> Path:
    specification = read_resume_fixture("alex_morgan_resume.json")
    return build_resume_docx(specification, tmp_path / specification["filename"])


@pytest.fixture()
def jordan_resume_path(tmp_path: Path) -> Path:
    specification = read_resume_fixture("jordan_lee_resume.json")
    return build_resume_docx(specification, tmp_path / specification["filename"])


@pytest.fixture()
def parsed_alex(client: TestClient, alex_resume_path: Path) -> dict:
    with alex_resume_path.open("rb") as resume_file:
        response = client.post(
            "/api/resumes/parse",
            files={
                "file": (
                    alex_resume_path.name,
                    resume_file,
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document",
                )
            },
        )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture()
def analyzed_data_job(client: TestClient) -> dict:
    response = client.post(
        "/api/jobs/analyze",
        json={"description": read_job_fixture("senior_data_analyst.txt")},
    )
    assert response.status_code == 200, response.text
    return response.json()["analysis"]
