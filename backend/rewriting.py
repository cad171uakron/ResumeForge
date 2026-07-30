from __future__ import annotations

import copy
import re
from collections import defaultdict
from typing import Any

from .resume_parser import stable_id
from .schemas import (
    EvidenceRecord,
    JobAnalysis,
    MatchLevel,
    ParsedResume,
    ProposedRewrite,
    RequirementCategory,
    RequirementMatch,
    RewriteStatus,
    RewritesGenerateResponse,
    ValidationResult,
)
from .taxonomy import (
    canonicalize_skill,
    contains_negation,
    extract_known_skills,
    extract_soft_skills,
    normalize_text,
)


GENERIC_CLAIM_WORDS = {
    "and",
    "based",
    "candidate",
    "demonstrated",
    "experience",
    "experienced",
    "expertise",
    "for",
    "in",
    "includes",
    "of",
    "professional",
    "relevant",
    "role",
    "selected",
    "skills",
    "technical",
    "the",
    "to",
    "verified",
    "with",
}
WRITTEN_NUMBER_VALUES = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
}
QUALIFICATION_WORDS = {
    "bachelor",
    "bachelors",
    "master",
    "masters",
    "mba",
    "phd",
    "doctorate",
    "certified",
    "certification",
    "license",
}
OWNERSHIP_QUALIFIERS = {
    "assisted",
    "collaborated",
    "contributed",
    "helped",
    "participated",
    "supported",
}
RELEVANCE_STOPWORDS = {
    "analyze",
    "and",
    "are",
    "automate",
    "build",
    "check",
    "create",
    "data",
    "develop",
    "for",
    "from",
    "implement",
    "into",
    "maintain",
    "manage",
    "monitor",
    "operation",
    "our",
    "perform",
    "present",
    "provide",
    "report",
    "reporting",
    "resolve",
    "review",
    "service",
    "support",
    "system",
    "technical",
    "the",
    "their",
    "this",
    "through",
    "using",
    "write",
    "with",
    "work",
}


def _polish_existing_fact(value: str) -> str:
    value = re.sub(r"\s+", " ", value).strip().lstrip("•-*–— ")
    if value:
        value = value[0].upper() + value[1:]
    if value and value[-1] not in ".!?":
        value += "."
    return value


def _human_join(values: list[str]) -> str:
    if not values:
        return ""
    if len(values) == 1:
        return values[0]
    if len(values) == 2:
        return f"{values[0]} and {values[1]}"
    return f"{', '.join(values[:-1])}, and {values[-1]}"


def _split_human_list(value: str) -> list[str]:
    value = re.sub(r",\s+and\s+", ",", value.strip(), flags=re.I)
    return [
        part.strip()
        for part in re.split(r"\s*,\s*|\s+and\s+", value, flags=re.I)
        if part.strip()
    ]


def _record_lookup(records: list[EvidenceRecord]) -> dict[str, EvidenceRecord]:
    return {record.id: record for record in records}


def _rewrite_id(
    resume_id: str, change_type: str, target_id: str, after: str
) -> str:
    return stable_id("RW", resume_id, change_type, target_id, after)


def _skill_evidence(
    skill: str, records: list[EvidenceRecord]
) -> list[EvidenceRecord]:
    normalized = normalize_text(canonicalize_skill(skill))
    matching = [
        record
        for record in records
        if normalized
        in {normalize_text(canonicalize_skill(value)) for value in record.skills}
        or normalize_text(record.content) == normalized
    ]
    return sorted(
        matching,
        key=lambda record: (
            record.directness != "contextual",
            record.record_type == "resume_skill",
            record.order,
        ),
    )


