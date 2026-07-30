from __future__ import annotations

import io
from collections.abc import Callable

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from .schemas import ParsedResume, ResumeSection


# Design system: compact_reference_guide with the named
# "ATS resume compact override" requested for this product.
RESUME_FONT = "Arial"
RESUME_BODY_SIZE_PT = 10
RESUME_MARGIN_IN = 0.7
RESUME_CONTENT_WIDTH_IN = 8.5 - (2 * RESUME_MARGIN_IN)
INK = RGBColor(25, 25, 25)
MUTED = RGBColor(80, 80, 80)


def _set_style_font(style, size: float, *, bold: bool = False, color=INK) -> None:
    style.font.name = RESUME_FONT
    style._element.rPr.rFonts.set(qn("w:ascii"), RESUME_FONT)
    style._element.rPr.rFonts.set(qn("w:hAnsi"), RESUME_FONT)
    style._element.rPr.rFonts.set(qn("w:eastAsia"), RESUME_FONT)
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = color


def _set_run_font(
    run,
    size: float = RESUME_BODY_SIZE_PT,
    *,
    bold: bool | None = None,
    italic: bool | None = None,
    color=INK,
) -> None:
    run.font.name = RESUME_FONT
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), RESUME_FONT)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), RESUME_FONT)
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), RESUME_FONT)
    run.font.size = Pt(size)
    run.font.color.rgb = color
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def _keep_with_next(paragraph) -> None:
    paragraph.paragraph_format.keep_with_next = True
    p_pr = paragraph._p.get_or_add_pPr()
    widow = p_pr.find(qn("w:widowControl"))
    if widow is None:
        widow = OxmlElement("w:widowControl")
        p_pr.append(widow)


def _configure_document(document: Document) -> None:
    section = document.sections[0]
    section.orientation = WD_ORIENT.PORTRAIT
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(RESUME_MARGIN_IN)
    section.bottom_margin = Inches(RESUME_MARGIN_IN)
    section.left_margin = Inches(RESUME_MARGIN_IN)
    section.right_margin = Inches(RESUME_MARGIN_IN)
    section.header_distance = Inches(0.3)
    section.footer_distance = Inches(0.3)

    normal = document.styles["Normal"]
    _set_style_font(normal, RESUME_BODY_SIZE_PT)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(1.5)
    normal.paragraph_format.line_spacing = 1.0

    title = document.styles["Title"]
    _set_style_font(title, 17, bold=True)
    title.paragraph_format.space_before = Pt(0)
    title.paragraph_format.space_after = Pt(1)
    title.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.keep_with_next = True

    heading_1 = document.styles["Heading 1"]
    _set_style_font(heading_1, 10.5, bold=True)
    heading_1.paragraph_format.space_before = Pt(7)
    heading_1.paragraph_format.space_after = Pt(2)
    heading_1.paragraph_format.keep_with_next = True
    heading_1.paragraph_format.keep_together = True

    heading_2 = document.styles["Heading 2"]
    _set_style_font(heading_2, 10, bold=True)
    heading_2.paragraph_format.space_before = Pt(3)
    heading_2.paragraph_format.space_after = Pt(0)
    heading_2.paragraph_format.keep_with_next = True
    heading_2.paragraph_format.keep_together = True

    list_style = document.styles["List Bullet"]
    _set_style_font(list_style, RESUME_BODY_SIZE_PT)
    list_style.paragraph_format.left_indent = Inches(0.2)
    list_style.paragraph_format.first_line_indent = Inches(-0.14)
    list_style.paragraph_format.space_before = Pt(0)
    list_style.paragraph_format.space_after = Pt(1)
    list_style.paragraph_format.line_spacing = 1.0


def _contact_line(resume: ParsedResume) -> str:
    contact = resume.contact_info
    values = [
        contact.location,
        contact.phone,
        contact.email,
        contact.linkedin,
        contact.website,
    ]
    return " | ".join(value for value in values if value)


def _add_identity_masthead(document: Document, resume: ParsedResume) -> None:
    name = resume.contact_info.full_name or "Candidate"
    title = document.add_paragraph(style="Title")
    title.add_run(name.upper())
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _keep_with_next(title)

    contact_text = _contact_line(resume)
    if contact_text:
        contact = document.add_paragraph()
        contact.alignment = WD_ALIGN_PARAGRAPH.CENTER
        contact.paragraph_format.space_before = Pt(0)
        contact.paragraph_format.space_after = Pt(4)
        contact.paragraph_format.keep_with_next = True
        _set_run_font(contact.add_run(contact_text), size=9, color=MUTED)


def _add_section_heading(document: Document, heading: str) -> None:
    paragraph = document.add_paragraph(style="Heading 1")
    paragraph.add_run(heading.upper())
    _keep_with_next(paragraph)


def _add_bullet(document: Document, text: str) -> None:
    # "List Bullet" is a Word numbering style, so this produces a true list
    # paragraph rather than a Unicode bullet character in the text.
    paragraph = document.add_paragraph(style="List Bullet")
    paragraph.add_run(text)
    paragraph.paragraph_format.keep_together = True


