from __future__ import annotations

import re
from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient


DOCX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)


def _document_text(document: Document) -> str:
    return "\n".join(
        paragraph.text for paragraph in document.paragraphs if paragraph.text
    )


def test_export_applies_only_approved_changes_and_returns_editable_docx(
    client: TestClient, parsed_alex: dict
) -> None:
    resume = parsed_alex["resume"]
    summary_evidence = next(
        record
        for record in parsed_alex["evidence_records"]
        if record["record_type"] == "summary"
    )
    skill_evidence = next(
        record
        for record in parsed_alex["evidence_records"]
        if record["record_type"] == "resume_skill"
    )
    approved_text = (
        "Data analyst building SQL reporting workflows and Python "
        "data-quality checks for operations teams."
    )
    unapproved_text = "AWS, Kubernetes, Terraform"

    approved_summary = {
        "id": "rewrite-approved-summary",
        "change_type": "professional_summary",
        "section": "professional_summary",
        "target_id": "professional_summary",
        "before": resume["professional_summary"],
        "after": approved_text,
        "evidence_ids": [summary_evidence["id"]],
        "status": "approved",
        "rationale": "Lead with role-relevant verified evidence.",
        "structured_value": {},
        "validation": {
            "rewrite_id": "rewrite-approved-summary",
            "valid": True,
            "unsupported_fragments": [],
            "errors": [],
        },
    }
    unapproved_skills = {
        "id": "rewrite-unapproved-skills",
        "change_type": "skills_ordering",
        "section": "skills",
        "target_id": "skills",
        "before": ", ".join(resume["skills"]),
        "after": unapproved_text,
        "evidence_ids": [skill_evidence["id"]],
        "status": "rejected",
        "rationale": "Synthetic rejected proposal used to verify export filtering.",
        "structured_value": {"skills": ["AWS", "Kubernetes", "Terraform"]},
        "validation": {
            "rewrite_id": "rewrite-unapproved-skills",
            "valid": False,
            "unsupported_fragments": ["AWS", "Kubernetes", "Terraform"],
            "errors": ["Unsupported skills."],
        },
    }

    response = client.post(
        "/api/resumes/export",
        json={
            "resume": resume,
            "rewrites": [approved_summary, unapproved_skills],
            "approved_rewrite_ids": ["rewrite-approved-summary"],
            "filename": "alex-morgan-tailored.docx",
        },
    )

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].split(";")[0] == DOCX_CONTENT_TYPE
    assert "alex-morgan-tailored.docx" in response.headers.get(
        "content-disposition", ""
    )
    assert response.content.startswith(b"PK")

    exported = Document(BytesIO(response.content))
    text = _document_text(exported)
    assert "alex morgan" in text.casefold()
    assert approved_text in text
    assert resume["professional_summary"] not in text
    assert unapproved_text not in text
    assert "AWS" not in text

    # python-docx can reopen, modify, save, and reopen the result, proving the
    # response is an editable Word package rather than a renamed static file.
    exported.add_paragraph("Candidate review note")
    edited_buffer = BytesIO()
    exported.save(edited_buffer)
    edited_buffer.seek(0)
    assert "Candidate review note" in _document_text(Document(edited_buffer))


def test_export_preserves_docx_extension_with_a_long_filename(
    client: TestClient, parsed_alex: dict
) -> None:
    response = client.post(
        "/api/resumes/export",
        json={
            "resume": parsed_alex["resume"],
            "rewrites": [],
            "approved_rewrite_ids": [],
            "filename": f"{'a' * 300}.docx",
        },
    )

    assert response.status_code == 200, response.text
    disposition = response.headers["content-disposition"]
    filename_match = re.search(r'filename="([^"]+)"', disposition)
    assert filename_match is not None
    filename = filename_match.group(1)
    assert len(filename) <= 180
    assert filename.endswith(".docx")


def test_export_rejects_unknown_approved_change_id(
    client: TestClient, parsed_alex: dict
) -> None:
    response = client.post(
        "/api/resumes/export",
        json={
            "resume": parsed_alex["resume"],
            "rewrites": [],
            "approved_rewrite_ids": ["rewrite-does-not-exist"],
        },
    )
    assert response.status_code in {400, 422}
    assert "rewrite-does-not-exist" in response.text