def _generate_summary_rewrite(
    resume: ParsedResume,
    job_analysis: JobAnalysis,
    matches: list[RequirementMatch],
    records: list[EvidenceRecord],
) -> ProposedRewrite | None:
    useful_matches = {
        match.requirement_id: match
        for match in matches
        if match.match_level == MatchLevel.strong
    }
    selected_skills: list[str] = []
    evidence_ids: list[str] = []
    requirement_ids: list[str] = []
    matched_requirements: list[str] = []
    for requirement in job_analysis.requirements:
        if requirement.id not in useful_matches:
            continue
        if requirement.category not in {
            RequirementCategory.required_skill,
            RequirementCategory.preferred_skill,
            RequirementCategory.tool,
        }:
            continue
        evidence = _skill_evidence(requirement.canonical_name, records)
        evidence = [
            record
            for record in evidence
            if record.directness == "contextual"
            and record.record_type
            in {"experience", "project", "education", "additional"}
        ]
        if not evidence:
            continue
        selected_skills.append(requirement.canonical_name)
        requirement_ids.append(requirement.id)
        matched_requirements.append(requirement.canonical_name)
        for record in evidence:
            if record.id in useful_matches[requirement.id].supporting_evidence_ids:
                evidence_ids.append(record.id)
                break
        else:
            evidence_ids.append(evidence[0].id)
        if len(selected_skills) >= 5:
            break
    if not selected_skills or not evidence_ids:
        summary_evidence = [
            record
            for record in records
            if record.record_type == "summary" and record.verified
        ]
        if not resume.professional_summary or not summary_evidence:
            return None
        return ProposedRewrite(
            id=_rewrite_id(
                resume.id,
                "professional_summary",
                "professional_summary",
                "",
            ),
            change_type="professional_summary",
            section="Professional Summary",
            target_id="professional_summary",
            before=resume.professional_summary,
            after="",
            evidence_ids=[record.id for record in summary_evidence],
            requirement_ids=[],
            matched_requirements=[],
            unmatched_reason=(
                "No strong contextual target-role skill match qualified the "
                "existing summary for inclusion."
            ),
            status=RewriteStatus.pending,
            rationale=(
                "Proposes removing a summary that did not contain evidence "
                "supporting a matched target-role requirement."
            ),
            structured_value={"text": "", "selected": False},
        )
    after = (
        "Professional with verified experience in "
        f"{_human_join(selected_skills)}."
    )
    before = resume.professional_summary or ""
    return ProposedRewrite(
        id=_rewrite_id(
            resume.id, "professional_summary", "professional_summary", after
        ),
        change_type="professional_summary",
        section="Professional Summary",
        target_id="professional_summary",
        before=before,
        after=after,
        evidence_ids=list(dict.fromkeys(evidence_ids)),
        requirement_ids=list(dict.fromkeys(requirement_ids)),
        matched_requirements=list(dict.fromkeys(matched_requirements)),
        status=RewriteStatus.pending,
        rationale="Prioritizes job-relevant skills that have résumé evidence.",
        structured_value={"text": after},
    )


def _generate_skills_rewrite(
    resume: ParsedResume,
    job_analysis: JobAnalysis,
    matches: list[RequirementMatch],
    records: list[EvidenceRecord],
) -> ProposedRewrite | None:
    if not resume.skills:
        return None
    matched_names = [
        match.requirement
        for match in matches
        if match.match_level in {MatchLevel.strong, MatchLevel.partial}
    ]
    normalized_priority = [
        normalize_text(canonicalize_skill(value)) for value in matched_names
    ]
    rank = {value: index for index, value in enumerate(normalized_priority)}
    ordered = sorted(
        enumerate(resume.skills),
        key=lambda pair: (
            rank.get(
                normalize_text(canonicalize_skill(pair[1])),
                len(rank) + pair[0],
            ),
            pair[0],
        ),
    )
    ordered_skills = [skill for _, skill in ordered]
    if ordered_skills == resume.skills:
        return None
    linked_matches = [
        match
        for match in matches
        if match.match_level in {MatchLevel.strong, MatchLevel.partial}
        and normalize_text(canonicalize_skill(match.requirement))
        in {
            normalize_text(canonicalize_skill(skill))
            for skill in ordered_skills
        }
    ]
    if not linked_matches:
        return None
    evidence_ids: list[str] = []
    for skill in ordered_skills:
        evidence = _skill_evidence(skill, records)
        if not evidence:
            return None
        evidence_ids.append(evidence[0].id)
    after = ", ".join(ordered_skills)
    return ProposedRewrite(
        id=_rewrite_id(resume.id, "skills_ordering", "skills", after),
        change_type="skills_ordering",
        section="Skills",
        target_id="skills",
        before=", ".join(resume.skills),
        after=after,
        evidence_ids=list(dict.fromkeys(evidence_ids)),
        requirement_ids=list(
            dict.fromkeys(match.requirement_id for match in linked_matches)
        ),
        matched_requirements=list(
            dict.fromkeys(match.requirement for match in linked_matches)
        ),
        status=RewriteStatus.pending,
        rationale="Moves evidenced, job-relevant skills earlier without adding skills.",
        structured_value={"skills": ordered_skills},
    )


def _ranked_evidence_ids(matches: list[RequirementMatch]) -> list[str]:
    ids: list[str] = []
    for level in (MatchLevel.strong, MatchLevel.partial):
        for match in matches:
            if match.match_level != level:
                continue
            for evidence_id in match.supporting_evidence_ids:
                if evidence_id not in ids:
                    ids.append(evidence_id)
    return ids