def _add_summary(document: Document, resume: ParsedResume, heading: str) -> None:
    if not resume.professional_summary:
        return
    _add_section_heading(document, heading or "Professional Summary")
    paragraph = document.add_paragraph(resume.professional_summary)
    paragraph.paragraph_format.keep_together = True


def _add_skills(document: Document, resume: ParsedResume, heading: str) -> None:
    if not resume.skills:
        return
    _add_section_heading(document, heading or "Skills")
    paragraph = document.add_paragraph(" | ".join(resume.skills))
    paragraph.paragraph_format.keep_together = True


def _header_with_dates(
    document: Document,
    left: str,
    right: str | None = None,
) -> None:
    paragraph = document.add_paragraph(style="Heading 2")
    paragraph.paragraph_format.tab_stops.add_tab_stop(
        Inches(RESUME_CONTENT_WIDTH_IN), WD_TAB_ALIGNMENT.RIGHT
    )
    _set_run_font(paragraph.add_run(left), bold=True)
    if right:
        paragraph.add_run("\t")
        _set_run_font(paragraph.add_run(right), size=9, bold=False, color=MUTED)
    _keep_with_next(paragraph)


def _add_experience(document: Document, resume: ParsedResume, heading: str) -> None:
    if not resume.experience:
        return
    _add_section_heading(document, heading or "Experience")
    for entry in resume.experience:
        left_parts = [part for part in (entry.role, entry.employer) if part]
        left = " | ".join(left_parts) or entry.raw_header
        dates = " - ".join(
            part for part in (entry.start_date, entry.end_date) if part
        )
        _header_with_dates(document, left, dates or None)
        if entry.location:
            location = document.add_paragraph()
            location.paragraph_format.space_after = Pt(1)
            _set_run_font(location.add_run(entry.location), size=9, italic=True, color=MUTED)
        for bullet in entry.bullets:
            _add_bullet(document, bullet.text)


def _add_projects(document: Document, resume: ParsedResume, heading: str) -> None:
    if not resume.projects:
        return
    _add_section_heading(document, heading or "Projects")
    for project in resume.projects:
        _header_with_dates(document, project.name)
        if project.technologies:
            technology_line = document.add_paragraph()
            technology_line.paragraph_format.space_after = Pt(1)
            _set_run_font(
                technology_line.add_run("Technologies: " + ", ".join(project.technologies)),
                size=9,
                italic=True,
                color=MUTED,
            )
        for bullet in project.bullets:
            _add_bullet(document, bullet.text)


def _add_education(document: Document, resume: ParsedResume, heading: str) -> None:
    if not resume.education:
        return
    _add_section_heading(document, heading or "Education")
    for education in resume.education:
        left_parts = [
            part for part in (education.degree, education.institution) if part
        ]
        _header_with_dates(
            document,
            " | ".join(left_parts) or education.raw_text,
            education.graduation_date,
        )
        if education.field_of_study and not any(
            education.field_of_study.casefold() in part.casefold()
            for part in left_parts
        ):
            document.add_paragraph(education.field_of_study)
        for bullet in education.bullets:
            _add_bullet(document, bullet.text)


def _add_additional(
    document: Document, section: ResumeSection
) -> None:
    lines = [line.strip() for line in section.lines if line.strip()]
    if not lines:
        return
    _add_section_heading(document, section.heading)
    bullet_indexes = set(section.bullet_line_indexes)
    for index, value in enumerate(section.lines):
        value = value.strip()
        if not value:
            continue
        if index in bullet_indexes:
            _add_bullet(document, value)
        else:
            document.add_paragraph(value)


def generate_resume_docx(resume: ParsedResume) -> bytes:
    document = Document()
    _configure_document(document)
    _add_identity_masthead(document, resume)

    renderers: dict[str, Callable[[Document, ParsedResume, str], None]] = {
        "summary": _add_summary,
        "skills": _add_skills,
        "experience": _add_experience,
        "projects": _add_projects,
        "education": _add_education,
    }
    rendered: set[str] = set()
    sections_by_id = {section.id: section for section in resume.sections}
    ordered_sections = [
        sections_by_id[section_id]
        for section_id in resume.section_order
        if section_id in sections_by_id
    ]
    ordered_sections.extend(
        section
        for section in sorted(resume.sections, key=lambda value: value.order)
        if section.id not in {value.id for value in ordered_sections}
    )
    for section in ordered_sections:
        kind = section.normalized_type
        if kind == "contact":
            continue
        if kind == "additional":
            _add_additional(document, section)
            continue
        renderer = renderers.get(kind)
        if renderer and kind not in rendered:
            renderer(document, resume, section.heading)
            rendered.add(kind)

    for kind in ("summary", "skills", "experience", "projects", "education"):
        if kind not in rendered:
            renderers[kind](document, resume, "")

    document.core_properties.title = (
        f"{resume.contact_info.full_name or 'Candidate'} Resume"
    )
    document.core_properties.subject = "Evidence-grounded tailored resume"
    document.core_properties.keywords = "resume"
    document.core_properties.author = resume.contact_info.full_name or "ResumeForge"
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()
