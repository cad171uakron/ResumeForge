from __future__ import annotations

import hashlib
import io
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.document import Document as DocumentObject
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

from .schemas import (
    ContactInformation,
    EducationEntry,
    ExperienceEntry,
    ParsedResume,
    ProjectEntry,
    ResumeBullet,
    ResumeSection,
)
from .taxonomy import extract_known_skills, unique_casefold


SECTION_ALIASES: dict[str, str] = {
    "contact": "contact",
    "summary": "summary",
    "professional summary": "summary",
    "career summary": "summary",
    "profile": "summary",
    "professional profile": "summary",
    "objective": "summary",
    "skills": "skills",
    "technical skills": "skills",
    "core skills": "skills",
    "core competencies": "skills",
    "technologies": "skills",
    "experience": "experience",
    "work experience": "experience",
    "professional experience": "experience",
    "employment": "experience",
    "employment history": "experience",
    "career history": "experience",
    "education": "education",
    "academic background": "education",
    "academic experience": "education",
    "projects": "projects",
    "project experience": "projects",
    "selected projects": "projects",
    "personal projects": "projects",
    "certifications": "additional",
    "licenses and certifications": "additional",
    "awards": "additional",
    "honors": "additional",
    "publications": "additional",
    "volunteer experience": "additional",
    "volunteering": "additional",
    "activities": "additional",
}

ROLE_WORDS = {
    "analyst",
    "architect",
    "assistant",
    "consultant",
    "coordinator",
    "developer",
    "director",
    "engineer",
    "intern",
    "lead",
    "manager",
    "specialist",
    "supervisor",
    "technician",
}

ACTION_VERBS = {
    "administered",
    "analyzed",
    "automated",
    "built",
    "collaborated",
    "configured",
    "created",
    "delivered",
    "designed",
    "developed",
    "documented",
    "implemented",
    "improved",
    "led",
    "maintained",
    "managed",
    "optimized",
    "presented",
    "resolved",
    "supported",
    "tested",
    "troubleshot",
}

EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}(?!\d)"
)
URL_RE = re.compile(
    r"(?:https?://|www\.)\S+|(?:linkedin\.com|github\.com)/\S+", re.I
)
DATE_RANGE_RE = re.compile(
    r"(?P<start>(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|"
    r"May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|"
    r"Nov(?:ember)?|Dec(?:ember)?)?\.?\s*\d{4})\s*[-–—]\s*"
    r"(?P<end>Present|Current|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|"
    r"Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|"
    r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)?\.?\s*\d{4})",
    re.I,
)


@dataclass(slots=True)
class _Line:
    text: str
    is_bullet: bool = False
    style: str = ""


def stable_id(prefix: str, *parts: object) -> str:
    joined = "\x1f".join(str(part) for part in parts)
    digest = hashlib.sha256(joined.encode("utf-8")).hexdigest()[:12].upper()
    return f"{prefix}-{digest}"


def _iter_document_blocks(document: DocumentObject):
    for child in document.element.body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, document)
        elif isinstance(child, CT_Tbl):
            yield Table(child, document)


def _paragraph_is_bullet(paragraph: Paragraph) -> bool:
    text = paragraph.text.lstrip()
    if text.startswith(("•", "·", "▪", "◦", "-", "–", "—", "*")):
        return True
    style = (paragraph.style.name if paragraph.style else "").casefold()
    if "list" in style or "bullet" in style:
        return True
    p_pr = paragraph._p.pPr
    return bool(p_pr is not None and p_pr.numPr is not None)


def _strip_bullet(text: str) -> str:
    return re.sub(r"^\s*(?:[•·▪◦*]|[-–—])\s+", "", text).strip()


def extract_docx_lines(content: bytes) -> list[_Line]:
    try:
        document = Document(io.BytesIO(content))
    except Exception as exc:  # python-docx raises several package/XML exceptions
        raise ValueError("The uploaded file is not a readable DOCX document.") from exc

    lines: list[_Line] = []
    for block in _iter_document_blocks(document):
        if isinstance(block, Paragraph):
            text = block.text.replace("\v", "\n").replace("\r", "")
            style = block.style.name if block.style else ""
            split_lines = text.split("\n") or [""]
            for index, value in enumerate(split_lines):
                lines.append(
                    _Line(
                        text=value.rstrip(),
                        is_bullet=_paragraph_is_bullet(block) and index == 0,
                        style=style,
                    )
                )
        else:
            for row in block.rows:
                row_values: list[str] = []
                for cell in row.cells:
                    value = "\n".join(
                        paragraph.text.strip()
                        for paragraph in cell.paragraphs
                        if paragraph.text.strip()
                    )
                    if value and value not in row_values:
                        row_values.append(value)
                if row_values:
                    lines.append(_Line(text=" | ".join(row_values), style="Table"))
    while lines and not lines[-1].text.strip():
        lines.pop()
    return lines