def test_export_revalidates_the_exact_structured_value(
    client: TestClient, parsed_alex: dict
) -> None:
    resume = parsed_alex["resume"]
    evidence = next(
        record
        for record in parsed_alex["evidence_records"]
        if record["record_type"] == "summary"
    )
    supported = resume["professional_summary"]
    response = client.post(
        "/api/resumes/export",
        json={
            "resume_id": parsed_alex["resume_id"],
            "resume": resume,
            "rewrites": [
                {
                    "id": "rewrite-structured-bypass",
                    "change_type": "professional_summary",
                    "section": "professional_summary",
                    "target_id": "professional_summary",
                    "before": supported,
                    "after": supported,
                    "evidence_ids": [evidence["id"]],
                    "status": "approved",
                    "rationale": "Adversarial structured-value fixture.",
                    "structured_value": {
                        "text": "Certified Kubernetes architect with 12 years "
                        "of AWS experience."
                    },
                    "validation": {
                        "rewrite_id": "rewrite-structured-bypass",
                        "valid": True,
                        "unsupported_fragments": [],
                        "errors": [],
                    },
                }
            ],
            "approved_rewrite_ids": ["rewrite-structured-bypass"],
        },
    )

    assert response.status_code == 422
    assert "structured_value.text" in response.text


def test_export_rejects_unsupported_structured_value_bypass(
    client: TestClient, parsed_alex: dict
) -> None:
    resume = parsed_alex["resume"]
    summary_evidence = next(
        record
        for record in parsed_alex["evidence_records"]
        if record["record_type"] == "summary"
    )
    supported_after = resume["professional_summary"]
    malicious_structured_text = (
        "Architected Kubernetes clusters on AWS and cut costs by 40 percent."
    )
    rewrite = {
        "id": "rewrite-structured-value-bypass",
        "change_type": "professional_summary",
        "section": "professional_summary",
        "target_id": "professional_summary",
        "before": resume["professional_summary"],
        "after": supported_after,
        "evidence_ids": [summary_evidence["id"]],
        "status": "approved",
        "rationale": "Regression fixture for server-side export validation.",
        "structured_value": {"text": malicious_structured_text},
        # A client-provided validation result is intentionally untrusted.
        "validation": {
            "rewrite_id": "rewrite-structured-value-bypass",
            "valid": True,
            "unsupported_fragments": [],
            "errors": [],
        },
    }

    response = client.post(
        "/api/resumes/export",
        json={
            "resume": resume,
            "rewrites": [rewrite],
            "approved_rewrite_ids": [rewrite["id"]],
        },
    )

    assert response.status_code == 422
    explanation = response.text.casefold()
    assert "structured_value" in explanation
    assert malicious_structured_text not in response.content.decode(
        "utf-8", errors="ignore"
    )


def test_export_rejects_cross_experience_bullet_attribution(
    client: TestClient, parsed_alex: dict
) -> None:
    resume = parsed_alex["resume"]
    target_bullet = resume["experience"][0]["bullets"][0]
    other_evidence = next(
        record
        for record in parsed_alex["evidence_records"]
        if record["record_type"] == "experience"
        and record["metadata"].get("kind") == "bullet"
        and record["source_id"] != target_bullet["id"]
    )
    rewrite = {
        "id": "rewrite-cross-experience",
        "change_type": "experience_bullet",
        "section": "Experience",
        "target_id": target_bullet["id"],
        "before": target_bullet["text"],
        "after": other_evidence["content"],
        "evidence_ids": [other_evidence["id"]],
        "status": "approved",
        "rationale": "Adversarial cross-entry attribution fixture.",
        "structured_value": {"text": other_evidence["content"]},
        "validation": {
            "rewrite_id": "rewrite-cross-experience",
            "valid": True,
            "unsupported_fragments": [],
            "errors": [],
        },
    }
    response = client.post(
        "/api/resumes/export",
        json={
            "resume_id": parsed_alex["resume_id"],
            "rewrites": [rewrite],
            "approved_rewrite_ids": [rewrite["id"]],
        },
    )

    assert response.status_code == 422
    assert "target bullet" in response.text


