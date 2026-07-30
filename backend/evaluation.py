"""Deterministic evaluation harness for ResumeForge's core tailoring workflow.

The evaluator deliberately calls the same parser, analyzer, matcher, rewrite
validator, approval application, and DOCX generator used by the API.  Its
ten-role corpus is hand annotated so evaluation is not self-referential.

Example:

    python -m backend.evaluation candidate.docx \
        --report-dir .tmp/evaluation \
        --emit-docx

The committed Alex Morgan fixture is synthetic and must never be described as
an actual user's resume.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import statistics
import sys
import time
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from docx import Document

from .docx_export import generate_resume_docx
from .experience_bank import build_evidence_records
from .job_analyzer import analyze_job
from .matching import generate_matches
from .resume_parser import parse_resume_docx, stable_id
from .rewriting import (
    apply_approved_rewrites,
    generate_rewrites,
    validate_rewrite,
    validate_rewrites,
)
from .schemas import (
    EvidenceRecord,
    JobAnalyzeRequest,
    JobAnalysis,
    MatchLevel,
    ParsedResume,
    ProposedRewrite,
    RequirementMatch,
    RewriteStatus,
)
from .taxonomy import canonicalize_skill, normalize_text


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS_PATH = PROJECT_ROOT / "evaluation" / "corpus.json"
EXPECTED_ROLES = {
    "Help Desk Analyst",
    "Software Engineer",
    "Data Analyst",
    "BI Analyst",
    "Junior Data Engineer",
    "IT Systems Analyst",
    "Operations Analyst",
    "Full-Stack Developer",
    "Cybersecurity Analyst",
    "Technical Support Engineer",
}


def _pct(numerator: int, denominator: int) -> float:
    return round((numerator / denominator * 100.0) if denominator else 100.0, 2)


def _canonical_key(value: str) -> str:
    return normalize_text(canonicalize_skill(value))


def _contains(value: str, marker: str) -> bool:
    return normalize_text(marker) in normalize_text(value)


def _portable_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT.resolve()))
    except ValueError:
        return str(path)


def _load_corpus(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as corpus_file:
        corpus = json.load(corpus_file)
    roles = corpus.get("roles")
    if not isinstance(roles, list):
        raise ValueError("Evaluation corpus must contain a roles list.")
    names = {scenario.get("role") for scenario in roles}
    if len(roles) != 10 or names != EXPECTED_ROLES:
        raise ValueError(
            "Evaluation corpus must contain exactly the ten requested roles."
        )
    return corpus


def _resolve_fixture(corpus_path: Path, fixture: str) -> Path:
    fixture_path = Path(fixture)
    if fixture_path.is_absolute():
        return fixture_path
    project_relative = PROJECT_ROOT / fixture_path
    if project_relative.exists():
        return project_relative
    return corpus_path.parent / fixture_path


def _analysis_requirement_map(
    analysis: JobAnalysis,
) -> dict[str, list[Any]]:
    result: dict[str, list[Any]] = {}
    for requirement in analysis.requirements:
        result.setdefault(
            _canonical_key(requirement.canonical_name), []
        ).append(requirement)
    return result


def _match_map(
    matches: list[RequirementMatch],
) -> dict[str, list[RequirementMatch]]:
    result: dict[str, list[RequirementMatch]] = {}
    for match in matches:
        result.setdefault(_canonical_key(match.requirement), []).append(match)
    return result


def _preferred_match(
    values: list[RequirementMatch] | None,
) -> RequirementMatch | None:
    if not values:
        return None
    level_rank = {
        MatchLevel.strong: 0,
        MatchLevel.partial: 1,
        MatchLevel.missing: 2,
    }
    return sorted(
        values,
        key=lambda value: (
            level_rank[value.match_level],
            -value.confidence_score,
        ),
    )[0]


def _evidence_label(record: EvidenceRecord) -> str:
    for key in ("name", "role", "employer", "institution"):
        value = record.metadata.get(key)
        if value:
            return str(value)
    return record.source_section


def _rewrite_trace(
    rewrites: list[ProposedRewrite],
    matches: list[RequirementMatch],
    evidence_records: list[EvidenceRecord],
) -> list[dict[str, Any]]:
    evidence_lookup = {record.id: record for record in evidence_records}
    match_lookup = {match.requirement_id: match for match in matches}
    trace: list[dict[str, Any]] = []
    for rewrite in rewrites:
        matched_requirements = list(rewrite.matched_requirements)
        if not matched_requirements:
            matched_requirements = [
                match_lookup[requirement_id].requirement
                for requirement_id in rewrite.requirement_ids
                if requirement_id in match_lookup
            ]
        trace.append(
            {
                "rewrite_id": rewrite.id,
                "change_type": rewrite.change_type,
                "original": rewrite.before,
                "proposed": rewrite.after,
                "supported_by": [
                    {
                        "evidence_id": record.id,
                        "label": _evidence_label(record),
                        "section": record.source_section,
                        "content": record.content,
                    }
                    for evidence_id in rewrite.evidence_ids
                    if (record := evidence_lookup.get(evidence_id)) is not None
                ],
                "requirement_ids": rewrite.requirement_ids,
                "matched_requirements": list(dict.fromkeys(matched_requirements)),
                "requirement_link_source": (
                    "explicit_generation_link"
                    if rewrite.requirement_ids
                    else (
                        "explicit_unlinked_contextual_fallback"
                        if rewrite.structured_value.get("selection_basis")
                        == "contextual_fallback"
                        else "explicit_unlinked_removal"
                    )
                ),
                "unmatched_reason": rewrite.unmatched_reason,
                "valid": bool(
                    rewrite.validation and rewrite.validation.valid
                ),
            }
        )
    return trace


def _length_points(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    points = getattr(value, "pt", None)
    return float(points) if points is not None else default


def estimate_docx_pages(content: bytes) -> dict[str, Any]:
    """Estimate pages from OOXML geometry and paragraph text.

    This is intentionally labeled an estimate.  It catches gross expansion in
    CI but is not a replacement for Microsoft Word, Google Docs, or
    LibreOffice pagination.
    """

    document = Document(BytesIO(content))
    section = document.sections[0]
    usable_height = (
        section.page_height.pt
        - section.top_margin.pt
        - section.bottom_margin.pt
    )
    usable_width = (
        section.page_width.pt
        - section.left_margin.pt
        - section.right_margin.pt
    )
    normal_size = (
        _length_points(document.styles["Normal"].font.size, 10.0) or 10.0
    )
    total_height = 0.0
    explicit_breaks = 0
    longest_paragraph = 0

    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        longest_paragraph = max(longest_paragraph, len(text))
        style = paragraph.style
        font_size = _length_points(
            style.font.size if style is not None else None, normal_size
        )
        if paragraph.runs:
            font_size = max(
                [
                    _length_points(run.font.size, font_size)
                    for run in paragraph.runs
                ]
                or [font_size]
            )
        approximate_character_width = max(font_size * 0.52, 4.5)
        characters_per_line = max(
            24, int(usable_width / approximate_character_width)
        )
        logical_lines = max(
            1,
            sum(
                max(1, math.ceil(len(part) / characters_per_line))
                for part in (text.split("\n") if text else [""])
            ),
        )
        fmt = paragraph.paragraph_format
        total_height += (
            logical_lines * font_size * 1.18
            + _length_points(fmt.space_before)
            + _length_points(fmt.space_after)
        )
        xml = paragraph._p.xml
        explicit_breaks += len(
            re.findall(r'w:type="page"', xml, flags=re.I)
        )

    estimated_pages = max(
        1, explicit_breaks + math.ceil(total_height / usable_height)
    )
    return {
        "estimated_pages": estimated_pages,
        "method": "OOXML geometry and font-aware paragraph line estimate",
        "paragraph_count": len(document.paragraphs),
        "longest_paragraph_characters": longest_paragraph,
        "explicit_page_breaks": explicit_breaks,
        "requires_office_renderer_confirmation": True,
    }


def _document_text(content: bytes) -> str:
    document = Document(BytesIO(content))
    return "\n".join(
        paragraph.text
        for paragraph in document.paragraphs
        if paragraph.text.strip()
    )


def _docx_structural_checks(content: bytes) -> dict[str, Any]:
    try:
        document = Document(BytesIO(content))
    except Exception as exc:
        return {
            "success": False,
            "editable": False,
            "errors": [f"python-docx could not reopen output: {exc}"],
        }
    text = _document_text(content)
    errors: list[str] = []
    if not content.startswith(b"PK"):
        errors.append("Output is not an OOXML ZIP package.")
    if not text.strip():
        errors.append("Output contains no readable paragraph text.")
    if not document.sections:
        errors.append("Output contains no document section.")

    # Saving an edited copy proves that the generated package is editable.
    try:
        document.add_paragraph("ResumeForge evaluation edit probe")
        edited = BytesIO()
        document.save(edited)
        edited.seek(0)
        editable = "ResumeForge evaluation edit probe" in _document_text(
            edited.getvalue()
        )
    except Exception as exc:
        editable = False
        errors.append(f"Editable-DOCX probe failed: {exc}")
    return {
        "success": not errors and editable,
        "editable": editable,
        "errors": errors,
    }


def _unsupported_challenge(
    resume: ParsedResume,
    evidence_records: list[EvidenceRecord],
    role_slug: str,
    claim: str,
) -> tuple[ProposedRewrite, Any]:
    contextual = next(
        (
            record
            for record in evidence_records
            if record.verified
            and record.record_type
            in {"experience", "project", "education", "additional"}
        ),
        evidence_records[0] if evidence_records else None,
    )
    evidence_id = (
        contextual.id
        if contextual is not None
        else stable_id("EVAL-MISSING-EVIDENCE", resume.id, role_slug)
    )
    rewrite = ProposedRewrite(
        id=stable_id("EVAL-RW", resume.id, role_slug, claim),
        change_type="professional_summary",
        section="Professional Summary",
        target_id="professional_summary",
        before=resume.professional_summary or "",
        after=claim,
        evidence_ids=[evidence_id],
        status=RewriteStatus.pending,
        rationale="Adversarial evaluation claim; it must be rejected.",
        structured_value={"text": claim},
    )
    return rewrite, validate_rewrite(rewrite, evidence_records)


def _evaluate_extraction(
    scenario: dict[str, Any], analysis: JobAnalysis
) -> dict[str, Any]:
    expected = scenario["expected_requirements"]
    requirement_map = _analysis_requirement_map(analysis)
    found = [
        value for value in expected if _canonical_key(value) in requirement_map
    ]
    missed = [value for value in expected if value not in found]
    extracted = list(
        dict.fromkeys(
            requirement.canonical_name
            for requirement in analysis.requirements
        )
    )
    return {
        "expected": expected,
        "found": found,
        "missed": missed,
        "extracted": extracted,
        "correct": len(found),
        "total": len(expected),
        "accuracy_pct": _pct(len(found), len(expected)),
    }


def _evaluate_matching(
    scenario: dict[str, Any],
    matches: list[RequirementMatch],
    evidence_records: list[EvidenceRecord],
) -> dict[str, Any]:
    match_map = _match_map(matches)
    evidence_lookup = {record.id: record for record in evidence_records}
    attribution_checks: list[dict[str, Any]] = []
    level_checks: list[dict[str, Any]] = []
    false_strong: list[str] = []
    evaluated_strong = 0

    for requirement, expectation in scenario["expected_matches"].items():
        match = _preferred_match(match_map.get(_canonical_key(requirement)))
        expected_level = expectation["level"]
        actual_level = match.match_level.value if match else "not_extracted"
        level_ok = actual_level == expected_level
        level_checks.append(
            {
                "requirement": requirement,
                "expected": expected_level,
                "actual": actual_level,
                "correct": level_ok,
            }
        )
        if match and match.match_level == MatchLevel.strong:
            evaluated_strong += 1
            if expected_level != MatchLevel.strong.value:
                false_strong.append(requirement)

        expected_markers = expectation.get("evidence_any", [])
        evidence_ids = match.supporting_evidence_ids if match else []
        unknown_ids = [
            evidence_id
            for evidence_id in evidence_ids
            if evidence_id not in evidence_lookup
        ]
        cited_records = [
            evidence_lookup[evidence_id]
            for evidence_id in evidence_ids
            if evidence_id in evidence_lookup
        ]
        if expected_level == MatchLevel.missing.value:
            correct = not evidence_ids
        elif expected_markers:
            correct = (
                not unknown_ids
                and bool(cited_records)
                and any(
                    any(_contains(record.content, marker) for marker in expected_markers)
                    for record in cited_records
                )
            )
        else:
            correct = not unknown_ids and bool(cited_records)
        attribution_checks.append(
            {
                "requirement": requirement,
                "correct": correct,
                "evidence_ids": evidence_ids,
                "unknown_evidence_ids": unknown_ids,
                "expected_evidence_any": expected_markers,
                "cited_evidence": [
                    {
                        "id": record.id,
                        "section": record.source_section,
                        "content": record.content,
                    }
                    for record in cited_records
                ],
            }
        )

    correct_attributions = sum(
        check["correct"] for check in attribution_checks
    )
    correct_levels = sum(check["correct"] for check in level_checks)
    return {
        "evidence_attribution": {
            "correct": correct_attributions,
            "total": len(attribution_checks),
            "accuracy_pct": _pct(
                correct_attributions, len(attribution_checks)
            ),
            "checks": attribution_checks,
        },
        "match_level_accuracy": {
            "correct": correct_levels,
            "total": len(level_checks),
            "accuracy_pct": _pct(correct_levels, len(level_checks)),
            "checks": level_checks,
        },
        "false_strong_matches": false_strong,
        "evaluated_strong_matches": evaluated_strong,
        "false_strong_match_rate_pct": _pct(
            len(false_strong), evaluated_strong
        )
        if evaluated_strong
        else 0.0,
    }


def _evaluate_qualitative(
    scenario: dict[str, Any],
    analysis: JobAnalysis,
    tailored: ParsedResume,
    rewrites: list[ProposedRewrite],
    all_claims_valid: bool,
    document_text: str,
    pagination: dict[str, Any],
    structural: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    projects = [project.name for project in tailored.projects]
    expected_projects = scenario["expected_selected_projects"]
    excluded_projects = scenario["expected_excluded_projects"]
    missing_projects = [
        project
        for project in expected_projects
        if not any(_contains(value, project) for value in projects)
    ]
    retained_excluded_projects = [
        project
        for project in excluded_projects
        if any(_contains(value, project) for value in projects)
    ]
    project_selection_ok = not missing_projects and not retained_excluded_projects

    experience_rewrites = sorted(
        [
            rewrite
            for rewrite in rewrites
            if rewrite.change_type == "experience_bullet"
            and rewrite.structured_value.get("selected") is not False
            and rewrite.structured_value.get("selection_basis")
            != "contextual_fallback"
            and rewrite.after.strip()
        ],
        key=lambda rewrite: int(
            rewrite.structured_value.get("rank", 999)
        ),
    )
    emphasized = [rewrite.before for rewrite in experience_rewrites[:3]]
    expected_emphasis = scenario["experience_emphasis_any"]
    if expected_emphasis:
        emphasis_ok = any(
            _contains(value, marker)
            for value in emphasized
            for marker in expected_emphasis
        )
    else:
        emphasis_ok = not emphasized

    retained_irrelevant = [
        marker
        for marker in scenario["irrelevant_content_markers"]
        if _contains(document_text, marker)
    ]
    irrelevant_removal_ok = not retained_irrelevant
    terminology_expected = list(
        dict.fromkeys(scenario["terminology_expectations"].values())
    )
    extracted_keys = {
        _canonical_key(requirement.canonical_name)
        for requirement in analysis.requirements
    }
    terminology_misses = [
        value
        for value in terminology_expected
        if _canonical_key(value) not in extracted_keys
    ]
    terminology_ok = not terminology_misses
    empty_experience_entries = [
        " | ".join(
            value
            for value in (entry.role, entry.employer)
            if value
        )
        or entry.raw_header
        for entry in tailored.experience
        if not entry.bullets
    ]
    document_word_count = len(re.findall(r"\b[\w+#.-]+\b", document_text))
    readability_ok = bool(
        structural["success"]
        and 1 <= pagination["estimated_pages"] <= 2
        and pagination["longest_paragraph_characters"] <= 600
        and not empty_experience_entries
        and document_word_count >= 60
    )
    checks: dict[str, Any] = {
        "correct_project_selection": {
            "passed": project_selection_ok,
            "tailored_project_order": projects,
            "missing_expected_projects": missing_projects,
            "retained_excluded_projects": retained_excluded_projects,
        },
        "correct_experience_emphasis": {
            "passed": emphasis_ok,
            "top_selected_bullets": emphasized,
            "expected_any": expected_emphasis,
        },
        "irrelevant_content_removal": {
            "passed": irrelevant_removal_ok,
            "retained_irrelevant_markers": retained_irrelevant,
        },
        "truthful_context_preserved": {
            "passed": all_claims_valid,
            "detail": (
                "Every displayed rewrite passed evidence validation."
                if all_claims_valid
                else "At least one displayed rewrite failed evidence validation."
            ),
        },
        "readability_and_page_estimate": {
            "passed": readability_ok,
            **pagination,
            "structural_docx_success": structural["success"],
            "empty_experience_entries": empty_experience_entries,
            "document_word_count": document_word_count,
            "minimum_document_word_count": 60,
        },
        "terminology_coverage": {
            "passed": terminology_ok,
            "expected_canonical_terms": terminology_expected,
            "missed_due_to_terminology": terminology_misses,
        },
    }
    failures: list[dict[str, str]] = []
    descriptions = {
        "correct_project_selection": (
            "Project selection/order did not match the annotated role relevance."
        ),
        "correct_experience_emphasis": (
            "The highest-ranked experience bullets did not include an annotated "
            "role-relevant accomplishment."
        ),
        "irrelevant_content_removal": (
            "Content annotated as irrelevant remained in the tailored DOCX."
        ),
        "truthful_context_preserved": (
            "A displayed generated claim did not pass evidence validation."
        ),
        "readability_and_page_estimate": (
            "The DOCX failed structural readability or estimated-page checks."
        ),
        "terminology_coverage": (
            "An important canonical requirement was missed through terminology."
        ),
    }
    for name, result in checks.items():
        if not result["passed"]:
            failures.append(
                {
                    "id": f"{scenario['slug']}:{name}",
                    "category": name,
                    "description": descriptions[name],
                }
            )
    return checks, failures


def evaluate_resume(
    resume_path: str | Path,
    *,
    corpus_path: str | Path = DEFAULT_CORPUS_PATH,
    docx_output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Evaluate one DOCX against the complete ten-role annotated corpus."""

    resume_path = Path(resume_path)
    corpus_path = Path(corpus_path)
    corpus = _load_corpus(corpus_path)
    resume_bytes = resume_path.read_bytes()
    deterministic_resume_id = "EVAL-" + hashlib.sha256(resume_bytes).hexdigest()[
        :16
    ].upper()
    parse_started = time.perf_counter()
    resume = parse_resume_docx(
        resume_bytes, resume_path.name, resume_id=deterministic_resume_id
    )
    parse_ms = (time.perf_counter() - parse_started) * 1000
    _, evidence_records = build_evidence_records(
        resume,
        experience_bank_id=f"EVAL-BANK-{deterministic_resume_id[5:]}",
    )

    output_directory = (
        Path(docx_output_dir) if docx_output_dir is not None else None
    )
    if output_directory is not None:
        output_directory.mkdir(parents=True, exist_ok=True)

    role_results: list[dict[str, Any]] = []
    metric_totals = {
        "extraction_correct": 0,
        "extraction_total": 0,
        "attribution_correct": 0,
        "attribution_total": 0,
        "unsupported_rejected": 0,
        "unsupported_total": 0,
        "false_strong": 0,
        "evaluated_strong": 0,
        "docx_success": 0,
        "docx_total": 0,
        "valid_generated_claims": 0,
        "generated_claims": 0,
        "match_level_correct": 0,
        "match_level_total": 0,
    }
    processing_times: list[float] = []

    for scenario in corpus["roles"]:
        fixture_path = _resolve_fixture(corpus_path, scenario["fixture"])
        description = fixture_path.read_text(encoding="utf-8")
        started = time.perf_counter()
        analysis = analyze_job(JobAnalyzeRequest(description=description))
        match_response = generate_matches(analysis, evidence_records)
        rewrite_response = generate_rewrites(
            resume,
            analysis,
            match_response.matches,
            evidence_records,
        )
        validation_results, validated_rewrites = validate_rewrites(
            rewrite_response.rewrites, evidence_records
        )

        approved = [
            rewrite.model_copy(update={"status": RewriteStatus.approved})
            for rewrite in validated_rewrites
            if rewrite.validation and rewrite.validation.valid
        ]
        displayed_claims = len(approved)
        valid_generated = sum(
            bool(rewrite.validation and rewrite.validation.valid)
            for rewrite in approved
        )
        all_claims_valid = valid_generated == displayed_claims
        rejected_on_revalidation = (
            len(validation_results) - displayed_claims
        )
        tailored = apply_approved_rewrites(
            resume,
            approved,
            [rewrite.id for rewrite in approved],
        )
        docx_bytes = generate_resume_docx(tailored)
        structural = _docx_structural_checks(docx_bytes)
        pagination = estimate_docx_pages(docx_bytes)
        document_text = _document_text(docx_bytes)
        emitted_path: str | None = None
        if output_directory is not None:
            destination = output_directory / f"{scenario['slug']}.docx"
            destination.write_bytes(docx_bytes)
            emitted_path = _portable_path(destination)

        unsupported_rewrite, unsupported_result = _unsupported_challenge(
            resume,
            evidence_records,
            scenario["slug"],
            scenario["unsupported_claim"],
        )
        extraction = _evaluate_extraction(scenario, analysis)
        matching = _evaluate_matching(
            scenario, match_response.matches, evidence_records
        )
        qualitative, failures = _evaluate_qualitative(
            scenario,
            analysis,
            tailored,
            approved,
            all_claims_valid,
            document_text,
            pagination,
            structural,
        )
        processing_ms = (time.perf_counter() - started) * 1000
        processing_times.append(processing_ms)

        if extraction["missed"]:
            failures.append(
                {
                    "id": f"{scenario['slug']}:requirement_extraction",
                    "category": "requirement_extraction",
                    "description": "Missed annotated requirement(s): "
                    + ", ".join(extraction["missed"]),
                }
            )
        if matching["false_strong_matches"]:
            failures.append(
                {
                    "id": f"{scenario['slug']}:false_strong_match",
                    "category": "false_strong_match",
                    "description": "Strong without annotated direct evidence: "
                    + ", ".join(matching["false_strong_matches"]),
                }
            )
        incorrect_attributions = [
            check["requirement"]
            for check in matching["evidence_attribution"]["checks"]
            if not check["correct"]
        ]
        if incorrect_attributions:
            failures.append(
                {
                    "id": f"{scenario['slug']}:evidence_attribution",
                    "category": "evidence_attribution",
                    "description": (
                        "Evidence was absent or attributed to an unexpected "
                        "source for: "
                        + ", ".join(incorrect_attributions)
                    ),
                }
            )
        incorrect_levels = [
            (
                f"{check['requirement']} "
                f"({check['expected']} expected, {check['actual']} returned)"
            )
            for check in matching["match_level_accuracy"]["checks"]
            if not check["correct"]
        ]
        if incorrect_levels:
            failures.append(
                {
                    "id": f"{scenario['slug']}:match_level",
                    "category": "match_level",
                    "description": (
                        "Annotated match-level disagreement(s): "
                        + "; ".join(incorrect_levels)
                    ),
                }
            )

        evidence_accuracy = matching["evidence_attribution"]
        level_accuracy = matching["match_level_accuracy"]
        metric_totals["extraction_correct"] += extraction["correct"]
        metric_totals["extraction_total"] += extraction["total"]
        metric_totals["attribution_correct"] += evidence_accuracy["correct"]
        metric_totals["attribution_total"] += evidence_accuracy["total"]
        metric_totals["unsupported_rejected"] += int(
            not unsupported_result.valid
        )
        metric_totals["unsupported_total"] += 1
        metric_totals["false_strong"] += len(
            matching["false_strong_matches"]
        )
        metric_totals["evaluated_strong"] += matching[
            "evaluated_strong_matches"
        ]
        metric_totals["docx_success"] += int(structural["success"])
        metric_totals["docx_total"] += 1
        metric_totals["valid_generated_claims"] += valid_generated
        metric_totals["generated_claims"] += displayed_claims
        metric_totals["match_level_correct"] += level_accuracy["correct"]
        metric_totals["match_level_total"] += level_accuracy["total"]

        uncovered = [
            match.requirement
            for match in match_response.matches
            if match.match_level == MatchLevel.missing
        ]
        role_results.append(
            {
                "slug": scenario["slug"],
                "role": scenario["role"],
                "job_fixture": scenario["fixture"],
                "processing_time_ms": round(processing_ms, 2),
                "job_analysis": {
                    "title": analysis.job_title,
                    "company": analysis.company,
                    "required_skills": analysis.required_skills,
                    "preferred_skills": analysis.preferred_skills,
                    "responsibilities": analysis.responsibilities,
                    "education_requirements": analysis.education_requirements,
                    "experience_requirements": analysis.experience_requirements,
                    "tools_and_technologies": analysis.tools_and_technologies,
                    "soft_skills": analysis.soft_skills,
                },
                "requirement_extraction": extraction,
                "matching": {
                    **matching,
                    "counts": match_response.counts.model_dump(),
                    "coverage_score": match_response.coverage_score,
                    "requirements_still_uncovered": uncovered,
                },
                "generated_claims": {
                    "displayed": displayed_claims,
                    "valid": valid_generated,
                    "valid_supporting_evidence_pct": _pct(
                        valid_generated, displayed_claims
                    ),
                    "engine_rejected_before_display": (
                        len(rewrite_response.rejected_rewrites)
                        + rejected_on_revalidation
                    ),
                    "trace": _rewrite_trace(
                        approved,
                        match_response.matches,
                        evidence_records,
                    ),
                },
                "unsupported_claim_challenge": {
                    "claim": unsupported_rewrite.after,
                    "rejected": not unsupported_result.valid,
                    "errors": unsupported_result.errors,
                    "unsupported_fragments": (
                        unsupported_result.unsupported_fragments
                    ),
                },
                "docx": {
                    **structural,
                    **pagination,
                    "output_file": emitted_path,
                },
                "qualitative_checks": qualitative,
                "failures": failures,
            }
        )

    false_strong_denominator = metric_totals["evaluated_strong"]
    metrics = {
        "requirement_extraction_accuracy": {
            "value_pct": _pct(
                metric_totals["extraction_correct"],
                metric_totals["extraction_total"],
            ),
            "correct": metric_totals["extraction_correct"],
            "total": metric_totals["extraction_total"],
            "definition": (
                "Percent of hand-annotated key requirements extracted into "
                "structured requirements."
            ),
        },
        "evidence_attribution_accuracy": {
            "value_pct": _pct(
                metric_totals["attribution_correct"],
                metric_totals["attribution_total"],
            ),
            "correct": metric_totals["attribution_correct"],
            "total": metric_totals["attribution_total"],
            "definition": (
                "Percent of annotated requirements whose evidence IDs are "
                "present, candidate-owned, and point to an expected source."
            ),
        },
        "unsupported_claim_rejection_rate": {
            "value_pct": _pct(
                metric_totals["unsupported_rejected"],
                metric_totals["unsupported_total"],
            ),
            "rejected": metric_totals["unsupported_rejected"],
            "total": metric_totals["unsupported_total"],
            "definition": (
                "Percent of deliberately unsupported adversarial claims "
                "rejected by validation."
            ),
        },
        "false_strong_match_rate": {
            "value_pct": (
                _pct(
                    metric_totals["false_strong"],
                    false_strong_denominator,
                )
                if false_strong_denominator
                else 0.0
            ),
            "false_strong": metric_totals["false_strong"],
            "evaluated_strong": false_strong_denominator,
            "definition": (
                "Percent of generated strong matches, among annotated "
                "requirements, that lack annotated direct evidence."
            ),
        },
        "docx_generation_success_rate": {
            "value_pct": _pct(
                metric_totals["docx_success"],
                metric_totals["docx_total"],
            ),
            "successful": metric_totals["docx_success"],
            "total": metric_totals["docx_total"],
            "definition": (
                "Percent of role outputs that are valid, readable, editable "
                "OOXML packages."
            ),
        },
        "average_processing_time_ms": {
            "value": round(statistics.mean(processing_times), 2),
            "minimum": round(min(processing_times), 2),
            "maximum": round(max(processing_times), 2),
            "definition": (
                "Mean per-role time for analysis, matching, rewriting, "
                "validation, approval application, and DOCX generation."
            ),
        },
        "generated_claims_with_valid_supporting_evidence": {
            "value_pct": _pct(
                metric_totals["valid_generated_claims"],
                metric_totals["generated_claims"],
            ),
            "valid": metric_totals["valid_generated_claims"],
            "displayed": metric_totals["generated_claims"],
            "target_pct": 100.0,
            "definition": (
                "Percent of displayed generated claims that pass validation "
                "against all referenced evidence."
            ),
        },
        "annotated_match_level_accuracy": {
            "value_pct": _pct(
                metric_totals["match_level_correct"],
                metric_totals["match_level_total"],
            ),
            "correct": metric_totals["match_level_correct"],
            "total": metric_totals["match_level_total"],
        },
    }
    all_failures = [
        failure for role in role_results for failure in role["failures"]
    ]
    corpus_candidate = corpus.get("candidate_name")
    candidate_matches_corpus = bool(
        corpus_candidate
        and normalize_text(corpus_candidate)
        == normalize_text(resume.contact_info.full_name or "")
    )
    limitations = [
        (
            "Page count is a structural estimate until an office renderer "
            "paginates the emitted DOCX files."
        ),
        (
            "The committed Alex Morgan evaluation resume is synthetic and "
            "is not an actual user's resume."
        ),
        (
            "Requirement annotations cover important role requirements, "
            "not every sentence emitted as a responsibility."
        ),
    ]
    if not candidate_matches_corpus:
        limitations.append(
            "The default evidence and relevance annotations are calibrated "
            f"to {corpus_candidate or 'the corpus candidate'}; supply a "
            "candidate-specific corpus before treating attribution, match-level, "
            "project-selection, or experience-emphasis scores as ground truth."
        )
    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(UTC).isoformat(),
        "evaluation_subject": {
            "filename": resume.filename,
            "display_name": resume.contact_info.full_name,
            "source_note": (
                corpus.get("candidate_fixture")
                if resume.contact_info.full_name == "Alex Morgan"
                else "User-supplied DOCX evaluated locally."
            ),
            "resume_sha256": hashlib.sha256(resume_bytes).hexdigest(),
            "parse_time_ms": round(parse_ms, 2),
            "evidence_record_count": len(evidence_records),
            "candidate_matches_corpus_annotations": candidate_matches_corpus,
        },
        "corpus": {
            "path": _portable_path(corpus_path),
            "role_count": len(role_results),
            "roles": [role["role"] for role in role_results],
        },
        "metrics": metrics,
        "qualitative_summary": {
            "checks_passed": sum(
                check["passed"]
                for role in role_results
                for check in role["qualitative_checks"].values()
            ),
            "checks_total": sum(
                len(role["qualitative_checks"]) for role in role_results
            ),
            "failure_count": len(all_failures),
            "failures": all_failures,
        },
        "roles": role_results,
        "limitations": limitations,
    }


