from __future__ import annotations

import re
from dataclasses import dataclass

from .schemas import (
    EvidenceRecord,
    JobAnalysis,
    MatchCounts,
    MatchLevel,
    MatchesGenerateResponse,
    RequirementCategory,
    RequirementMatch,
)
from .taxonomy import (
    RELATED_CONCEPTS,
    canonicalize_skill,
    contains_negation,
    contains_phrase,
    extract_known_skills,
    normalize_text,
)


STOPWORDS = {
    "a",
    "ability",
    "an",
    "and",
    "as",
    "at",
    "be",
    "for",
    "from",
    "have",
    "in",
    "into",
    "is",
    "of",
    "on",
    "or",
    "our",
    "the",
    "their",
    "to",
    "using",
    "with",
    "you",
    "your",
    "will",
    "work",
}

STEM_EQUIVALENTS = {
    "analys": "analyze",
    "analysis": "analyze",
    "analyz": "analyze",
    "automat": "automate",
    "built": "build",
    "communicat": "communicate",
    "creat": "create",
    "design": "design",
    "develop": "develop",
    "document": "document",
    "manag": "manage",
    "model": "model",
    "present": "present",
    "report": "report",
    "resolv": "resolve",
    "support": "support",
    "transform": "transform",
    "visualiz": "visualize",
}


def _stem(token: str) -> str:
    if token in {"c", "r", "sql", "aws"}:
        return token
    value = token
    for suffix in ("ization", "ations", "ation", "ments", "ment", "ingly", "ing", "ed", "es", "s"):
        if value.endswith(suffix) and len(value) - len(suffix) >= 4:
            value = value[: -len(suffix)]
            break
    return STEM_EQUIVALENTS.get(value, value)


def _tokens(value: str) -> set[str]:
    return {
        _stem(token)
        for token in re.findall(r"[a-z0-9+#]+", normalize_text(value))
        if token not in STOPWORDS and len(token) > 1
    }


def _related_tokens(value: str) -> set[str]:
    normalized = normalize_text(value)
    related: set[str] = set()
    for concept, terms in RELATED_CONCEPTS.items():
        if concept in normalized:
            for term in terms:
                related.update(_tokens(term))
    return related


@dataclass(slots=True)
class _EvidenceScore:
    record: EvidenceRecord
    score: float
    exact: bool


def _has_required_semantic_marker(
    canonical_requirement: str, record: EvidenceRecord
) -> bool:
    """Block known single-token collisions in related-concept matching.

    Generic words such as ``service`` and ``quality`` are useful only when
    accompanied by context that actually denotes technical support or
    software testing.  This guard applies to partial matching; exact skill or
    phrase matches are handled before it.
    """

    content = normalize_text(record.content + " " + " ".join(record.skills))
    if canonical_requirement == normalize_text("Technical Support"):
        return bool(
            re.search(
                r"\b(?:(?:technical|it|customer|product)\s+support|"
                r"(?:help|service)\s+desk|troubleshoot(?:ing|ed)?|"
                r"tickets?|incidents?|end\s+users?|customer\s+issues?)\b",
                content,
            )
        )
    if canonical_requirement == normalize_text("Testing"):
        return bool(
            re.search(
                r"\b(?:test(?:ed|ing|s)?|quality\s+assurance|qa|"
                r"software\s+validation|release\s+validation)\b",
                content,
            )
        )
    return True


def _score_evidence(requirement: str, record: EvidenceRecord) -> _EvidenceScore:
    req_norm = normalize_text(requirement)
    content_norm = normalize_text(record.content)
    canonical_req = normalize_text(canonicalize_skill(requirement))
    record_skills = {normalize_text(canonicalize_skill(skill)) for skill in record.skills}

    # A negative statement is evidence of a gap, never direct proof of the
    # corresponding positive requirement.
    if contains_negation(record.content):
        return _EvidenceScore(record, 0.0, False)

    exact_skill = canonical_req in record_skills
    exact_phrase = bool(req_norm and contains_phrase(record.content, requirement))
    if exact_skill or exact_phrase:
        score = 0.97 if record.directness == "contextual" else 0.86
        return _EvidenceScore(record, score, True)

    if not _has_required_semantic_marker(canonical_req, record):
        return _EvidenceScore(record, 0.0, False)

    required_skills = {
        normalize_text(skill) for skill in extract_known_skills(requirement)
    }
    skill_overlap = (
        len(required_skills & record_skills) / len(required_skills)
        if required_skills
        else 0.0
    )
    req_tokens = _tokens(requirement)
    evidence_tokens = _tokens(record.content + " " + " ".join(record.skills))
    overlap = (
        len(req_tokens & evidence_tokens) / len(req_tokens)
        if req_tokens
        else 0.0
    )
    related_overlap = (
        len((_related_tokens(requirement) | req_tokens) & evidence_tokens)
        / max(len(req_tokens), 1)
    )
    score = max(overlap, min(related_overlap, 0.68))
    if skill_overlap:
        score = max(score, 0.58 + 0.32 * skill_overlap)
        if skill_overlap == 1.0 and overlap >= 0.28:
            score = max(score, 0.84)
    if record.directness == "declared":
        score = min(score, 0.72)
    return _EvidenceScore(record, round(min(score, 0.95), 3), False)


