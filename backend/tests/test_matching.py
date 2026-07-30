from __future__ import annotations

from fastapi.testclient import TestClient


def _requirement(
    requirement_id: str,
    text: str,
    canonical_name: str,
) -> dict:
    return {
        "id": requirement_id,
        "text": text,
        "canonical_name": canonical_name,
        "category": "required_skill",
        "required": True,
        "priority": "high",
        "occurrences": 1,
        "contexts": [text],
    }


def _job_analysis() -> dict:
    requirements = [
        _requirement("req-sql", "Advanced SQL", "SQL"),
        _requirement("req-kubernetes", "Kubernetes", "Kubernetes"),
        _requirement("req-go", "Go", "Go"),
    ]
    return {
        "id": "job-evidence-matrix",
        "original_text": "Advanced SQL, Kubernetes, and Go are required.",
        "job_title": "Data Platform Engineer",
        "company": "Synthetic Systems",
        "required_skills": ["Advanced SQL", "Kubernetes", "Go"],
        "preferred_skills": [],
        "responsibilities": [],
        "education_requirements": [],
        "experience_requirements": [],
        "tools_and_technologies": ["SQL", "Kubernetes", "Go"],
        "soft_skills": [],
        "emphasized_requirements": ["Advanced SQL", "Kubernetes", "Go"],
        "requirements": requirements,
    }


def _evidence_records() -> list[dict]:
    return [
        {
            "id": "ev-sql-context",
            "resume_id": "resume-test",
            "experience_bank_id": "bank-test",
            "record_type": "experience",
            "source_id": "bullet-sql",
            "source_section": "Experience",
            "content": "Built SQL reporting workflows for operations managers.",
            "skills": ["SQL"],
            "metadata": {},
            "order": 0,
            "verified": True,
            "directness": "contextual",
        },
        {
            "id": "ev-kubernetes-declared",
            "resume_id": "resume-test",
            "experience_bank_id": "bank-test",
            "record_type": "resume_skill",
            "source_id": "skills-section",
            "source_section": "Skills",
            "content": "Kubernetes",
            "skills": ["Kubernetes"],
            "metadata": {
                "linked_evidence_ids": [],
                "verification_status": "declared_only",
            },
            "order": 1,
            "verified": True,
            "directness": "declared",
        },
    ]