def _relevance_tokens(value: str) -> set[str]:
    result: set[str] = set()
    for token in re.findall(r"[a-z0-9+#]+", normalize_text(value)):
        normalized = _normalized_claim_word(token)
        if (
            len(token) > 2
            and token not in RELEVANCE_STOPWORDS
            and normalized not in RELEVANCE_STOPWORDS
        ):
            result.add(normalized)
    return result


def _contextual_fallback(
    bullets,
    bullet_records: dict[str, EvidenceRecord],
    matches: list[RequirementMatch],
) -> tuple[Any, EvidenceRecord] | None:
    """Choose one truthful fallback without claiming it matches the job."""

    candidates = [
        (bullet, bullet_records.get(bullet.id))
        for bullet in bullets
        if bullet_records.get(bullet.id) is not None
    ]
    if not candidates:
        return None
    job_tokens = {
        token
        for match in matches
        for token in _relevance_tokens(match.requirement)
    }
    job_soft_skills = {
        normalize_text(match.requirement)
        for match in matches
        if match.category == RequirementCategory.soft_skill
    }
    job_technical_skills = {
        normalize_text(canonicalize_skill(match.requirement))
        for match in matches
        if match.category
        in {
            RequirementCategory.required_skill,
            RequirementCategory.preferred_skill,
            RequirementCategory.tool,
        }
    }

    def score(candidate) -> tuple[int, int, int, int]:
        bullet, record = candidate
        token_overlap = len(_relevance_tokens(record.content) & job_tokens)
        soft_overlap = len(
            {
                normalize_text(value)
                for value in extract_soft_skills(record.content)
            }
            & job_soft_skills
        )
        unmatched_technical = sum(
            normalize_text(canonicalize_skill(skill))
            not in job_technical_skills
            for skill in record.skills
        )
        overlap = token_overlap + soft_overlap
        return (
            int(overlap > 0),
            overlap,
            -unmatched_technical,
            -bullet.order,
        )

    bullet, record = max(candidates, key=score)
    return bullet, record


def _generate_bullet_rewrites(
    resume: ParsedResume,
    matches: list[RequirementMatch],
    records: list[EvidenceRecord],
) -> list[ProposedRewrite]:
    lookup = _record_lookup(records)
    bullet_lookup = {
        bullet.id: bullet
        for experience in resume.experience
        for bullet in experience.bullets
    }
    bullet_records = {
        str(record.metadata.get("bullet_id") or record.source_id): record
        for record in records
        if record.record_type == "experience"
        and record.metadata.get("kind") == "bullet"
    }
    result: list[ProposedRewrite] = []
    selected_bullet_ids: set[str] = set()
    matches_by_evidence: dict[str, list[RequirementMatch]] = defaultdict(list)
    for match in matches:
        if match.match_level not in {MatchLevel.strong, MatchLevel.partial}:
            continue
        for evidence_id in match.supporting_evidence_ids:
            matches_by_evidence[evidence_id].append(match)
    for rank, evidence_id in enumerate(_ranked_evidence_ids(matches)):
        record = lookup.get(evidence_id)
        if (
            record is None
            or record.record_type != "experience"
            or record.metadata.get("kind") != "bullet"
        ):
            continue
        bullet_id = str(record.metadata.get("bullet_id") or record.source_id)
        bullet = bullet_lookup.get(bullet_id)
        if bullet is None or bullet_id in selected_bullet_ids:
            continue
        selected_bullet_ids.add(bullet_id)
        after = _polish_existing_fact(bullet.text)
        linked_matches = matches_by_evidence.get(record.id, [])
        if not linked_matches:
            continue
        result.append(
            ProposedRewrite(
                id=_rewrite_id(
                    resume.id, "experience_bullet", bullet.id, after
                ),
                change_type="experience_bullet",
                section="Experience",
                target_id=bullet.id,
                before=bullet.text,
                after=after,
                evidence_ids=[record.id],
                requirement_ids=list(
                    dict.fromkeys(
                        match.requirement_id for match in linked_matches
                    )
                ),
                matched_requirements=list(
                    dict.fromkeys(
                        match.requirement for match in linked_matches
                    )
                ),
                status=RewriteStatus.pending,
                rationale="Selects a job-relevant existing accomplishment and applies only grammatical cleanup.",
                structured_value={
                    "text": after,
                    "selected": True,
                    "selection_basis": "matched_requirement",
                    "rank": rank,
                    "entry_id": record.metadata.get("entry_id"),
                },
            )
        )
        if len(result) >= 8:
            break

    # Never create an experience skeleton. If an employer has no matched
    # bullet, retain one truthful contextual fallback without implying that it
    # supports a job requirement.
    for experience in resume.experience:
        if any(
            bullet.id in selected_bullet_ids
            for bullet in experience.bullets
        ):
            continue
        fallback = _contextual_fallback(
            experience.bullets, bullet_records, matches
        )
        if fallback is None:
            continue
        bullet, record = fallback
        selected_bullet_ids.add(bullet.id)
        after = _polish_existing_fact(bullet.text)
        result.append(
            ProposedRewrite(
                id=_rewrite_id(
                    resume.id, "experience_bullet", bullet.id, after
                ),
                change_type="experience_bullet",
                section="Experience",
                target_id=bullet.id,
                before=bullet.text,
                after=after,
                evidence_ids=[record.id],
                requirement_ids=[],
                matched_requirements=[],
                unmatched_reason=(
                    "Retained as a truthful contextual fallback because no "
                    "generated match selected another bullet for this "
                    "experience entry; it is not claimed as job support."
                ),
                status=RewriteStatus.pending,
                rationale=(
                    "Retains one contextual source bullet so the employer "
                    "entry remains readable without implying a requirement match."
                ),
                structured_value={
                    "text": after,
                    "selected": True,
                    "selection_basis": "contextual_fallback",
                    "rank": len(result),
                    "entry_id": record.metadata.get("entry_id"),
                },
            )
        )

    # Removal is its own evidence-linked proposal.  The master content remains
    # intact unless this exact proposal is validated and approved.
    removal_rank = len(result)
    for experience in resume.experience:
        for bullet in experience.bullets:
            if bullet.id in selected_bullet_ids:
                continue
            record = bullet_records.get(bullet.id)
            if record is None:
                continue
            result.append(
                ProposedRewrite(
                    id=_rewrite_id(
                        resume.id, "experience_bullet", bullet.id, ""
                    ),
                    change_type="experience_bullet",
                    section="Experience",
                    target_id=bullet.id,
                    before=bullet.text,
                    after="",
                    evidence_ids=[record.id],
                    requirement_ids=[],
                    matched_requirements=[],
                    unmatched_reason=(
                        "No generated strong or partial requirement match "
                        "cited this evidence record."
                    ),
                    status=RewriteStatus.pending,
                    rationale=(
                        "Proposes removing an experience bullet that did not "
                        "support a matched target-role requirement."
                    ),
                    structured_value={
                        "text": "",
                        "selected": False,
                        "selection_basis": "unmatched_removal",
                        "rank": removal_rank,
                        "entry_id": record.metadata.get("entry_id"),
                    },
                )
            )
            removal_rank += 1
    return result