def _strong_eligible(
    item: _EvidenceScore, *, technical_requirement: bool
) -> bool:
    header_only_technical_evidence = bool(
        technical_requirement
        and item.record.record_type in {"experience", "project"}
        and item.record.metadata.get("kind") == "header"
    )
    return bool(
        item.score >= 0.82
        and item.exact
        and item.record.directness == "contextual"
        and item.record.record_type
        in {"experience", "project", "education", "additional"}
        and not header_only_technical_evidence
    )


def _match_requirement(
    requirement,
    evidence_records: list[EvidenceRecord],
) -> RequirementMatch:
    verified = [record for record in evidence_records if record.verified]
    scores = sorted(
        (_score_evidence(requirement.canonical_name, record) for record in verified),
        key=lambda item: (item.score, -item.record.order),
        reverse=True,
    )
    useful = [item for item in scores if item.score >= 0.30]
    best = scores[0] if scores else None

    technical_requirement = requirement.category in {
        RequirementCategory.required_skill,
        RequirementCategory.preferred_skill,
        RequirementCategory.tool,
    }
    strong_best = next(
        (
            item
            for item in scores
            if _strong_eligible(
                item, technical_requirement=technical_requirement
            )
        ),
        None,
    )
    if strong_best:
        level = MatchLevel.strong
        confidence = min(0.99, strong_best.score)
        explanation = (
            f"Direct verified evidence supports {requirement.canonical_name}."
        )
    elif best and best.score >= 0.30:
        level = MatchLevel.partial
        confidence = round(max(0.5, min(0.89, best.score)), 2)
        explanation = (
            "Related verified evidence exists, but it does not directly demonstrate "
            f"the full requirement: {requirement.canonical_name}."
        )
    else:
        level = MatchLevel.missing
        confidence = 0.95 if verified else 0.75
        explanation = (
            "No verified résumé evidence directly or partially supports "
            f"{requirement.canonical_name}."
        )

    ordered_useful = (
        [strong_best, *[item for item in useful if item is not strong_best]]
        if strong_best
        else useful
    )
    evidence_ids = list(
        dict.fromkeys(item.record.id for item in ordered_useful)
    )[:3]
    return RequirementMatch(
        requirement_id=requirement.id,
        requirement=requirement.canonical_name,
        category=requirement.category,
        match_level=level,
        supporting_evidence_ids=evidence_ids,
        explanation=explanation,
        confidence_score=round(confidence, 2),
        priority=requirement.priority,
    )


def generate_matches(
    job_analysis: JobAnalysis, evidence_records: list[EvidenceRecord]
) -> MatchesGenerateResponse:
    matches = [
        _match_requirement(requirement, evidence_records)
        for requirement in job_analysis.requirements
    ]
    priority_rank = {"high": 0, "medium": 1, "low": 2}
    matches.sort(key=lambda match: priority_rank[match.priority])
    counts = MatchCounts(
        strong=sum(match.match_level == MatchLevel.strong for match in matches),
        partial=sum(match.match_level == MatchLevel.partial for match in matches),
        missing=sum(match.match_level == MatchLevel.missing for match in matches),
    )
    total = len(matches)
    coverage = (
        round((counts.strong + counts.partial * 0.5) / total * 100)
        if total
        else 0
    )
    return MatchesGenerateResponse(
        matches=matches,
        coverage_score=coverage,
        counts=counts,
    )