def _normalize_heading(value: str) -> str:
    value = value.strip().rstrip(":")
    value = re.sub(r"\s+", " ", value)
    return value.casefold()


def _heading_type(line: _Line, already_started: bool) -> str | None:
    normalized = _normalize_heading(line.text)
    if normalized in SECTION_ALIASES:
        return SECTION_ALIASES[normalized]
    style = line.style.casefold()
    if already_started and style.startswith("heading") and len(normalized.split()) <= 8:
        return "additional"
    return None


def _build_sections(lines: list[_Line], resume_id: str) -> list[ResumeSection]:
    internal: list[tuple[str, str, list[_Line]]] = []
    current_heading = "Contact"
    current_type = "contact"
    current_lines: list[_Line] = []
    started = False

    for line in lines:
        heading_type = _heading_type(line, started)
        if heading_type is not None and line.text.strip():
            if current_lines or not internal:
                internal.append((current_heading, current_type, current_lines))
            current_heading = line.text.strip().rstrip(":")
            current_type = heading_type
            current_lines = []
            started = True
        else:
            current_lines.append(line)
    if current_lines or current_heading:
        internal.append((current_heading, current_type, current_lines))

    sections: list[ResumeSection] = []
    for order, (heading, normalized_type, section_lines) in enumerate(internal):
        visible_lines = [line.text for line in section_lines]
        if normalized_type == "contact":
            original = "\n".join(visible_lines).strip()
        else:
            original = "\n".join([heading, *visible_lines]).strip()
        # Ignore a synthetic empty contact section if the document begins with a heading.
        if normalized_type == "contact" and not original and len(internal) > 1:
            continue
        section_id = stable_id("SEC", resume_id, order, heading, original)
        sections.append(
            ResumeSection(
                id=section_id,
                heading=heading,
                normalized_type=normalized_type,
                order=len(sections),
                lines=visible_lines,
                bullet_line_indexes=[
                    index for index, line in enumerate(section_lines) if line.is_bullet
                ],
                original_text=original,
            )
        )
    return sections


def _parse_contact(lines: list[str]) -> ContactInformation:
    nonempty = [line.strip() for line in lines if line.strip()]
    joined = " | ".join(nonempty)
    components = [
        component.strip()
        for line in nonempty
        for component in re.split(r"\s*[|•·]\s*", line)
        if component.strip()
    ]
    email_match = EMAIL_RE.search(joined)
    phone_match = PHONE_RE.search(joined)
    urls = URL_RE.findall(joined)
    linkedin = next((url for url in urls if "linkedin" in url.casefold()), None)
    website = next((url for url in urls if url != linkedin), None)

    full_name = None
    for line in components:
        if not EMAIL_RE.search(line) and not PHONE_RE.search(line) and not URL_RE.search(
            line
        ):
            full_name = re.split(r"\s+[|•·]\s+", line)[0].strip()
            break

    location = None
    for line in components:
        if (
            line != full_name
            and not EMAIL_RE.search(line)
            and not PHONE_RE.search(line)
            and not URL_RE.search(line)
            and (
                re.search(r"\b[A-Z]{2}\b", line)
                or "," in line
                or re.search(r"\b(?:remote|united states|usa)\b", line, re.I)
            )
        ):
            location = line
            break

    recognized = {
        value
        for value in (
            full_name,
            email_match.group(0) if email_match else None,
            phone_match.group(0) if phone_match else None,
            location,
            linkedin,
            website,
        )
        if value
    }
    other = [
        line for line in components if not any(value in line for value in recognized)
    ]
    return ContactInformation(
        full_name=full_name,
        email=email_match.group(0) if email_match else None,
        phone=phone_match.group(0) if phone_match else None,
        location=location,
        linkedin=linkedin,
        website=website,
        other=other,
    )