def test_approved_removals_apply_but_unapproved_removals_do_not(
    client: TestClient, parsed_alex: dict
) -> None:
    resume = parsed_alex["resume"]
    target_bullet = resume["experience"][1]["bullets"][0]
    bullet_evidence = next(
        record
        for record in parsed_alex["evidence_records"]
        if record["record_type"] == "experience"
        and record["metadata"].get("bullet_id") == target_bullet["id"]
    )
    project = resume["projects"][0]
    project_evidence = next(
        record
        for record in parsed_alex["evidence_records"]
        if record["record_type"] == "project"
        and record["metadata"].get("project_id") == project["id"]
        and record["metadata"].get("kind") == "header"
    )
    bullet_removal = {
        "id": "rewrite-approved-bullet-removal",
        "change_type": "experience_bullet",
        "section": "Experience",
        "target_id": target_bullet["id"],
        "before": target_bullet["text"],
        "after": "",
        "evidence_ids": [bullet_evidence["id"]],
        "status": "pending",
        "rationale": "Remove an unmatched bullet only if approved.",
        "structured_value": {"text": "", "selected": False},
        "validation": None,
    }
    project_removal = {
        "id": "rewrite-approved-project-removal",
        "change_type": "project_selection_ordering",
        "section": "Projects",
        "target_id": "projects",
        "before": project["name"],
        "after": "",
        "evidence_ids": [project_evidence["id"]],
        "status": "pending",
        "rationale": "Remove an unmatched project only if approved.",
        "structured_value": {
            "project_ids": [],
            "selected_project_ids": [],
        },
        "validation": None,
    }
    rewrites = [bullet_removal, project_removal]

    unapproved = client.post(
        "/api/resumes/export",
        json={"resume": resume, "rewrites": rewrites},
    )
    assert unapproved.status_code == 200, unapproved.text
    unapproved_text = _document_text(Document(BytesIO(unapproved.content)))
    assert target_bullet["text"] in unapproved_text
    assert project["name"] in unapproved_text

    approved = client.post(
        "/api/resumes/export",
        json={
            "resume": resume,
            "rewrites": rewrites,
            "approved_rewrite_ids": [
                bullet_removal["id"],
                project_removal["id"],
            ],
        },
    )
    assert approved.status_code == 200, approved.text
    approved_text = _document_text(Document(BytesIO(approved.content)))
    assert target_bullet["text"] not in approved_text
    assert project["name"] not in approved_text


def test_approved_removals_cannot_empty_an_experience_entry(
    client: TestClient, parsed_alex: dict
) -> None:
    resume = parsed_alex["resume"]
    entry = resume["experience"][1]
    evidence_by_bullet = {
        record["metadata"].get("bullet_id"): record
        for record in parsed_alex["evidence_records"]
        if record["record_type"] == "experience"
        and record["metadata"].get("kind") == "bullet"
    }
    removals = []
    for index, bullet in enumerate(entry["bullets"]):
        evidence = evidence_by_bullet[bullet["id"]]
        removals.append(
            {
                "id": f"rewrite-empty-entry-guard-{index}",
                "change_type": "experience_bullet",
                "section": "Experience",
                "target_id": bullet["id"],
                "before": bullet["text"],
                "after": "",
                "evidence_ids": [evidence["id"]],
                "status": "pending",
                "rationale": "Adversarial attempt to empty one employer entry.",
                "structured_value": {
                    "text": "",
                    "selected": False,
                    "selection_basis": "unmatched_removal",
                },
                "validation": None,
            }
        )

    response = client.post(
        "/api/resumes/export",
        json={
            "resume": resume,
            "rewrites": removals,
            "approved_rewrite_ids": [
                rewrite["id"] for rewrite in removals
            ],
        },
    )

    assert response.status_code == 200, response.text
    text = _document_text(Document(BytesIO(response.content)))
    retained = [
        bullet["text"] for bullet in entry["bullets"] if bullet["text"] in text
    ]
    assert len(retained) == 1
    assert entry["employer"] in text
