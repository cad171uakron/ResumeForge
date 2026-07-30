from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.evaluation import (
    DEFAULT_CORPUS_PATH,
    EXPECTED_ROLES,
    _load_corpus,
    apply_office_audit,
    evaluate_resume,
    render_markdown_report,
    write_reports,
)
from backend.tests.conftest import build_resume_docx, read_resume_fixture


@pytest.fixture(scope="module")
def evaluation_run(
    tmp_path_factory: pytest.TempPathFactory,
) -> tuple[dict, Path]:
    root = tmp_path_factory.mktemp("ten-role-evaluation")
    specification = read_resume_fixture("alex_morgan_resume.json")
    resume_path = build_resume_docx(
        specification, root / specification["filename"]
    )
    report = evaluate_resume(
        resume_path,
        docx_output_dir=root / "documents",
    )
    return report, root


def _role(report: dict, name: str) -> dict:
    return next(role for role in report["roles"] if role["role"] == name)


def test_corpus_contains_exactly_the_ten_requested_distinct_roles() -> None:
    corpus = _load_corpus(DEFAULT_CORPUS_PATH)
    roles = corpus["roles"]

    assert len(roles) == 10
    assert {role["role"] for role in roles} == EXPECTED_ROLES
    assert len({role["fixture"] for role in roles}) == 10
    for role in roles:
        fixture = Path(role["fixture"])
        if not fixture.is_absolute():
            fixture = DEFAULT_CORPUS_PATH.parents[1] / fixture
        description = fixture.read_text(encoding="utf-8")
        assert role["role"] in description
        assert len(description.split()) >= 45


def test_evaluation_reports_all_requested_metrics(
    evaluation_run: tuple[dict, Path],
) -> None:
    report, _ = evaluation_run
    metrics = report["metrics"]

    assert set(metrics) >= {
        "requirement_extraction_accuracy",
        "evidence_attribution_accuracy",
        "unsupported_claim_rejection_rate",
        "false_strong_match_rate",
        "docx_generation_success_rate",
        "average_processing_time_ms",
        "generated_claims_with_valid_supporting_evidence",
    }
    assert metrics["requirement_extraction_accuracy"]["total"] > 0
    assert metrics["evidence_attribution_accuracy"]["total"] > 0
    assert metrics["average_processing_time_ms"]["value"] > 0


def test_every_displayed_generated_claim_has_valid_supporting_evidence(
    evaluation_run: tuple[dict, Path],
) -> None:
    report, _ = evaluation_run
    metric = report["metrics"][
        "generated_claims_with_valid_supporting_evidence"
    ]

    assert metric["displayed"] > 0
    assert metric["value_pct"] == 100.0
    assert metric["valid"] == metric["displayed"]
    for role in report["roles"]:
        assert role["generated_claims"]["displayed"] == len(
            role["generated_claims"]["trace"]
        )
        for trace in role["generated_claims"]["trace"]:
            assert trace["valid"] is True
            assert trace["supported_by"]
            assert all(item["evidence_id"] for item in trace["supported_by"])
            if trace["requirement_link_source"] == "explicit_generation_link":
                assert trace["requirement_ids"]
                assert trace["matched_requirements"]
            else:
                assert trace["requirement_link_source"] in {
                    "explicit_unlinked_removal",
                    "explicit_unlinked_contextual_fallback",
                }
                assert trace["unmatched_reason"]


def test_adversarial_unsupported_claims_are_all_rejected(
    evaluation_run: tuple[dict, Path],
) -> None:
    report, _ = evaluation_run
    metric = report["metrics"]["unsupported_claim_rejection_rate"]

    assert metric["value_pct"] == 100.0
    assert metric["rejected"] == 10
    assert metric["total"] == 10
    assert all(
        role["unsupported_claim_challenge"]["rejected"]
        for role in report["roles"]
    )
    assert all(
        role["unsupported_claim_challenge"]["errors"]
        for role in report["roles"]
    )


def test_all_ten_docx_outputs_are_editable_and_have_page_estimates(
    evaluation_run: tuple[dict, Path],
) -> None:
    report, root = evaluation_run
    outputs = sorted((root / "documents").glob("*.docx"))

    assert len(outputs) == 10
    assert report["metrics"]["docx_generation_success_rate"]["value_pct"] == 100
    for role in report["roles"]:
        assert role["docx"]["success"] is True
        assert role["docx"]["editable"] is True
        assert role["docx"]["estimated_pages"] in {1, 2}
        assert role["docx"]["requires_office_renderer_confirmation"] is True


def test_json_and_markdown_reports_include_change_traceability(
    evaluation_run: tuple[dict, Path],
) -> None:
    report, root = evaluation_run
    json_path, markdown_path = write_reports(
        report,
        json_path=root / "report.json",
        markdown_path=root / "report.md",
    )

    reloaded = json.loads(json_path.read_text(encoding="utf-8"))
    markdown = markdown_path.read_text(encoding="utf-8")
    assert reloaded["schema_version"] == "1.0"
    assert len(reloaded["roles"]) == 10
    assert "Generated claims with valid supporting evidence" in markdown
    assert "Original:" in markdown
    assert "Proposed:" in markdown
    assert "Supported by:" in markdown
    assert "Matched requirement:" in markdown
    assert render_markdown_report(report) == markdown