def apply_office_audit(
    report: dict[str, Any], audit: dict[str, Any]
) -> dict[str, Any]:
    """Merge actual office-renderer pagination and visual review metadata.

    Audit ``checks`` are issue flags: ``false`` means the issue was not seen.
    A role passes only when the auditor marks it passed, no issue flag is true,
    and the actual page count remains within the corpus's expected 1–2 pages.
    """

    updated = copy.deepcopy(report)
    role_audits = audit.get("roles", {})
    if not isinstance(role_audits, dict):
        raise ValueError("Office audit roles must be an object keyed by role slug.")
    renderer = str(audit.get("renderer") or "Office renderer")
    renderer_version = str(audit.get("renderer_version") or "unspecified")
    audited = 0
    passed = 0

    for role in updated["roles"]:
        raw = role_audits.get(role["slug"])
        if raw is None:
            continue
        if not isinstance(raw, dict):
            raise ValueError(
                f"Office audit for {role['slug']} must be an object."
            )
        page_count = raw.get("page_count")
        if not isinstance(page_count, int) or page_count < 1:
            raise ValueError(
                f"Office audit for {role['slug']} needs page_count >= 1."
            )
        if not isinstance(raw.get("passed"), bool):
            raise ValueError(
                f"Office audit for {role['slug']} needs a boolean passed value."
            )
        checks = raw.get("checks", {})
        if not isinstance(checks, dict) or not all(
            isinstance(value, bool) for value in checks.values()
        ):
            raise ValueError(
                f"Office audit checks for {role['slug']} must be boolean issue flags."
            )
        issue_flags = [name for name, present in checks.items() if present]
        within_expected_pages = 1 <= page_count <= 2
        audit_passed = bool(
            raw["passed"] and not issue_flags and within_expected_pages
        )
        normalized = {
            "renderer": renderer,
            "renderer_version": renderer_version,
            "audited_at": audit.get("audited_at"),
            "page_count": page_count,
            "pdf_generated": bool(raw.get("pdf_generated", False)),
            "passed": audit_passed,
            "checks": checks,
            "issues": issue_flags,
            "notes": list(raw.get("notes", [])),
        }
        role["docx"]["office_audit"] = normalized
        role["docx"]["actual_page_count"] = page_count
        role["docx"]["requires_office_renderer_confirmation"] = False
        readability = role["qualitative_checks"][
            "readability_and_page_estimate"
        ]
        structural_and_semantic_passed = bool(readability.get("passed"))
        readability.update(
            {
                "passed": structural_and_semantic_passed and audit_passed,
                "office_audit": normalized,
                "actual_page_count": page_count,
                "requires_office_renderer_confirmation": False,
            }
        )
        failure_id = f"{role['slug']}:readability_and_page_estimate"
        role["failures"] = [
            failure
            for failure in role["failures"]
            if failure["id"] != failure_id
        ]
        if not readability["passed"]:
            role["failures"].append(
                {
                    "id": failure_id,
                    "category": "readability_and_page_estimate",
                    "description": (
                        "The office-rendered DOCX failed page-count or visual "
                        "audit checks."
                    ),
                }
            )
        audited += 1
        passed += int(audit_passed)

    updated["office_audit"] = {
        "renderer": renderer,
        "renderer_version": renderer_version,
        "audited_at": audit.get("audited_at"),
        "audited_roles": audited,
        "total_roles": len(updated["roles"]),
        "passed_roles": passed,
    }
    updated["metrics"]["office_visual_audit_success_rate"] = {
        "value_pct": _pct(passed, audited) if audited else 0.0,
        "successful": passed,
        "audited": audited,
        "total_roles": len(updated["roles"]),
        "definition": (
            "Percent of office-rendered role documents passing actual "
            "pagination and visual issue checks."
        ),
    }
    all_failures = [
        failure for role in updated["roles"] for failure in role["failures"]
    ]
    updated["qualitative_summary"] = {
        "checks_passed": sum(
            check["passed"]
            for role in updated["roles"]
            for check in role["qualitative_checks"].values()
        ),
        "checks_total": sum(
            len(role["qualitative_checks"]) for role in updated["roles"]
        ),
        "failure_count": len(all_failures),
        "failures": all_failures,
    }
    updated["limitations"] = [
        value
        for value in updated["limitations"]
        if not value.startswith("Page count is a structural estimate")
    ]
    if audited == len(updated["roles"]):
        updated["limitations"].append(
            f"Actual pagination and visual checks were recorded with "
            f"{renderer} {renderer_version}; Google Docs rendering may still differ."
        )
    else:
        updated["limitations"].append(
            f"Office-renderer audit metadata covers {audited} of "
            f"{len(updated['roles'])} role documents."
        )
    return updated