def _parse_skills(lines: list[str]) -> list[str]:
    skills: list[str] = []
    for raw_line in lines:
        line = _strip_bullet(raw_line)
        if not line:
            continue
        if ":" in line:
            label, remainder = line.split(":", 1)
            if len(label.split()) <= 4:
                line = remainder
        parts = re.split(r"\s*(?:,|;|\||•|·)\s*", line)
        for part in parts:
            part = part.strip()
            if part:
                skills.append(part)
    return unique_casefold(skills)


def _is_action_sentence(text: str) -> bool:
    first = re.sub(r"[^A-Za-z]", "", text).casefold()
    first = re.split(r"\s+", text.strip(), maxsplit=1)[0].strip(".,:;").casefold()
    return first in ACTION_VERBS


def _group_entries(
    lines: list[str], bullet_line_indexes: set[int] | None = None
) -> list[tuple[str, list[str]]]:
    groups: list[tuple[str, list[str]]] = []
    header_lines: list[str] = []
    bullets: list[str] = []

    def flush() -> None:
        nonlocal header_lines, bullets
        if header_lines or bullets:
            groups.append((" | ".join(header_lines).strip(" |"), bullets))
        header_lines = []
        bullets = []

    bullet_line_indexes = bullet_line_indexes or set()
    for line_index, raw_line in enumerate(lines):
        text = raw_line.strip()
        if not text:
            continue
        explicitly_bulleted = (
            line_index in bullet_line_indexes or text != _strip_bullet(text)
        )
        cleaned = _strip_bullet(text)
        is_bullet = explicitly_bulleted or _is_action_sentence(cleaned)
        if is_bullet:
            bullets.append(cleaned)
        else:
            if bullets:
                flush()
            header_lines.append(cleaned)
    flush()
    return groups


def _split_header(raw_header: str) -> list[str]:
    without_dates = DATE_RANGE_RE.sub("", raw_header).strip(" |,;-–—")
    return [
        part.strip()
        for part in re.split(r"\s+(?:\||·|—|–)\s+|\s*\|\s*", without_dates)
        if part.strip()
    ]


def _looks_like_role(value: str) -> bool:
    words = set(re.findall(r"[A-Za-z]+", value.casefold()))
    return bool(words & ROLE_WORDS)


def _dates(raw_header: str) -> tuple[str | None, str | None]:
    match = DATE_RANGE_RE.search(raw_header)
    if not match:
        return None, None
    return match.group("start").strip(), match.group("end").strip()


def _entry_bullets(
    resume_id: str, kind: str, entry_order: int, values: list[str]
) -> list[ResumeBullet]:
    return [
        ResumeBullet(
            id=stable_id("BLT", resume_id, kind, entry_order, order, value),
            text=value,
            order=order,
        )
        for order, value in enumerate(values)
    ]


def _parse_experience(
    sections: list[ResumeSection], resume_id: str
) -> list[ExperienceEntry]:
    entries: list[ExperienceEntry] = []
    for section in sections:
        if section.normalized_type != "experience":
            continue
        for raw_header, bullet_values in _group_entries(
            section.lines, set(section.bullet_line_indexes)
        ):
            if not raw_header and not bullet_values:
                continue
            parts = _split_header(raw_header)
            employer = role = location = None
            if len(parts) >= 2:
                if _looks_like_role(parts[0]) and not _looks_like_role(parts[1]):
                    role, employer = parts[0], parts[1]
                else:
                    employer, role = parts[0], parts[1]
                if len(parts) >= 3:
                    location = parts[2]
            elif parts:
                if _looks_like_role(parts[0]):
                    role = parts[0]
                else:
                    employer = parts[0]
            start_date, end_date = _dates(raw_header)
            order = len(entries)
            entry_id = stable_id("EXP", resume_id, order, raw_header)
            entries.append(
                ExperienceEntry(
                    id=entry_id,
                    employer=employer,
                    role=role,
                    location=location,
                    start_date=start_date,
                    end_date=end_date,
                    raw_header=raw_header,
                    bullets=_entry_bullets(
                        resume_id, "experience", order, bullet_values
                    ),
                    order=order,
                )
            )
    return entries