def _generate_project_rewrite(
    resume: ParsedResume,
    matches: list[RequirementMatch],
    records: list[EvidenceRecord],
) -> ProposedRewrite | None:
    if not resume.projects:
        return None
    lookup = _record_lookup(records)
    ranked_projects: list[str] = []
    evidence_ids: list[str] = []
    requirement_ids: list[str] = []
    matched_requirements: list[str] = []
    matches_by_evidence: dict[str, list[RequirementMatch]] = defaultdict(list)
    for match in matches:
        if match.match_level not in {MatchLevel.strong, MatchLevel.partial}:
            continue
        for evidence_id in match.supporting_evidence_ids:
            matches_by_evidence[evidence_id].append(match)
    for evidence_id in _ranked_evidence_ids(matches):
        record = lookup.get(evidence_id)
        if record is None or record.record_type != "project":
            continue
        project_id = record.metadata.get("project_id")
        if project_id and project_id not in ranked_projects:
            ranked_projects.append(str(project_id))
        if project_id and evidence_id not in evidence_ids:
            evidence_ids.append(evidence_id)
        if project_id:
            for match in matches_by_evidence.get(evidence_id, []):
                requirement_ids.append(match.requirement_id)
                matched_requirements.append(match.requirement)
    project_by_id = {project.id: project for project in resume.projects}
    ordered_names = [project_by_id[value].name for value in ranked_projects]
    # Reference every affected project's source record. This supports both the
    # retained names and an explicit, independently approvable removal.
    for project_id in project_by_id:
        if any(
            lookup[evidence_id].metadata.get("project_id") == project_id
            and lookup[evidence_id].metadata.get("kind") == "header"
            for evidence_id in evidence_ids
            if evidence_id in lookup
        ):
            continue
        header = next(
            (
                record
                for record in records
                if record.record_type == "project"
                and record.metadata.get("project_id") == project_id
                and record.metadata.get("kind") == "header"
            ),
            None,
        )
        if header:
            evidence_ids.append(header.id)
    if not evidence_ids:
        return None
    original_ids = [project.id for project in resume.projects]
    if ranked_projects == original_ids:
        return None
    after = ", ".join(ordered_names)
    return ProposedRewrite(
        id=_rewrite_id(
            resume.id, "project_selection_ordering", "projects", after
        ),
        change_type="project_selection_ordering",
        section="Projects",
        target_id="projects",
        before=", ".join(project.name for project in resume.projects),
        after=after,
        evidence_ids=evidence_ids,
        requirement_ids=list(dict.fromkeys(requirement_ids)),
        matched_requirements=list(dict.fromkeys(matched_requirements)),
        unmatched_reason=(
            (
                "Projects omitted from selected_project_ids were not cited by "
                "a generated strong or partial requirement match."
            )
            if len(ranked_projects) < len(project_by_id)
            else None
        ),
        status=RewriteStatus.pending,
        rationale=(
            (
                "Selects and orders only projects with evidence supporting a "
                "matched target-role requirement."
            )
            if ranked_projects
            else (
                "Proposes removing projects that did not support a matched "
                "target-role requirement."
            )
        ),
        structured_value={
            "project_ids": ranked_projects,
            "selected_project_ids": ranked_projects,
        },
    )


