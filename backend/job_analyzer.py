from __future__ import annotations

import hashlib
import re

from .resume_parser import stable_id
from .schemas import (
    JobAnalysis,
    JobAnalyzeRequest,
    JobRequirement,
    RequirementCategory,
)
from .taxonomy import (
    SKILL_ALIASES,
    SOFT_SKILL_ALIASES,
    canonicalize_skill,
    contains_phrase,
    extract_known_skills,
    extract_soft_skills,
    normalize_text,
    unique_casefold,
)


SECTION_HEADINGS = {
    "responsibilities": "responsibilities",
    "key responsibilities": "responsibilities",
    "what you will do": "responsibilities",
    "what you'll do": "responsibilities",
    "duties": "responsibilities",
    "required qualifications": "required",
    "minimum qualifications": "required",
    "requirements": "required",
    "qualifications": "required",
    "what you bring": "required",
    "preferred qualifications": "preferred",
    "preferred": "preferred",
    "nice to have": "preferred",
    "nice-to-have": "preferred",
    "bonus": "preferred",
    "education": "education",
    "experience": "experience",
}

PREFERRED_MARKERS = (
    "preferred",
    "nice to have",
    "nice-to-have",
    "bonus",
    "a plus",
    "ideally",
    "desired",
)
STRONG_MARKERS = (
    "required",
    "must",
    "essential",
    "strong",
    "demonstrated",
    "proven",
    "expert",
)

EDUCATION_RE = re.compile(
    r"[^.!?\n]*(?:associate(?:'s)?|bachelor(?:'s)?|master(?:'s)?|doctorate|"
    r"ph\.?d\.?|b\.?s\.?|b\.?a\.?|m\.?s\.?|m\.?a\.?|mba|degree)[^.!?\n]*",
    re.I,
)
EXPERIENCE_RE = re.compile(
    r"[^.!?\n]*\b(?:\d+\s*(?:\+|plus)?\s*(?:years?|yrs?)|"
    r"(?:one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:years?|yrs?))"
    r"[^.!?\n]*",
    re.I,
)
SKILL_PATTERN_RE = re.compile(
    r"(?:experience|proficiency|proficient|knowledge|expertise|skilled|familiarity)"
    r"\s+(?:working\s+)?(?:with|in|of)?\s*([^.;\n]+)",
    re.I,
)


def _clean_line(value: str) -> str:
    return re.sub(r"^\s*(?:[•▪◦*]|[-–—]|\d+[.)])\s*", "", value).strip()


def _split_sentences(value: str) -> list[str]:
    return [
        _clean_line(item)
        for item in re.split(r"(?<=[.!?])\s+|\n+", value)
        if _clean_line(item)
    ]


def _sectioned_lines(description: str) -> list[tuple[str | None, str]]:
    result: list[tuple[str | None, str]] = []
    current_section: str | None = None
    for raw_line in description.replace("\r", "").split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        normalized = re.sub(r"\s+", " ", line.rstrip(":")).casefold()
        if normalized in SECTION_HEADINGS:
            current_section = SECTION_HEADINGS[normalized]
            continue
        result.append((current_section, _clean_line(line)))
    return result


def _extract_title(description: str, provided: str | None) -> str | None:
    if provided and provided.strip():
        return provided.strip()
    labeled = re.search(
        r"(?im)^\s*(?:job\s+)?title\s*:\s*(.+?)\s*$", description
    )
    if labeled:
        return labeled.group(1).strip()
    for raw_line in description.splitlines():
        line = _clean_line(raw_line)
        normalized = line.rstrip(":").casefold()
        if (
            line
            and normalized not in SECTION_HEADINGS
            and len(line) <= 100
            and not line.endswith((".", ";"))
            and not re.search(r"\b(?:we are|seeking|looking for|about)\b", line, re.I)
        ):
            return line
    return None


