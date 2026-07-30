from __future__ import annotations

from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient
from sqlalchemy import select


def test_parse_docx_returns_validated_resume_and_evidence_bank(
    client: TestClient, alex_resume_path: Path
) -> None:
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
    payload = response.json()
    assert payload["resume_id"]
    assert payload["experience_bank_id"]

    resume = payload["resume"]
    assert resume["filename"] == "alex_morgan_resume.docx"
    assert resume["contact_info"]["full_name"] == "Alex Morgan"
    assert resume["contact_info"]["email"] == "alex.morgan@example.test"
    assert resume["contact_info"]["phone"]
    assert resume["professional_summary"]
    assert {"sql", "python", "tableau"}.issubset(
        {skill.casefold() for skill in resume["skills"]}
    )
    assert len(resume["experience"]) == 2
    assert resume["education"]
    assert resume["projects"]

    # Provenance is retained, including source wording and semantic ordering.
    assert (
        "Built PostgreSQL and SQL reporting workflows used by 18 operations managers."
        in resume[
        "original_text"
        ]
    )
    headings = [section["heading"].casefold() for section in resume["sections"]]
    assert headings == [
        "contact",
        "professional summary",
        "skills",
        "experience",
        "education",
        "projects",
    ]
    assert len(resume["section_order"]) == len(resume["sections"])
    assert all(section["original_text"] for section in resume["sections"])

    evidence_records = payload["evidence_records"]
    assert evidence_records
    assert len({record["id"] for record in evidence_records}) == len(evidence_records)
    assert all(record["verified"] is True for record in evidence_records)
    assert all(record["resume_id"] == payload["resume_id"] for record in evidence_records)
    assert all(
        record["experience_bank_id"] == payload["experience_bank_id"]
        for record in evidence_records
    )
    assert any(
        record["record_type"] == "experience"
        and "18 operations managers" in record["content"]
        for record in evidence_records
    )

    records_by_id = {record["id"]: record for record in evidence_records}
    for skill_record in (
        record
        for record in evidence_records
        if record["record_type"] == "resume_skill"
    ):
        linked_ids = skill_record["metadata"]["linked_evidence_ids"]
        assert linked_ids, f"{skill_record['content']} lacks contextual provenance"
        assert all(linked_id in records_by_id for linked_id in linked_ids)
        assert all(
            records_by_id[linked_id]["record_type"]
            in {"experience", "project", "education", "additional"}
            for linked_id in linked_ids
        )


def test_parse_preserves_original_section_order(
    client: TestClient, jordan_resume_path: Path
) -> None:
    with jordan_resume_path.open("rb") as resume_file:
        response = client.post(
            "/api/resumes/parse",
            files={"file": (jordan_resume_path.name, resume_file)},
        )

    assert response.status_code == 200, response.text
    resume = response.json()["resume"]
    assert [section["heading"] for section in resume["sections"]] == [
        "Contact",
        "Summary",
        "Core Skills",
        "Professional Experience",
        "Education",
    ]
    assert [section["normalized_type"] for section in resume["sections"]] == [
        "contact",
        "summary",
        "skills",
        "experience",
        "education",
    ]


def test_parse_rejects_non_docx_upload(client: TestClient) -> None:
    response = client.post(
        "/api/resumes/parse",
        files={"file": ("resume.txt", b"not a Word document", "text/plain")},
    )

    assert response.status_code in {400, 415, 422}
    assert "docx" in response.text.casefold()


def test_fixture_is_a_real_editable_word_document(alex_resume_path: Path) -> None:
    reopened = Document(alex_resume_path)
    assert reopened.paragraphs[0].text == "Alex Morgan"
    assert any(paragraph.text == "Skills" for paragraph in reopened.paragraphs)


def test_persisted_skills_link_to_contextual_source_evidence(
    parsed_alex: dict,
) -> None:
    # Imported here so conftest has already selected the isolated test database.
    from backend.database import SessionLocal
    from backend.db_models import SkillORM

    with SessionLocal() as session:
        skills = list(
            session.scalars(
                select(SkillORM).where(
                    SkillORM.experience_bank_id
                    == parsed_alex["experience_bank_id"]
                )
            )
        )
        assert skills
        for skill in skills:
            contextual_records = [
                evidence
                for evidence in skill.evidence_records
                if evidence.record_type
                in {"experience", "project", "education", "additional"}
            ]
            assert contextual_records, (
                f"{skill.name!r} is not linked to contextual source evidence"
            )