def test_matching_distinguishes_contextual_declared_only_and_missing_evidence(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/matches/generate",
        json={
            "job_analysis": _job_analysis(),
            "evidence_records": _evidence_records(),
        },
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    matches = {
        match["requirement_id"]: match for match in payload["matches"]
    }

    sql_match = matches["req-sql"]
    assert sql_match["match_level"] == "strong"
    assert sql_match["supporting_evidence_ids"] == ["ev-sql-context"]
    assert sql_match["confidence_score"] >= 0.8

    # A skills-section keyword is verified source text, but without contextual
    # experience/project/education evidence it must never be promoted to strong.
    kubernetes_match = matches["req-kubernetes"]
    assert kubernetes_match["match_level"] == "partial"
    assert kubernetes_match["supporting_evidence_ids"] == [
        "ev-kubernetes-declared"
    ]
    assert kubernetes_match["confidence_score"] < sql_match["confidence_score"]

    go_match = matches["req-go"]
    assert go_match["match_level"] == "missing"
    assert go_match["supporting_evidence_ids"] == []
    assert go_match["confidence_score"] >= 0.75

    assert payload["counts"] == {"strong": 1, "partial": 1, "missing": 1}
    assert 0 < payload["coverage_score"] < 100


def test_strong_matches_always_reference_contextual_evidence(
    client: TestClient, parsed_alex: dict, analyzed_data_job: dict
) -> None:
    response = client.post(
        "/api/matches/generate",
        json={
            "job_analysis": analyzed_data_job,
            "experience_bank_id": parsed_alex["experience_bank_id"],
        },
    )
    assert response.status_code == 200, response.text

    evidence_by_id = {
        record["id"]: record for record in parsed_alex["evidence_records"]
    }
    for match in response.json()["matches"]:
        assert 0 <= match["confidence_score"] <= 1
        if match["match_level"] == "strong":
            assert match["supporting_evidence_ids"]
            assert any(
                evidence_by_id[evidence_id]["record_type"]
                in {"experience", "project", "education", "additional"}
                for evidence_id in match["supporting_evidence_ids"]
            )
        if match["match_level"] == "missing":
            assert match["supporting_evidence_ids"] == []


def test_matching_requires_an_evidence_source(client: TestClient) -> None:
    response = client.post(
        "/api/matches/generate",
        json={"job_analysis": _job_analysis()},
    )
    assert response.status_code == 422


def test_material_qualifier_mismatch_cannot_be_strong(
    client: TestClient,
) -> None:
    analysis = _job_analysis()
    analysis["requirements"] = [
        {
            **_requirement(
                "req-executive-reporting",
                "Build SQL reports for executives",
                "Build SQL reports for executives",
            ),
            "category": "responsibility",
        }
    ]
    analysis["responsibilities"] = ["Build SQL reports for executives"]
    response = client.post(
        "/api/matches/generate",
        json={
            "job_analysis": analysis,
            "evidence_records": [
                {
                    "id": "ev-warehouse-reporting",
                    "resume_id": "resume-qualifier",
                    "experience_bank_id": "bank-qualifier",
                    "record_type": "experience",
                    "source_id": "bullet-warehouse-reporting",
                    "source_section": "Experience",
                    "content": "Built SQL reports for warehouse staff.",
                    "skills": ["SQL"],
                    "metadata": {},
                    "order": 0,
                    "verified": True,
                    "directness": "contextual",
                }
            ],
        },
    )

    assert response.status_code == 200, response.text
    match = response.json()["matches"][0]
    assert match["match_level"] == "partial"
    assert match["match_level"] != "strong"


def test_negated_evidence_cannot_be_a_strong_match(
    client: TestClient,
) -> None:
    analysis = _job_analysis()
    analysis["requirements"] = [
        _requirement(
            "req-kubernetes-management",
            "Manage Kubernetes clusters",
            "Manage Kubernetes clusters",
        )
    ]
    response = client.post(
        "/api/matches/generate",
        json={
            "job_analysis": analysis,
            "evidence_records": [
                {
                    "id": "ev-negated-kubernetes",
                    "resume_id": "resume-negation",
                    "experience_bank_id": "bank-negation",
                    "record_type": "experience",
                    "source_id": "bullet-negation",
                    "source_section": "Experience",
                    "content": "Did not manage Kubernetes clusters.",
                    "skills": ["Kubernetes"],
                    "metadata": {},
                    "order": 0,
                    "verified": True,
                    "directness": "contextual",
                }
            ],
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["matches"][0]["match_level"] != "strong"


def test_employer_name_is_not_direct_technical_skill_evidence(
    client: TestClient,
) -> None:
    analysis = _job_analysis()
    analysis["requirements"] = [
        _requirement("req-aws", "AWS", "AWS")
    ]
    response = client.post(
        "/api/matches/generate",
        json={
            "job_analysis": analysis,
            "evidence_records": [
                {
                    "id": "ev-aws-employer",
                    "resume_id": "resume-employer",
                    "experience_bank_id": "bank-employer",
                    "record_type": "experience",
                    "source_id": "experience-header",
                    "source_section": "Experience",
                    "content": "AWS Consulting Group | Account Manager",
                    "skills": ["AWS"],
                    "metadata": {
                        "kind": "header",
                        "employer": "AWS Consulting Group",
                        "role": "Account Manager",
                    },
                    "order": 0,
                    "verified": True,
                    "directness": "contextual",
                }
            ],
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["matches"][0]["match_level"] != "strong"


def test_strong_eligible_experience_beats_equal_scoring_summary(
    client: TestClient,
) -> None:
    analysis = _job_analysis()
    analysis["requirements"] = [
        _requirement("req-sql-direct", "SQL", "SQL")
    ]
    records = [
        {
            "id": "ev-sql-summary",
            "resume_id": "resume-ranking",
            "experience_bank_id": "bank-ranking",
            "record_type": "summary",
            "source_id": "summary",
            "source_section": "Professional Summary",
            "content": "Analyst with SQL reporting experience.",
            "skills": ["SQL"],
            "metadata": {},
            "order": 0,
            "verified": True,
            "directness": "contextual",
        },
        {
            "id": "ev-sql-bullet",
            "resume_id": "resume-ranking",
            "experience_bank_id": "bank-ranking",
            "record_type": "experience",
            "source_id": "bullet-sql-direct",
            "source_section": "Experience",
            "content": "Built SQL reporting workflows.",
            "skills": ["SQL"],
            "metadata": {
                "kind": "bullet",
                "bullet_id": "bullet-sql-direct",
            },
            "order": 1,
            "verified": True,
            "directness": "contextual",
        },
    ]

    response = client.post(
        "/api/matches/generate",
        json={
            "job_analysis": analysis,
            "evidence_records": records,
        },
    )

    assert response.status_code == 200, response.text
    match = response.json()["matches"][0]
    assert match["match_level"] == "strong"
    assert match["supporting_evidence_ids"][0] == "ev-sql-bullet"


def test_generic_related_words_do_not_create_false_partial_matches(
    client: TestClient,
) -> None:
    analysis = _job_analysis()
    analysis["requirements"] = [
        _requirement(
            "req-technical-support",
            "Technical Support",
            "Technical Support",
        ),
        _requirement("req-testing", "Testing", "Testing"),
    ]
    records = [
        {
            "id": "ev-service-level",
            "resume_id": "resume-collision",
            "experience_bank_id": "bank-collision",
            "record_type": "experience",
            "source_id": "bullet-service-level",
            "source_section": "Experience",
            "content": "Created dashboards for service-level and backlog trends.",
            "skills": ["Data Visualization"],
            "metadata": {
                "kind": "bullet",
                "bullet_id": "bullet-service-level",
            },
            "order": 0,
            "verified": True,
            "directness": "contextual",
        },
        {
            "id": "ev-data-quality",
            "resume_id": "resume-collision",
            "experience_bank_id": "bank-collision",
            "record_type": "experience",
            "source_id": "bullet-data-quality",
            "source_section": "Experience",
            "content": "Automated weekly data-quality checks in Python.",
            "skills": ["Python"],
            "metadata": {
                "kind": "bullet",
                "bullet_id": "bullet-data-quality",
            },
            "order": 1,
            "verified": True,
            "directness": "contextual",
        },
    ]

    response = client.post(
        "/api/matches/generate",
        json={
            "job_analysis": analysis,
            "evidence_records": records,
        },
    )

    assert response.status_code == 200, response.text
    matches = {
        match["requirement_id"]: match for match in response.json()["matches"]
    }
    for requirement_id in ("req-technical-support", "req-testing"):
        assert matches[requirement_id]["match_level"] == "missing"
        assert matches[requirement_id]["supporting_evidence_ids"] == []