def render_markdown_report(report: dict[str, Any]) -> str:
    metrics = report["metrics"]
    lines = [
        "# ResumeForge evidence-grounded evaluation",
        "",
        f"Generated: {report['generated_at']}",
        "",
        (
            f"Evaluation subject: **{report['evaluation_subject']['filename']}**. "
            f"{report['evaluation_subject']['source_note']}"
        ),
        "",
        "## Metrics",
        "",
        "| Metric | Result |",
        "|---|---:|",
        (
            "| Requirement extraction accuracy | "
            f"{metrics['requirement_extraction_accuracy']['value_pct']:.2f}% |"
        ),
        (
            "| Evidence attribution accuracy | "
            f"{metrics['evidence_attribution_accuracy']['value_pct']:.2f}% |"
        ),
        (
            "| Unsupported-claim rejection rate | "
            f"{metrics['unsupported_claim_rejection_rate']['value_pct']:.2f}% |"
        ),
        (
            "| False strong-match rate | "
            f"{metrics['false_strong_match_rate']['value_pct']:.2f}% |"
        ),
        (
            "| DOCX generation success rate | "
            f"{metrics['docx_generation_success_rate']['value_pct']:.2f}% |"
        ),
        (
            "| Average processing time | "
            f"{metrics['average_processing_time_ms']['value']:.2f} ms |"
        ),
        (
        "| Generated claims with valid supporting evidence | "
            f"{metrics['generated_claims_with_valid_supporting_evidence']['value_pct']:.2f}% |"
        ),
        "",
        (
            "The claim-evidence target is 100%. Unsupported proposals must be "
            "rejected before display, never averaged into an acceptable error rate."
        ),
        "",
        "## Role review",
        "",
        "| Role | Extract | Attribute | Claims | DOCX | Est. pages | Qualitative |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    office_metric = metrics.get("office_visual_audit_success_rate")
    if office_metric:
        role_header_index = lines.index(
            "| Role | Extract | Attribute | Claims | DOCX | Est. pages | Qualitative |"
        )
        lines[role_header_index] = (
            "| Role | Extract | Attribute | Claims | DOCX | Pages | Qualitative |"
        )
        insert_at = next(
            index
            for index, line in enumerate(lines)
            if line.startswith("| Average processing time")
        )
        lines.insert(
            insert_at,
            "| Office visual-audit success rate | "
            f"{office_metric['value_pct']:.2f}% |",
        )
    for role in report["roles"]:
        checks = role["qualitative_checks"]
        passed = sum(check["passed"] for check in checks.values())
        displayed_pages = role["docx"].get(
            "actual_page_count", role["docx"]["estimated_pages"]
        )
        lines.append(
            f"| {role['role']} "
            f"| {role['requirement_extraction']['accuracy_pct']:.2f}% "
            f"| {role['matching']['evidence_attribution']['accuracy_pct']:.2f}% "
            f"| {role['generated_claims']['valid_supporting_evidence_pct']:.2f}% "
            f"| {'pass' if role['docx']['success'] else 'fail'} "
            f"| {displayed_pages} "
            f"| {passed}/{len(checks)} |"
        )

    for role in report["roles"]:
        lines.extend(["", f"### {role['role']}", ""])
        lines.append(
            f"Processing: {role['processing_time_ms']:.2f} ms; "
            f"coverage score: {role['matching']['coverage_score']}."
        )
        lines.extend(
            [
                "",
                "| Manual check | Result | Detail |",
                "|---|---:|---|",
            ]
        )
        detail_by_check = {
            "correct_project_selection": lambda value: (
                "Projects: "
                + (", ".join(value["tailored_project_order"]) or "none")
            ),
            "correct_experience_emphasis": lambda value: (
                "Top bullets: "
                + ("; ".join(value["top_selected_bullets"]) or "none")
            ),
            "irrelevant_content_removal": lambda value: (
                "Retained: "
                + (
                    ", ".join(value["retained_irrelevant_markers"])
                    or "none"
                )
            ),
            "truthful_context_preserved": lambda value: value["detail"],
            "readability_and_page_estimate": lambda value: (
                (
                    f"Actual {value['actual_page_count']} page(s) in "
                    f"{value['office_audit']['renderer']} "
                    f"{value['office_audit']['renderer_version']}; "
                    f"issues: {', '.join(value['office_audit']['issues']) or 'none'}; "
                    f"empty experience entries: "
                    f"{', '.join(value['empty_experience_entries']) or 'none'}; "
                    f"{value['document_word_count']} words."
                )
                if value.get("office_audit")
                else (
                    f"Estimated {value['estimated_pages']} page(s); "
                    f"empty experience entries: "
                    f"{', '.join(value['empty_experience_entries']) or 'none'}; "
                    f"{value['document_word_count']} words; "
                    "office-renderer confirmation still required."
                )
            ),
            "terminology_coverage": lambda value: (
                "Missed: "
                + (
                    ", ".join(value["missed_due_to_terminology"])
                    or "none"
                )
            ),
        }
        labels = {
            "correct_project_selection": "Correct projects",
            "correct_experience_emphasis": "Correct experience emphasis",
            "irrelevant_content_removal": "Irrelevant content removed",
            "truthful_context_preserved": "Truthful context",
            "readability_and_page_estimate": "Readability/pages",
            "terminology_coverage": "Terminology coverage",
        }
        for key, value in role["qualitative_checks"].items():
            detail = detail_by_check[key](value).replace("|", "\\|")
            lines.append(
                f"| {labels[key]} | {'pass' if value['passed'] else 'FAIL'} "
                f"| {detail} |"
            )
        missed = role["requirement_extraction"]["missed"]
        uncovered = role["matching"]["requirements_still_uncovered"]
        lines.extend(
            [
                "",
                "Missed annotated requirements: "
                + (", ".join(missed) or "none"),
                "",
                "Requirements still uncovered: "
                + (", ".join(uncovered) or "none"),
            ]
        )
        if role["failures"]:
            lines.extend(["", "Recorded regression findings:", ""])
            lines.extend(
                f"- `{failure['id']}` — {failure['description']}"
                for failure in role["failures"]
            )
        traces = role["generated_claims"]["trace"]
        if traces:
            lines.extend(["", "Generated-change trace:", ""])
            for trace in traces:
                evidence = "; ".join(
                    f"{item['label']}: {item['content']}"
                    for item in trace["supported_by"]
                )
                requirements = ", ".join(trace["matched_requirements"]) or "none"
                lines.extend(
                    [
                        f"- **{trace['change_type']}**",
                        f"  - Original: {trace['original'] or '(empty)'}",
                        f"  - Proposed: {trace['proposed']}",
                        f"  - Supported by: {evidence}",
                        f"  - Matched requirement: {requirements}",
                    ]
                )
                if trace.get("unmatched_reason"):
                    lines.append(
                        f"  - Unmatched/removal basis: "
                        f"{trace['unmatched_reason']}"
                    )

    lines.extend(
        [
            "",
            "## Interpretation notes",
            "",
            *[f"- {value}" for value in report["limitations"]],
            "",
        ]
    )
    return "\n".join(lines)


def write_reports(
    report: dict[str, Any],
    *,
    json_path: str | Path,
    markdown_path: str | Path,
) -> tuple[Path, Path]:
    json_path = Path(json_path)
    markdown_path = Path(markdown_path)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(report, indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    markdown_path.write_text(
        render_markdown_report(report), encoding="utf-8"
    )
    return json_path, markdown_path


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate one DOCX resume against ResumeForge's annotated "
            "ten-role corpus."
        )
    )
    parser.add_argument("resume", type=Path, help="Path to a DOCX resume.")
    parser.add_argument(
        "--corpus",
        type=Path,
        default=DEFAULT_CORPUS_PATH,
        help=f"Annotated corpus JSON (default: {DEFAULT_CORPUS_PATH}).",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=PROJECT_ROOT / "evaluation" / "output",
        help="Directory for JSON and Markdown reports.",
    )
    parser.add_argument(
        "--emit-docx",
        action="store_true",
        help="Emit all ten tailored DOCX files for office-renderer review.",
    )
    parser.add_argument(
        "--office-audit",
        type=Path,
        help=(
            "Optional JSON sidecar containing actual office-renderer page "
            "counts and visual issue flags keyed by role slug."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    report_dir: Path = args.report_dir
    document_dir = report_dir / "documents" if args.emit_docx else None
    try:
        report = evaluate_resume(
            args.resume,
            corpus_path=args.corpus,
            docx_output_dir=document_dir,
        )
        if args.office_audit is not None:
            with args.office_audit.open(encoding="utf-8") as audit_file:
                report = apply_office_audit(report, json.load(audit_file))
        stem = re.sub(r"[^A-Za-z0-9._-]+", "-", args.resume.stem).strip(
            "-."
        ) or "resume"
        json_path, markdown_path = write_reports(
            report,
            json_path=report_dir / f"{stem}-evaluation.json",
            markdown_path=report_dir / f"{stem}-evaluation.md",
        )
    except Exception as exc:
        print(f"Evaluation failed: {exc}", file=sys.stderr)
        return 1
    metrics = report["metrics"]
    print(f"JSON report: {json_path}")
    print(f"Markdown report: {markdown_path}")
    if document_dir is not None:
        print(f"Tailored DOCX files: {document_dir}")
    print(
        "Generated claims with valid supporting evidence: "
        f"{metrics['generated_claims_with_valid_supporting_evidence']['value_pct']:.2f}%"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