def _parse_projects(
    sections: list[ResumeSection], resume_id: str, explicit_skills: list[str]
) -> list[ProjectEntry]:
    projects: list[ProjectEntry] = []
    for section in sections:
        if section.normalized_type != "projects":
            continue
        for raw_header, bullet_values in _group_entries(
            section.lines, set(section.bullet_line_indexes)
        ):
            if not raw_header and not bullet_values:
                continue
            parts = _split_header(raw_header)
            name = parts[0] if parts else "Project"
            role = parts[1] if len(parts) > 1 else None
            order = len(projects)
            project_id = stable_id("PRJ", resume_id, order, raw_header)
            project_text = " ".join([raw_header, *bullet_values])
            projects.append(
                ProjectEntry(
                    id=project_id,
                    name=name,
                    role=role,
                    raw_header=raw_header,
                    bullets=_entry_bullets(resume_id, "project", order, bullet_values),
                    technologies=extract_known_skills(
                        project_text, additional_candidates=explicit_skills
                    ),
                    order=order,
                )
            )
    return projects


def _parse_education(
    sections: list[ResumeSection], resume_id: str
) -> list[EducationEntry]:
    entries: list[EducationEntry] = []
    degree_re = re.compile(
        r"\b(?:associate(?:'s)?|bachelor(?:'s)?|master(?:'s)?|doctorate|ph\.?d\.?|"
        r"b\.?s\.?|b\.?a\.?|m\.?s\.?|m\.?a\.?|mba)\b",
        re.I,
    )
    for section in sections:
        if section.normalized_type != "education":
            continue
        groups = _group_entries(section.lines, set(section.bullet_line_indexes))
        if not groups and any(line.strip() for line in section.lines):
            groups = [(" | ".join(line.strip() for line in section.lines if line.strip()), [])]
        for raw_header, bullet_values in groups:
            parts = _split_header(raw_header)
            institution = degree = field = graduation_date = None
            for part in parts:
                if degree_re.search(part):
                    degree = part
                    field_match = re.search(r"\b(?:in|of)\s+(.+)", part, re.I)
                    if field_match:
                        field = field_match.group(1).strip()
                elif re.search(r"\b(?:19|20)\d{2}\b", part):
                    graduation_date = part
                elif institution is None:
                    institution = part
            order = len(entries)
            entry_id = stable_id("EDU", resume_id, order, raw_header)
            entries.append(
                EducationEntry(
                    id=entry_id,
                    institution=institution,
                    degree=degree,
                    field_of_study=field,
                    graduation_date=graduation_date,
                    raw_text=raw_header,
                    bullets=_entry_bullets(resume_id, "education", order, bullet_values),
                    order=order,
                )
            )
    return entries


def parse_resume_docx(
    content: bytes,
    filename: str,
    resume_id: str | None = None,
    *,
    max_bytes: int = 10 * 1024 * 1024,
) -> ParsedResume:
    if not content:
        raise ValueError("The uploaded DOCX is empty.")
    if len(content) > max_bytes:
        raise ValueError(
            f"The uploaded DOCX exceeds the {max_bytes}-byte limit."
        )
    safe_filename = Path(filename or "resume.docx").name
    resume_id = resume_id or str(uuid.uuid4())
    lines = extract_docx_lines(content)
    if not any(line.text.strip() for line in lines):
        raise ValueError("The uploaded DOCX does not contain readable text.")

    original_text = "\n".join(line.text for line in lines).strip()
    sections = _build_sections(lines, resume_id)
    contact_section = next(
        (section for section in sections if section.normalized_type == "contact"),
        None,
    )
    contact = _parse_contact(contact_section.lines if contact_section else [])
    summary_sections = [
        section for section in sections if section.normalized_type == "summary"
    ]
    summary = "\n".join(
        line.strip()
        for section in summary_sections
        for line in section.lines
        if line.strip()
    ) or None
    skills = unique_casefold(
        skill
        for section in sections
        if section.normalized_type == "skills"
        for skill in _parse_skills(section.lines)
    )

    return ParsedResume(
        id=resume_id,
        filename=safe_filename,
        original_text=original_text,
        contact_info=contact,
        professional_summary=summary,
        skills=skills,
        experience=_parse_experience(sections, resume_id),
        education=_parse_education(sections, resume_id),
        projects=_parse_projects(sections, resume_id, skills),
        sections=sections,
        section_order=[section.id for section in sections],
    )