def test_office_audit_sidecar_adds_actual_pagination_and_visual_results(
    evaluation_run: tuple[dict, Path],
) -> None:
    report, _ = evaluation_run
    audit = {
        "renderer": "Microsoft Word",
        "renderer_version": "16.0.20228.20110",
        "audited_at": "2026-07-30T20:00:00Z",
        "roles": {
            role["slug"]: {
                "page_count": 1,
                "pdf_generated": True,
                "passed": True,
                "checks": {
                    "text_overflow": False,
                    "spacing_issue": False,
                    "broken_heading": False,
                    "misaligned_dates": False,
                    "font_substitution": False,
                    "poor_bullet_wrapping": False,
                },
                "notes": [],
            }
            for role in report["roles"]
        },
    }

    audited = apply_office_audit(report, audit)

    metric = audited["metrics"]["office_visual_audit_success_rate"]
    assert metric["value_pct"] == 100
    assert metric["successful"] == metric["audited"] == 10
    assert all(
        role["docx"]["actual_page_count"] == 1
        and role["docx"]["office_audit"]["passed"]
        and not role["docx"]["requires_office_renderer_confirmation"]
        for role in audited["roles"]
    )
    markdown = render_markdown_report(audited)
    assert "Office visual-audit success rate" in markdown
    assert "Actual 1 page(s) in Microsoft Word 16.0.20228.20110" in markdown


def test_evaluator_has_no_unresolved_annotated_corpus_failures(
    evaluation_run: tuple[dict, Path],
) -> None:
    report, _ = evaluation_run

    assert report["qualitative_summary"]["failures"] == []
    assert report["qualitative_summary"]["checks_passed"] == 60
    assert report["metrics"]["requirement_extraction_accuracy"]["value_pct"] == 100
    assert report["metrics"]["evidence_attribution_accuracy"]["value_pct"] == 100
    assert report["metrics"]["annotated_match_level_accuracy"]["value_pct"] == 100
    assert report["metrics"]["false_strong_match_rate"]["value_pct"] == 0


def test_regression_direct_contextual_evidence_is_strong(
    evaluation_run: tuple[dict, Path],
) -> None:
    report, _ = evaluation_run
    data_analyst = _role(report, "Data Analyst")
    observed = {
        check["requirement"]: check["actual"]
        for check in data_analyst["matching"]["match_level_accuracy"]["checks"]
    }

    assert observed["SQL"] == "strong"
    assert observed["Python"] == "strong"


def test_regression_service_level_is_not_technical_support_evidence(
    evaluation_run: tuple[dict, Path],
) -> None:
    report, _ = evaluation_run
    help_desk = _role(report, "Help Desk Analyst")
    check = next(
        value
        for value in help_desk["matching"]["evidence_attribution"]["checks"]
        if value["requirement"] == "Technical Support"
    )

    assert check["correct"] is True
    assert check["evidence_ids"] == []


def test_regression_dax_and_siem_are_extracted(
    evaluation_run: tuple[dict, Path],
) -> None:
    report, _ = evaluation_run

    assert "DAX" not in _role(report, "BI Analyst")[
        "requirement_extraction"
    ]["missed"]
    assert "SIEM" not in _role(report, "Cybersecurity Analyst")[
        "requirement_extraction"
    ]["missed"]


def test_regression_irrelevant_content_is_removed(
    evaluation_run: tuple[dict, Path],
) -> None:
    report, _ = evaluation_run

    assert all(
        role["qualitative_checks"]["irrelevant_content_removal"]["passed"]
        for role in report["roles"]
    )
    assert all(
        role["qualitative_checks"]["correct_project_selection"]["passed"]
        for role in report["roles"]
    )


def test_regression_tailoring_never_leaves_empty_experience_entries(
    evaluation_run: tuple[dict, Path],
) -> None:
    report, _ = evaluation_run

    for role in report["roles"]:
        readability = role["qualitative_checks"][
            "readability_and_page_estimate"
        ]
        assert readability["empty_experience_entries"] == []
        assert (
            readability["document_word_count"]
            >= readability["minimum_document_word_count"]
        )
        assert readability["passed"] is True

    cybersecurity = _role(report, "Cybersecurity Analyst")
    fallbacks = [
        trace
        for trace in cybersecurity["generated_claims"]["trace"]
        if trace["requirement_link_source"]
        == "explicit_unlinked_contextual_fallback"
    ]
    assert len(fallbacks) == 2
    fallback_text = " ".join(
        trace["proposed"] for trace in fallbacks
    ).casefold()
    assert "stakeholder communication" in fallback_text
    assert "documented reporting definitions" in fallback_text
    assert "sql reporting workflows" not in fallback_text
    assert "tableau dashboards" not in fallback_text
