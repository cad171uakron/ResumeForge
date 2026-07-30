from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def _python_evidence() -> dict:
    return {
        "id": "ev-python-quality",
        "resume_id": "resume-validation",
        "experience_bank_id": "bank-validation",
        "record_type": "experience",
        "source_id": "bullet-python-quality",
        "source_section": "Experience",
        "content": (
            "Automated weekly data-quality checks in Python, reducing manual "
            "review time by 6 hours per week."
        ),
        "skills": ["Python", "Testing"],
        "metadata": {},
        "order": 0,
        "verified": True,
        "directness": "contextual",
    }


def _rewrite(
    rewrite_id: str,
    after: str,
    evidence_id: str = "ev-python-quality",
) -> dict:
    return {
        "id": rewrite_id,
        "change_type": "experience_bullet",
        "section": "experience",
        "target_id": "bullet-python-quality",
        "before": _python_evidence()["content"],
        "after": after,
        "evidence_ids": [evidence_id],
        "status": "pending",
        "rationale": "Align the existing evidence with the role.",
        "structured_value": {},
        "validation": None,
    }


def test_validation_accepts_supported_copy_and_rejects_unsupported_claims(
    client: TestClient,
) -> None:
    supported = _rewrite(
        "rewrite-supported",
        (
            "Automated weekly data-quality checks in Python, reducing manual "
            "review by 6 hours per week."
        ),
    )
    unsupported = _rewrite(
        "rewrite-unsupported",
        (
            "Architected Kubernetes clusters on AWS and reduced cloud costs "
            "by 40 percent."
        ),
    )

    response = client.post(
        "/api/rewrites/validate",
        json={
            "rewrites": [supported, unsupported],
            "evidence_records": [_python_evidence()],
        },
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["valid"] is False
    results = {result["rewrite_id"]: result for result in payload["results"]}

    assert results["rewrite-supported"]["valid"] is True
    assert results["rewrite-supported"]["unsupported_fragments"] == []
    assert results["rewrite-supported"]["errors"] == []

    invalid_result = results["rewrite-unsupported"]
    assert invalid_result["valid"] is False
    explanation = " ".join(
        invalid_result["unsupported_fragments"] + invalid_result["errors"]
    ).casefold()
    assert explanation
    assert any(
        unsupported_term in explanation
        for unsupported_term in ("kubernetes", "aws", "40", "unsupported")
    )

    rewrites = {rewrite["id"]: rewrite for rewrite in payload["rewrites"]}
    assert rewrites["rewrite-supported"]["validation"]["valid"] is True
    assert rewrites["rewrite-unsupported"]["validation"]["valid"] is False


def test_validation_rejects_unknown_evidence_reference(client: TestClient) -> None:
    response = client.post(
        "/api/rewrites/validate",
        json={
            "rewrites": [
                _rewrite(
                    "rewrite-unknown-evidence",
                    "Automated checks in Python.",
                    evidence_id="ev-does-not-exist",
                )
            ],
            "evidence_records": [_python_evidence()],
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()["results"][0]
    assert result["valid"] is False
    assert "evidence" in " ".join(result["errors"]).casefold()


def test_validation_requires_exact_numeric_evidence(client: TestClient) -> None:
    evidence = _python_evidence()
    evidence["content"] = evidence["content"].replace("6 hours", "60 hours")
    response = client.post(
        "/api/rewrites/validate",
        json={
            "rewrites": [
                _rewrite(
                    "rewrite-numeric-substring",
                    "Automated weekly data-quality checks in Python, reducing "
                    "manual review by 6 hours per week.",
                )
            ],
            "evidence_records": [evidence],
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()["results"][0]
    assert result["valid"] is False
    assert "6" in result["unsupported_fragments"]


def test_validation_preserves_numeric_qualifiers(client: TestClient) -> None:
    evidence = _python_evidence()
    evidence["content"] = "Provided 3 years of customer support."
    response = client.post(
        "/api/rewrites/validate",
        json={
            "rewrites": [
                {
                    **_rewrite(
                        "rewrite-years-plus",
                        "Provided 3+ years of customer support.",
                    ),
                    "before": evidence["content"],
                    "after": "Provided 3+ years of customer support.",
                    "structured_value": {
                        "text": "Provided 3+ years of customer support."
                    },
                }
            ],
            "evidence_records": [evidence],
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()["results"][0]
    assert result["valid"] is False
    assert "3+" in " ".join(
        result["unsupported_fragments"] + result["errors"]
    )


def test_validation_rejects_relational_claim_synthesis(
    client: TestClient,
) -> None:
    evidence = [
        {
            **_python_evidence(),
            "id": "ev-team",
            "source_id": "bullet-team",
            "content": "Managed a team of five support analysts.",
            "skills": ["Leadership"],
        },
        {
            **_python_evidence(),
            "id": "ev-kubernetes-lab",
            "source_id": "project-kubernetes",
            "record_type": "project",
            "source_section": "Projects",
            "content": "Used Kubernetes in a personal lab.",
            "skills": ["Kubernetes"],
        },
    ]
    rewrite = {
        "id": "rewrite-relational-synthesis",
        "change_type": "professional_summary",
        "section": "Professional Summary",
        "target_id": "professional_summary",
        "before": "",
        "after": "Managed a Kubernetes team of five support analysts.",
        "evidence_ids": ["ev-team", "ev-kubernetes-lab"],
        "status": "pending",
        "rationale": "Adversarial relation-combination fixture.",
        "structured_value": {
            "text": "Managed a Kubernetes team of five support analysts."
        },
        "validation": None,
    }
    response = client.post(
        "/api/rewrites/validate",
        json={"rewrites": [rewrite], "evidence_records": evidence},
    )

    assert response.status_code == 200, response.text
    result = response.json()["results"][0]
    assert result["valid"] is False
    assert "single evidence record" in " ".join(result["errors"])


def test_safe_summary_template_allows_only_canonical_supported_skills(
    client: TestClient,
) -> None:
    evidence = [
        {
            **_python_evidence(),
            "id": "ev-support-team",
            "source_id": "bullet-support-team",
            "content": "Managed support teams.",
            "skills": ["Leadership"],
        },
        {
            **_python_evidence(),
            "id": "ev-kubernetes-project",
            "source_id": "project-kubernetes",
            "record_type": "project",
            "source_section": "Projects",
            "content": "Used Kubernetes in a personal lab.",
            "skills": ["Kubernetes"],
        },
    ]
    after = (
        "Professional with verified experience in managing Kubernetes "
        "support teams."
    )
    response = client.post(
        "/api/rewrites/validate",
        json={
            "rewrites": [
                {
                    "id": "rewrite-template-relation",
                    "change_type": "professional_summary",
                    "section": "Professional Summary",
                    "target_id": "professional_summary",
                    "before": "",
                    "after": after,
                    "evidence_ids": [
                        "ev-support-team",
                        "ev-kubernetes-project",
                    ],
                    "status": "pending",
                    "rationale": "Adversarial safe-template fixture.",
                    "structured_value": {"text": after},
                    "validation": None,
                }
            ],
            "evidence_records": evidence,
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()["results"][0]
    assert result["valid"] is False
    assert "canonical skills" in " ".join(result["errors"])


def test_experience_rewrite_cannot_combine_unrelated_project_evidence(
    client: TestClient,
) -> None:
    target = {
        **_python_evidence(),
        "id": "ev-target-team",
        "source_id": "bullet-team",
        "content": "Managed support teams.",
        "skills": ["Leadership"],
    }
    unrelated = {
        **_python_evidence(),
        "id": "ev-unrelated-kubernetes",
        "source_id": "project-kubernetes",
        "record_type": "project",
        "source_section": "Projects",
        "content": "Used Kubernetes in a personal lab.",
        "skills": ["Kubernetes"],
    }
    after = "Managed Kubernetes support teams."
    response = client.post(
        "/api/rewrites/validate",
        json={
            "rewrites": [
                {
                    "id": "rewrite-cross-source",
                    "change_type": "experience_bullet",
                    "section": "Experience",
                    "target_id": "bullet-team",
                    "before": target["content"],
                    "after": after,
                    "evidence_ids": [target["id"], unrelated["id"]],
                    "status": "pending",
                    "rationale": "Adversarial cross-source fixture.",
                    "structured_value": {"text": after},
                    "validation": None,
                }
            ],
            "evidence_records": [target, unrelated],
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()["results"][0]
    assert result["valid"] is False
    assert "target bullet evidence" in " ".join(result["errors"])


@pytest.mark.parametrize(
    ("before", "after", "expected_error"),
    [
        (
            "Did not build Kubernetes clusters.",
            "Built Kubernetes clusters.",
            "negation",
        ),
        (
            "Assisted with building Kubernetes clusters.",
            "Built Kubernetes clusters.",
            "ownership qualifier",
        ),
    ],
)
def test_experience_rewrite_preserves_negation_and_ownership(
    client: TestClient,
    before: str,
    after: str,
    expected_error: str,
) -> None:
    evidence = {
        **_python_evidence(),
        "id": "ev-qualified-source",
        "source_id": "bullet-qualified-source",
        "content": before,
        "skills": ["Kubernetes"],
    }
    rewrite = {
        **_rewrite(
            "rewrite-qualified-source",
            after,
            evidence_id=evidence["id"],
        ),
        "target_id": evidence["source_id"],
        "before": before,
        "after": after,
        "structured_value": {"text": after},
    }
    response = client.post(
        "/api/rewrites/validate",
        json={"rewrites": [rewrite], "evidence_records": [evidence]},
    )

    assert response.status_code == 200, response.text
    result = response.json()["results"][0]
    assert result["valid"] is False
    assert expected_error in " ".join(result["errors"]).casefold()


def test_generated_rewrites_are_evidence_linked_and_validate(
    client: TestClient, parsed_alex: dict, analyzed_data_job: dict
) -> None:
    match_response = client.post(
        "/api/matches/generate",
        json={
            "job_analysis": analyzed_data_job,
            "experience_bank_id": parsed_alex["experience_bank_id"],
        },
    )
    assert match_response.status_code == 200, match_response.text

    generate_response = client.post(
        "/api/rewrites/generate",
        json={
            "job_analysis": analyzed_data_job,
            "matches": match_response.json()["matches"],
            "resume_id": parsed_alex["resume_id"],
            "experience_bank_id": parsed_alex["experience_bank_id"],
        },
    )
    assert generate_response.status_code == 200, generate_response.text
    generated = generate_response.json()
    assert generated["rewrites"]

    known_evidence_ids = {
        record["id"] for record in parsed_alex["evidence_records"]
    }
    for rewrite in generated["rewrites"]:
        assert rewrite["evidence_ids"]
        assert set(rewrite["evidence_ids"]) <= known_evidence_ids
        if rewrite["change_type"] == "skills_ordering":
            assert rewrite["before"] != rewrite["after"]
        if not rewrite["after"]:
            assert rewrite["change_type"] in {
                "experience_bullet",
                "project_selection_ordering",
            }
            if rewrite["change_type"] == "experience_bullet":
                assert rewrite["structured_value"]["selected"] is False
        explicitly_unlinked = (
            not rewrite["requirement_ids"] and rewrite["unmatched_reason"]
        )
        if explicitly_unlinked:
            assert rewrite["requirement_ids"] == []
            assert rewrite["unmatched_reason"]
            if (
                rewrite["change_type"] == "experience_bullet"
                and rewrite["structured_value"].get("selection_basis")
                == "contextual_fallback"
            ):
                assert rewrite["structured_value"]["selected"] is True
                assert "retain" in rewrite["rationale"].casefold()
            else:
                assert "remov" in rewrite["rationale"].casefold()
        else:
            assert rewrite["requirement_ids"]
            assert rewrite["matched_requirements"]

    validation_response = client.post(
        "/api/rewrites/validate",
        json={
            "rewrites": generated["rewrites"],
            "experience_bank_id": parsed_alex["experience_bank_id"],
            "resume_id": parsed_alex["resume_id"],
        },
    )
    assert validation_response.status_code == 200, validation_response.text
    assert all(
        result["valid"] for result in validation_response.json()["results"]
    )


def test_explicit_bullet_removal_is_valid_but_malformed_removal_is_rejected(
    client: TestClient,
) -> None:
    evidence = _python_evidence()
    valid_removal = {
        **_rewrite("rewrite-remove-bullet", ""),
        "structured_value": {"text": "", "selected": False},
    }
    malformed = {
        **_rewrite("rewrite-malformed-removal", evidence["content"]),
        "structured_value": {
            "text": evidence["content"],
            "selected": False,
        },
    }
    implicit_empty = {
        **_rewrite("rewrite-implicit-empty", ""),
        "structured_value": {"text": ""},
    }

    response = client.post(
        "/api/rewrites/validate",
        json={
            "rewrites": [valid_removal, malformed, implicit_empty],
            "evidence_records": [evidence],
        },
    )

    assert response.status_code == 200, response.text
    results = {
        result["rewrite_id"]: result for result in response.json()["results"]
    }
    assert results["rewrite-remove-bullet"]["valid"] is True
    assert results["rewrite-malformed-removal"]["valid"] is False
    assert "empty after text" in " ".join(
        results["rewrite-malformed-removal"]["errors"]
    )
    assert results["rewrite-implicit-empty"]["valid"] is False
    assert "selected=false" in " ".join(
        results["rewrite-implicit-empty"]["errors"]
    )