def _extract_company(description: str, provided: str | None) -> str | None:
    if provided and provided.strip():
        return provided.strip()
    labeled = re.search(r"(?im)^\s*company\s*:\s*(.+?)\s*$", description)
    if labeled:
        return labeled.group(1).strip()
    at_match = re.search(
        r"\b(?:join|role|position|opportunity)\s+(?:us\s+)?at\s+"
        r"([A-Z][A-Za-z0-9&.' -]{1,60}?)(?=[,.;]|\s+(?:as|is|we|to)\b)",
        description,
    )
    if at_match:
        return at_match.group(1).strip()
    nonempty = [_clean_line(line) for line in description.splitlines() if _clean_line(line)]
    detected_title = _extract_title(description, None)
    if len(nonempty) >= 2 and detected_title == nonempty[0]:
        candidate = nonempty[1].strip()
        normalized = candidate.rstrip(":").casefold()
        if (
            normalized not in SECTION_HEADINGS
            and len(candidate) <= 80
            and not candidate.endswith((".", ";"))
            and not re.search(
                r"\b(?:we are|seeking|looking for|responsible|required|experience)\b",
                candidate,
                re.I,
            )
        ):
            return candidate
    return None


def _context_map(description: str, names: list[str]) -> dict[str, list[str]]:
    sentences = _split_sentences(description)
    return {
        name: [sentence for sentence in sentences if contains_phrase(sentence, name)]
        for name in names
    }


def _extract_explicit_skill_candidates(description: str) -> list[str]:
    candidates: list[str] = []
    generic = {
        "a",
        "an",
        "cd",
        "ci",
        "the",
        "related field",
        "relevant field",
        "similar role",
        "this role",
        "teams",
        "stakeholders",
    }
    for match in SKILL_PATTERN_RE.finditer(description):
        phrase = re.split(
            r"\b(?:and the ability|while|who|that|to build|to manage)\b",
            match.group(1),
            maxsplit=1,
            flags=re.I,
        )[0]
        for part in re.split(r"\s*(?:,|/|;|\band\b|\bor\b)\s*", phrase, flags=re.I):
            cleaned = part.strip(" .:()")
            recognized_within = extract_known_skills(cleaned)
            phrase_like = bool(
                re.search(
                    r"\b(?:ability|building|communicating|creating|developing|"
                    r"including|managing|related|similar|such as|etc)\b",
                    cleaned,
                    re.I,
                )
            )
            if (
                cleaned
                and 1 <= len(cleaned.split()) <= 3
                and cleaned.casefold() not in generic
                and not re.search(r"\b\d+\s+years?\b", cleaned, re.I)
                and not phrase_like
                and not recognized_within
            ):
                candidates.append(canonicalize_skill(cleaned))
    return unique_casefold(candidates)


def _extract_responsibilities(
    sectioned: list[tuple[str | None, str]], description: str
) -> list[str]:
    result: list[str] = []
    for section, line in sectioned:
        if section == "responsibilities":
            result.extend(_split_sentences(line))
    if result:
        return unique_casefold(result)
    action_pattern = re.compile(
        r"^(?:build|create|develop|design|manage|maintain|lead|analyze|analyse|"
        r"support|collaborate|communicate|deliver|implement|monitor|automate|"
        r"document|translate|coordinate|ensure|drive)\b",
        re.I,
    )
    for sentence in _split_sentences(description):
        if action_pattern.search(sentence):
            result.append(sentence)
    return unique_casefold(result)


def _requirement_occurrences(description: str, name: str) -> int:
    aliases = (name,)
    canonical = canonicalize_skill(name)
    if canonical in SKILL_ALIASES:
        aliases = (canonical, *SKILL_ALIASES[canonical])
    counts = [
        len(
            re.findall(
                rf"(?<![a-z0-9+#]){re.escape(normalize_text(alias))}(?![a-z0-9+#])",
                normalize_text(description),
            )
        )
        for alias in aliases
    ]
    return max(counts, default=1) or 1