def _claim_tokens(value: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9+#.%$]+", value)


def _normalized_claim_word(value: str) -> str:
    word = value.casefold().strip(".,%$")
    if word in WRITTEN_NUMBER_VALUES:
        return WRITTEN_NUMBER_VALUES[word]
    for suffix in ("ization", "ations", "ation", "ments", "ment", "ingly", "ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            word = word[: -len(suffix)]
            break
    equivalents = {
        "built": "build",
        "creat": "create",
        "develop": "develop",
        "design": "design",
        "automat": "automate",
        "analyz": "analyze",
        "analys": "analyze",
    }
    return equivalents.get(word, word)


def _number_tokens(
    value: str,
) -> list[tuple[str, tuple[str, str, str, str]]]:
    """Return displayed numbers and exact semantic tokens.

    Currency and percent markers are part of the claim. Exact token matching
    prevents a value such as ``6`` from being accepted merely because the
    evidence contains ``60``.
    """
    tokens: list[tuple[str, tuple[str, str, str, str]]] = []
    for match in re.finditer(
        r"(?<![A-Za-z0-9])(?P<comparator>>=|<=|>|<|≥|≤)?"
        r"(?P<currency>[$£€])?(?P<number>\d+(?:[.,]\d+)?)"
        r"(?P<plus>\+?)(?P<percent>%?)",
        value,
    ):
        displayed = match.group(0)
        number = match.group("number").replace(",", "")
        tokens.append(
            (
                displayed,
                (
                    match.group("comparator") or "",
                    match.group("currency") or "",
                    number,
                    (match.group("plus") or "") + match.group("percent"),
                ),
            )
        )
    return tokens


def _record_supports_statement(
    statement: str, record: EvidenceRecord
) -> bool:
    """Conservatively require one record to support an arbitrary sentence."""
    corpus = record.content + " " + " ".join(record.skills)
    corpus_words = {
        _normalized_claim_word(word) for word in _claim_tokens(corpus)
    }
    claim_words = {
        _normalized_claim_word(word)
        for word in _claim_tokens(statement)
        if (
            word.casefold().strip(".,%$") not in GENERIC_CLAIM_WORDS
            and not re.fullmatch(
                r"\d+(?:[.,]\d+)?", word.casefold().strip(".,%$")
            )
            and (
                len(word.casefold().strip(".,%$")) > 2
                or any(character.isdigit() for character in word)
            )
        )
    }
    statement_numbers = {token for _, token in _number_tokens(statement)}
    corpus_numbers = {token for _, token in _number_tokens(corpus)}
    return claim_words <= corpus_words and statement_numbers <= corpus_numbers


def validate_rewrite(
    rewrite: ProposedRewrite, evidence_records: list[EvidenceRecord]
) -> ValidationResult:
    lookup = _record_lookup(evidence_records)
    missing_ids = [
        evidence_id
        for evidence_id in rewrite.evidence_ids
        if evidence_id not in lookup
    ]
    unverified_ids = [
        evidence_id
        for evidence_id in rewrite.evidence_ids
        if evidence_id in lookup and not lookup[evidence_id].verified
    ]
    errors: list[str] = []
    unsupported: list[str] = []
    if missing_ids:
        errors.append(
            "Referenced evidence was not found: " + ", ".join(missing_ids)
        )
    if unverified_ids:
        errors.append(
            "Referenced evidence is not verified: " + ", ".join(unverified_ids)
        )
    referenced = [
        lookup[evidence_id]
        for evidence_id in rewrite.evidence_ids
        if evidence_id in lookup and lookup[evidence_id].verified
    ]
    if not referenced:
        errors.append("The statement has no verified supporting evidence.")
        return ValidationResult(
            rewrite_id=rewrite.id,
            valid=False,
            unsupported_fragments=[],
            errors=errors,
        )

    corpus = " ".join(
        [
            record.content + " " + " ".join(record.skills)
            for record in referenced
        ]
    )
    corpus_normalized = normalize_text(corpus)

    if rewrite.change_type in {"professional_summary", "experience_bullet"}:
        structured_text = rewrite.structured_value.get("text")
        if structured_text is not None and str(structured_text) != rewrite.after:
            errors.append(
                "structured_value.text must exactly match the validated after text."
            )
        if rewrite.change_type == "experience_bullet":
            selection = rewrite.structured_value.get("selected")
            is_removal = selection is False
            if "selected" in rewrite.structured_value and not isinstance(
                selection, bool
            ):
                errors.append(
                    "structured_value.selected must be a boolean when supplied."
                )
            if is_removal and rewrite.after.strip():
                errors.append(
                    "An unselected experience bullet must have empty after text."
                )
            if not is_removal and not rewrite.after.strip():
                errors.append(
                    "Empty experience-bullet text requires selected=false."
                )
            target_records = [
                record
                for record in referenced
                if record.record_type == "experience"
                and str(record.metadata.get("bullet_id") or record.source_id)
                == rewrite.target_id
            ]
            if not target_records:
                errors.append(
                    "Experience-bullet evidence does not belong to the target bullet."
                )
            else:
                if len(target_records) != len(referenced):
                    errors.append(
                        "Experience-bullet rewrites may reference only their "
                        "target bullet evidence."
                    )
                if not any(
                    record.content.strip() == rewrite.before.strip()
                    for record in target_records
                ):
                    errors.append(
                        "The original bullet text does not match its referenced evidence."
                    )
                if not is_removal:
                    if not any(
                        _record_supports_statement(rewrite.after, record)
                        for record in target_records
                    ):
                        errors.append(
                            "The rewritten bullet is not supported by its target evidence."
                        )
                    before_words = {
                        word.casefold().strip(".,:;")
                        for word in _claim_tokens(rewrite.before)
                    }
                    after_words = {
                        word.casefold().strip(".,:;")
                        for word in _claim_tokens(rewrite.after)
                    }
                    dropped_qualifiers = (
                        before_words & OWNERSHIP_QUALIFIERS
                    ) - after_words
                    if dropped_qualifiers:
                        errors.append(
                            "The rewrite removes an ownership qualifier from the "
                            "source bullet: "
                            + ", ".join(sorted(dropped_qualifiers))
                        )
                    if contains_negation(rewrite.before) != contains_negation(
                        rewrite.after
                    ):
                        errors.append(
                            "The rewrite changes or removes the source bullet's negation."
                        )
                corpus = " ".join(
                    record.content + " " + " ".join(record.skills)
                    for record in target_records
                )
                corpus_normalized = normalize_text(corpus)
        elif rewrite.change_type == "professional_summary":
            selection = rewrite.structured_value.get("selected")
            is_removal = selection is False
            if "selected" in rewrite.structured_value and not isinstance(
                selection, bool
            ):
                errors.append(
                    "structured_value.selected must be a boolean when supplied."
                )
            if is_removal and rewrite.after.strip():
                errors.append(
                    "An unselected professional summary must have empty after text."
                )
            if not is_removal and not rewrite.after.strip():
                errors.append(
                    "Empty professional-summary text requires selected=false."
                )
            is_safe_skill_summary = bool(
                re.fullmatch(
                    r"Professional with verified experience in .+\.",
                    rewrite.after.strip(),
                    re.I,
                )
            )
            if is_removal:
                if any(record.record_type != "summary" for record in referenced):
                    errors.append(
                        "Summary removal may reference only summary evidence."
                    )
                if not any(
                    record.content.strip() in rewrite.before.strip()
                    for record in referenced
                ):
                    errors.append(
                        "The original summary does not match its referenced evidence."
                    )
            elif is_safe_skill_summary:
                supported_skills = {
                    normalize_text(canonicalize_skill(skill))
                    for record in referenced
                    for skill in record.skills
                    if record.directness == "contextual"
                    and record.record_type != "resume_skill"
                }
                suffix = re.sub(
                    r"^Professional with verified experience in\s+|\.$",
                    "",
                    rewrite.after.strip(),
                    flags=re.I,
                )
                claimed_skills = _split_human_list(suffix)
                unsupported_summary_items = [
                    item
                    for item in claimed_skills
                    if normalize_text(canonicalize_skill(item))
                    not in supported_skills
                ]
                if any(
                    record.directness != "contextual"
                    or record.record_type == "resume_skill"
                    for record in referenced
                ):
                    errors.append(
                        "A verified-experience summary requires contextual evidence."
                    )
                if not claimed_skills or unsupported_summary_items:
                    errors.append(
                        "The verified-experience summary must contain only "
                        "canonical skills supported by contextual evidence."
                    )
            elif not any(
                _record_supports_statement(rewrite.after, record)
                for record in referenced
            ):
                errors.append(
                    "The summary combines claims that no single evidence record supports."
                )
    elif rewrite.change_type == "skills_ordering":
        structured_skills = rewrite.structured_value.get("skills")
        if structured_skills is not None:
            if not isinstance(structured_skills, list) or not all(
                isinstance(value, str) for value in structured_skills
            ):
                errors.append("structured_value.skills must be a list of strings.")
            else:
                structured_text = ", ".join(
                    value.strip() for value in structured_skills if value.strip()
                )
                if normalize_text(structured_text) != normalize_text(rewrite.after):
                    errors.append(
                        "structured_value.skills must exactly represent the validated after text."
                    )
    elif rewrite.change_type == "project_selection_ordering":
        project_ids = rewrite.structured_value.get(
            "selected_project_ids",
            rewrite.structured_value.get("project_ids"),
        )
        if project_ids is not None:
            if not isinstance(project_ids, list):
                errors.append(
                    "structured project IDs must be supplied as a list."
                )
            else:
                normalized_project_ids = [
                    str(project_id) for project_id in project_ids
                ]
                if len(set(normalized_project_ids)) != len(
                    normalized_project_ids
                ):
                    errors.append(
                        "Project selection contains duplicate project IDs."
                    )
                if any(
                    record.record_type != "project" for record in referenced
                ):
                    errors.append(
                        "Project selection may reference only project evidence."
                    )
                supported_project_ids = {
                    str(record.metadata.get("project_id"))
                    for record in referenced
                    if record.record_type == "project"
                    and record.metadata.get("project_id")
                }
                unsupported_project_ids = [
                    project_id
                    for project_id in normalized_project_ids
                    if project_id not in supported_project_ids
                ]
                if unsupported_project_ids:
                    errors.append(
                        "Project selection contains IDs without referenced evidence: "
                        + ", ".join(unsupported_project_ids)
                    )

    corpus_numbers = {token for _, token in _number_tokens(corpus)}
    for displayed, token in _number_tokens(rewrite.after):
        if token not in corpus_numbers:
            unsupported.append(displayed)

    years_claims = re.findall(
        r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
        r"\s+(?:\+?\s*)?(?:years?|yrs?)\b",
        rewrite.after,
        re.I,
    )
    for claim in years_claims:
        if normalize_text(claim) not in corpus_normalized:
            unsupported.append(claim)

    corpus_skills = {
        normalize_text(canonicalize_skill(skill))
        for record in referenced
        for skill in record.skills
    }
    for skill in extract_known_skills(rewrite.after):
        normalized_skill = normalize_text(canonicalize_skill(skill))
        if (
            normalized_skill not in corpus_skills
            and normalized_skill not in corpus_normalized
        ):
            unsupported.append(skill)

    after_words = _claim_tokens(rewrite.after)
    corpus_words = {
        _normalized_claim_word(word) for word in _claim_tokens(corpus)
    }
    for word in after_words:
        normalized = _normalized_claim_word(word)
        raw = word.casefold().strip(".,%$")
        if (
            not normalized
            or raw in GENERIC_CLAIM_WORDS
            or re.fullmatch(r"\d+(?:[.,]\d+)?", raw)
            or (len(raw) <= 2 and not any(character.isdigit() for character in raw))
            or normalized in corpus_words
        ):
            continue
        # Technologies and quantified claims are reported with their readable
        # phrase above. Other absent content words identify unsupported wording.
        if not any(raw in value.casefold() for value in unsupported):
            unsupported.append(word)

    for word in after_words:
        raw = word.casefold().strip(".,%$")
        if raw in QUALIFICATION_WORDS and raw not in corpus_normalized:
            if word not in unsupported:
                unsupported.append(word)

    unsupported = list(dict.fromkeys(unsupported))
    if unsupported:
        errors.append(
            "Unsupported claim portion(s): " + ", ".join(unsupported)
        )
    return ValidationResult(
        rewrite_id=rewrite.id,
        valid=not errors,
        unsupported_fragments=unsupported,
        errors=errors,
    )


def generate_rewrites(
    resume: ParsedResume,
    job_analysis: JobAnalysis,
    matches: list[RequirementMatch],
    evidence_records: list[EvidenceRecord],
) -> RewritesGenerateResponse:
    proposed: list[ProposedRewrite] = []
    summary = _generate_summary_rewrite(
        resume, job_analysis, matches, evidence_records
    )
    if summary:
        proposed.append(summary)
    skills = _generate_skills_rewrite(
        resume, job_analysis, matches, evidence_records
    )
    if skills:
        proposed.append(skills)
    proposed.extend(_generate_bullet_rewrites(resume, matches, evidence_records))
    projects = _generate_project_rewrite(resume, matches, evidence_records)
    if projects:
        proposed.append(projects)

    accepted: list[ProposedRewrite] = []
    rejected: list[ProposedRewrite] = []
    for rewrite in proposed:
        result = validate_rewrite(rewrite, evidence_records)
        updated = rewrite.model_copy(update={"validation": result})
        if result.valid:
            accepted.append(updated)
        else:
            rejected.append(updated)
    return RewritesGenerateResponse(
        rewrites=accepted,
        rejected_rewrites=rejected,
    )


def validate_rewrites(
    rewrites: list[ProposedRewrite],
    evidence_records: list[EvidenceRecord],
) -> tuple[list[ValidationResult], list[ProposedRewrite]]:
    results: list[ValidationResult] = []
    updated: list[ProposedRewrite] = []
    for rewrite in rewrites:
        result = validate_rewrite(rewrite, evidence_records)
        results.append(result)
        updated.append(rewrite.model_copy(update={"validation": result}))
    return results, updated


def approved_rewrites(
    rewrites: list[ProposedRewrite],
    approved_rewrite_ids: list[str] | None = None,
) -> list[ProposedRewrite]:
    approved_ids = set(approved_rewrite_ids or [])
    if approved_ids:
        return [
            rewrite
            for rewrite in rewrites
            if rewrite.id in approved_ids and rewrite.status != RewriteStatus.rejected
        ]
    return [
        rewrite
        for rewrite in rewrites
        if rewrite.status == RewriteStatus.approved
    ]


def apply_approved_rewrites(
    resume: ParsedResume,
    rewrites: list[ProposedRewrite],
    approved_rewrite_ids: list[str] | None = None,
) -> ParsedResume:
    tailored = resume.model_copy(deep=True)
    selected = approved_rewrites(rewrites, approved_rewrite_ids)
    for rewrite in selected:
        if rewrite.validation is None or not rewrite.validation.valid:
            continue
        if rewrite.change_type == "professional_summary":
            tailored.professional_summary = rewrite.after
        elif rewrite.change_type == "skills_ordering":
            values = [
                value.strip()
                for value in rewrite.after.split(",")
                if value.strip()
            ]
            authoritative = {
                normalize_text(canonicalize_skill(skill)): skill
                for skill in tailored.skills
            }
            normalized_values = [
                normalize_text(canonicalize_skill(value)) for value in values
            ]
            if (
                len(set(normalized_values)) == len(normalized_values)
                and all(value in authoritative for value in normalized_values)
            ):
                tailored.skills = [
                    authoritative[value] for value in normalized_values
                ]
        elif rewrite.change_type == "experience_bullet":
            for entry in tailored.experience:
                if (
                    rewrite.structured_value.get("selected") is False
                    and not rewrite.after.strip()
                ):
                    if (
                        len(entry.bullets) > 1
                        and any(
                            bullet.id == rewrite.target_id
                            for bullet in entry.bullets
                        )
                    ):
                        entry.bullets = [
                            bullet
                            for bullet in entry.bullets
                            if bullet.id != rewrite.target_id
                        ]
                        for order, bullet in enumerate(entry.bullets):
                            bullet.order = order
                else:
                    for bullet in entry.bullets:
                        if bullet.id == rewrite.target_id:
                            bullet.text = rewrite.after
        elif rewrite.change_type == "project_selection_ordering":
            project_ids = rewrite.structured_value.get(
                "selected_project_ids",
                rewrite.structured_value.get("project_ids"),
            )
            if isinstance(project_ids, list):
                by_id = {project.id: project for project in tailored.projects}
                normalized_ids = [str(project_id) for project_id in project_ids]
                if (
                    len(set(normalized_ids)) == len(normalized_ids)
                    and all(project_id in by_id for project_id in normalized_ids)
                ):
                    tailored.projects = [
                        by_id[project_id] for project_id in normalized_ids
                    ]
                    for order, project in enumerate(tailored.projects):
                        project.order = order
    return tailored
