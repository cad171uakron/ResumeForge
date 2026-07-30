from __future__ import annotations

from fastapi.testclient import TestClient

from backend.tests.conftest import read_job_fixture


def _folded(values: list[str]) -> str:
    return "\n".join(values).casefold()


def test_job_description_is_returned_as_typed_requirement_collections(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/jobs/analyze",
        json={"description": read_job_fixture("senior_data_analyst.txt")},
    )

    assert response.status_code == 200, response.text
    analysis = response.json()["analysis"]
    assert analysis["job_title"] == "Senior Data Analyst"
    assert analysis["company"] == "Acme Analytics"

    assert "sql" in _folded(analysis["required_skills"])
    assert "python" in _folded(analysis["preferred_skills"])
    assert "tableau" in _folded(analysis["responsibilities"])
    assert "bachelor" in _folded(analysis["education_requirements"])
    assert "3+ years" in _folded(analysis["experience_requirements"])
    assert {
        "sql",
        "postgresql",
        "tableau",
        "python",
        "dbt",
    }.issubset(
        {
            tool.casefold()
            for tool in analysis["tools_and_technologies"]
        }
    )
    extracted_skill_values = {
        value.casefold()
        for value in (
            analysis["required_skills"]
            + analysis["preferred_skills"]
            + analysis["tools_and_technologies"]
        )
    }
    assert "building dashboards in tableau" not in extracted_skill_values
    assert "a similar transformation framework" not in extracted_skill_values
    assert "communication" in _folded(analysis["soft_skills"])
    assert "sql" in _folded(analysis["emphasized_requirements"])

    requirements = analysis["requirements"]
    assert requirements
    assert len({requirement["id"] for requirement in requirements}) == len(
        requirements
    )
    assert all(
        requirement["category"]
        in {
            "required_skill",
            "preferred_skill",
            "responsibility",
            "education",
            "experience",
            "tool",
            "soft_skill",
        }
        for requirement in requirements
    )
    sql_requirements = [
        requirement
        for requirement in requirements
        if "sql" in requirement["text"].casefold()
        or requirement["canonical_name"].casefold() == "sql"
    ]
    assert sql_requirements
    assert max(requirement["occurrences"] for requirement in sql_requirements) >= 2


def test_explicit_title_and_company_override_heuristic_detection(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/jobs/analyze",
        json={
            "description": read_job_fixture("backend_engineer.txt"),
            "title": "Platform API Engineer",
            "company": "Example Labs",
        },
    )

    assert response.status_code == 200, response.text
    analysis = response.json()["analysis"]
    assert analysis["job_title"] == "Platform API Engineer"
    assert analysis["company"] == "Example Labs"


def test_blank_job_description_is_rejected(client: TestClient) -> None:
    response = client.post("/api/jobs/analyze", json={"description": ""})
    assert response.status_code == 422


def test_dax_and_siem_are_extracted_as_safe_canonical_terms(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/jobs/analyze",
        json={
            "description": (
                "BI Security Analyst\n"
                "Required qualifications:\n"
                "- Advanced Power BI and DAX skills.\n"
                "- Experience with SIEM monitoring and incident response.\n"
                "- Knowledge of security information and event management."
            )
        },
    )

    assert response.status_code == 200, response.text
    analysis = response.json()["analysis"]
    extracted = {
        value.casefold()
        for value in (
            analysis["required_skills"]
            + analysis["preferred_skills"]
            + analysis["tools_and_technologies"]
        )
    }
    assert "dax" in extracted
    assert "siem" in extracted
    canonical_requirements = {
        requirement["canonical_name"].casefold()
        for requirement in analysis["requirements"]
    }
    assert {"dax", "siem"} <= canonical_requirements