def _make_requirement(
    analysis_id: str,
    text: str,
    canonical_name: str,
    category: RequirementCategory,
    required: bool,
    description: str,
    contexts: list[str] | None = None,
) -> JobRequirement:
    occurrences = _requirement_occurrences(description, canonical_name)
    contexts = contexts or [
        sentence
        for sentence in _split_sentences(description)
        if contains_phrase(sentence, canonical_name)
    ]
    emphasized = occurrences >= 2 or any(
        marker in context.casefold()
        for context in contexts
        for marker in STRONG_MARKERS
    )
    priority = "high" if required and emphasized else "medium" if required else "low"
    return JobRequirement(
        id=stable_id("REQ", analysis_id, category.value, canonical_name),
        text=text,
        canonical_name=canonical_name,
        category=category,
        required=required,
        priority=priority,
        occurrences=occurrences,
        contexts=contexts[:5],
    )


def analyze_job(request: JobAnalyzeRequest) -> JobAnalysis:
    description = request.description.strip()
    analysis_id = "JOB-" + hashlib.sha256(
        description.encode("utf-8")
    ).hexdigest()[:12].upper()
    sectioned = _sectioned_lines(description)
    known_skills = extract_known_skills(description)
    explicit_skills = _extract_explicit_skill_candidates(description)
    all_skills = unique_casefold([*known_skills, *explicit_skills])

    context_map = _context_map(description, all_skills)
    preferred_skills: list[str] = []
    required_skills: list[str] = []
    for skill in all_skills:
        contexts = context_map.get(skill, [])
        section_contexts = [
            section
            for section, line in sectioned
            if contains_phrase(line, skill)
        ]
        preferred = bool(contexts) and all(
            any(marker in context.casefold() for marker in PREFERRED_MARKERS)
            for context in contexts
        )
        if section_contexts and all(section == "preferred" for section in section_contexts):
            preferred = True
        if preferred:
            preferred_skills.append(skill)
        else:
            required_skills.append(skill)

    responsibilities = _extract_responsibilities(sectioned, description)
    education_requirements = unique_casefold(
        match.group(0) for match in EDUCATION_RE.finditer(description)
    )
    experience_requirements = unique_casefold(
        match.group(0) for match in EXPERIENCE_RE.finditer(description)
    )
    soft_skills = extract_soft_skills(description)
    tools = unique_casefold([*known_skills, *explicit_skills])

    requirements: list[JobRequirement] = []
    for skill in required_skills:
        contexts = context_map.get(skill, [])
        requirements.append(
            _make_requirement(
                analysis_id,
                skill,
                canonicalize_skill(skill),
                RequirementCategory.required_skill,
                True,
                description,
                contexts,
            )
        )
    for skill in preferred_skills:
        contexts = context_map.get(skill, [])
        requirements.append(
            _make_requirement(
                analysis_id,
                skill,
                canonicalize_skill(skill),
                RequirementCategory.preferred_skill,
                False,
                description,
                contexts,
            )
        )
    for responsibility in responsibilities:
        requirements.append(
            _make_requirement(
                analysis_id,
                responsibility,
                responsibility,
                RequirementCategory.responsibility,
                True,
                description,
                [responsibility],
            )
        )
    for value in education_requirements:
        requirements.append(
            _make_requirement(
                analysis_id,
                value,
                value,
                RequirementCategory.education,
                True,
                description,
                [value],
            )
        )
    for value in experience_requirements:
        requirements.append(
            _make_requirement(
                analysis_id,
                value,
                value,
                RequirementCategory.experience,
                True,
                description,
                [value],
            )
        )
    for value in soft_skills:
        requirements.append(
            _make_requirement(
                analysis_id,
                value,
                value,
                RequirementCategory.soft_skill,
                True,
                description,
                context_map.get(value, []),
            )
        )

    emphasized = unique_casefold(
        requirement.canonical_name
        for requirement in requirements
        if requirement.occurrences >= 2
        or requirement.priority == "high"
        or any(
            marker in context.casefold()
            for context in requirement.contexts
            for marker in STRONG_MARKERS
        )
    )

    return JobAnalysis(
        id=analysis_id,
        original_text=description,
        job_title=_extract_title(description, request.title),
        company=_extract_company(description, request.company),
        required_skills=required_skills,
        preferred_skills=preferred_skills,
        responsibilities=responsibilities,
        education_requirements=education_requirements,
        experience_requirements=experience_requirements,
        tools_and_technologies=tools,
        soft_skills=soft_skills,
        emphasized_requirements=emphasized,
        requirements=requirements,
    )
