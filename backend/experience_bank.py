from __future__ import annotations

import json
import re
import uuid
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .db_models import (
    EvidenceRecordORM,
    ExperienceBank,
    ResumeRecord,
    SkillORM,
)
from .resume_parser import stable_id
from .schemas import EvidenceRecord, ParsedResume
from .taxonomy import canonicalize_skill, extract_known_skills, normalize_text


def _sentences(value: str) -> list[str]:
    return [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", value)
        if sentence.strip()
    ]


def _record(
    resume: ParsedResume,
    bank_id: str,
    record_type: str,
    source_id: str,
    source_section: str,
    content: str,
    order: int,
    *,
    skills: list[str] | None = None,
    metadata: dict | None = None,
    directness: str = "contextual",
) -> EvidenceRecord:
    evidence_id = stable_id(
        "EV", resume.id, record_type, source_id, order, content
    )
    return EvidenceRecord(
        id=evidence_id,
        resume_id=resume.id,
        experience_bank_id=bank_id,
        record_type=record_type,
        source_id=source_id,
        source_section=source_section,
        content=content,
        skills=skills
        if skills is not None
        else extract_known_skills(content, resume.skills),
        metadata=metadata or {},
        order=order,
        verified=True,
        directness=directness,
    )


def build_evidence_records(
    resume: ParsedResume, experience_bank_id: str | None = None
) -> tuple[str, list[EvidenceRecord]]:
    bank_id = experience_bank_id or str(uuid.uuid4())
    records: list[EvidenceRecord] = []
    order = 0

    if resume.professional_summary:
        summary_section = next(
            (
                section
                for section in resume.sections
                if section.normalized_type == "summary"
            ),
            None,
        )
        source_id = summary_section.id if summary_section else resume.id
        for sentence in _sentences(resume.professional_summary):
            records.append(
                _record(
                    resume,
                    bank_id,
                    "summary",
                    source_id,
                    "Professional Summary",
                    sentence,
                    order,
                )
            )
            order += 1

    for entry in resume.experience:
        header_content = entry.raw_header.strip()
        if header_content:
            records.append(
                _record(
                    resume,
                    bank_id,
                    "experience",
                    entry.id,
                    "Experience",
                    header_content,
                    order,
                    skills=extract_known_skills(
                        entry.role or "", resume.skills
                    ),
                    metadata={
                        "entry_id": entry.id,
                        "kind": "header",
                        "employer": entry.employer,
                        "role": entry.role,
                        "start_date": entry.start_date,
                        "end_date": entry.end_date,
                    },
                )
            )
            order += 1
        for bullet in entry.bullets:
            records.append(
                _record(
                    resume,
                    bank_id,
                    "experience",
                    bullet.id,
                    "Experience",
                    bullet.text,
                    order,
                    metadata={
                        "entry_id": entry.id,
                        "bullet_id": bullet.id,
                        "kind": "bullet",
                        "employer": entry.employer,
                        "role": entry.role,
                    },
                )
            )
            order += 1

    for project in resume.projects:
        if project.raw_header.strip():
            records.append(
                _record(
                    resume,
                    bank_id,
                    "project",
                    project.id,
                    "Projects",
                    project.raw_header,
                    order,
                    skills=project.technologies,
                    metadata={
                        "project_id": project.id,
                        "kind": "header",
                        "name": project.name,
                    },
                )
            )
            order += 1
        for bullet in project.bullets:
            records.append(
                _record(
                    resume,
                    bank_id,
                    "project",
                    bullet.id,
                    "Projects",
                    bullet.text,
                    order,
                    metadata={
                        "project_id": project.id,
                        "bullet_id": bullet.id,
                        "kind": "bullet",
                        "name": project.name,
                    },
                )
            )
            order += 1

    for education in resume.education:
        if education.raw_text.strip():
            records.append(
                _record(
                    resume,
                    bank_id,
                    "education",
                    education.id,
                    "Education",
                    education.raw_text,
                    order,
                    metadata={
                        "education_id": education.id,
                        "kind": "header",
                        "institution": education.institution,
                        "degree": education.degree,
                        "field_of_study": education.field_of_study,
                        "graduation_date": education.graduation_date,
                    },
                )
            )
            order += 1
        for bullet in education.bullets:
            records.append(
                _record(
                    resume,
                    bank_id,
                    "education",
                    bullet.id,
                    "Education",
                    bullet.text,
                    order,
                    metadata={
                        "education_id": education.id,
                        "bullet_id": bullet.id,
                        "kind": "bullet",
                    },
                )
            )
            order += 1

    for section in resume.sections:
        if section.normalized_type != "additional":
            continue
        for line_number, line in enumerate(section.lines):
            content = line.strip()
            if not content:
                continue
            records.append(
                _record(
                    resume,
                    bank_id,
                    "additional",
                    section.id,
                    section.heading,
                    content,
                    order,
                    metadata={"section_id": section.id, "line": line_number},
                )
            )
            order += 1

    contextual_records = list(records)
    for declared_skill in resume.skills:
        canonical = canonicalize_skill(declared_skill)
        linked = [
            record.id
            for record in contextual_records
            if record.record_type in {"experience", "project", "education"}
            and normalize_text(canonical)
            in {normalize_text(skill) for skill in record.skills}
        ]
        skill_source = next(
            (
                section
                for section in resume.sections
                if section.normalized_type == "skills"
            ),
            None,
        )
        records.append(
            _record(
                resume,
                bank_id,
                "resume_skill",
                skill_source.id if skill_source else resume.id,
                skill_source.heading if skill_source else "Skills",
                declared_skill,
                order,
                skills=[canonical],
                metadata={
                    "linked_evidence_ids": linked,
                    "verification_status": "contextual" if linked else "declared_only",
                },
                directness="declared",
            )
        )
        order += 1

    return bank_id, records


def persist_resume_and_bank(
    db: Session, resume: ParsedResume
) -> tuple[str, list[EvidenceRecord]]:
    bank_id, records = build_evidence_records(resume)
    resume_row = ResumeRecord(
        id=resume.id,
        filename=resume.filename,
        original_text=resume.original_text,
        parsed_json=resume.model_dump_json(),
    )
    bank_row = ExperienceBank(id=bank_id, resume_id=resume.id)
    db.add_all([resume_row, bank_row])
    db.flush()

    skill_rows: dict[str, SkillORM] = {}
    evidence_rows: dict[str, EvidenceRecordORM] = {}
    for record in records:
        evidence_row = EvidenceRecordORM(
            id=record.id,
            experience_bank_id=bank_id,
            record_type=record.record_type,
            source_id=record.source_id,
            source_section=record.source_section,
            content=record.content,
            metadata_json=json.dumps(record.metadata, sort_keys=True),
            original_order=record.order,
            verified=record.verified,
            directness=record.directness,
        )
        evidence_rows[record.id] = evidence_row
        db.add(evidence_row)
        if record.record_type not in {
            "experience",
            "project",
            "education",
            "additional",
        }:
            continue
        for skill_name in record.skills:
            canonical = canonicalize_skill(skill_name)
            normalized = normalize_text(canonical)
            skill_row = skill_rows.get(normalized)
            if skill_row is None:
                skill_row = SkillORM(
                    experience_bank_id=bank_id,
                    name=canonical,
                    normalized_name=normalized,
                )
                skill_rows[normalized] = skill_row
                db.add(skill_row)
            evidence_row.skills.append(skill_row)

    # A declared skill is linked to a SkillORM only when at least one contextual
    # record corroborates it. Declared-only text remains available as evidence,
    # but cannot silently enter the experience bank's verified skills table.
    for record in records:
        if record.record_type != "resume_skill":
            continue
        declared_row = evidence_rows[record.id]
        normalized_declared = normalize_text(
            canonicalize_skill(record.content)
        )
        declared_skill_row = skill_rows.get(normalized_declared)
        linked_rows = [
            evidence_rows[linked_id]
            for linked_id in record.metadata.get("linked_evidence_ids", [])
            if linked_id in evidence_rows
        ]
        if declared_skill_row is None or not linked_rows:
            continue
        if declared_skill_row not in declared_row.skills:
            declared_row.skills.append(declared_skill_row)
        for linked_row in linked_rows:
            if declared_skill_row not in linked_row.skills:
                linked_row.skills.append(declared_skill_row)

    for skill_row in skill_rows.values():
        if not any(
            evidence.record_type
            in {"experience", "project", "education", "additional"}
            for evidence in skill_row.evidence_records
        ):
            raise ValueError(
                f"Experience-bank skill {skill_row.name!r} has no contextual evidence."
            )

    db.commit()
    return bank_id, records


def load_resume(db: Session, resume_id: str) -> ParsedResume | None:
    row = db.get(ResumeRecord, resume_id)
    if row is None:
        return None
    return ParsedResume.model_validate_json(row.parsed_json)


def _to_schema(row: EvidenceRecordORM, resume_id: str) -> EvidenceRecord:
    return EvidenceRecord(
        id=row.id,
        resume_id=resume_id,
        experience_bank_id=row.experience_bank_id,
        record_type=row.record_type,
        source_id=row.source_id,
        source_section=row.source_section,
        content=row.content,
        skills=sorted((skill.name for skill in row.skills), key=str.casefold),
        metadata=json.loads(row.metadata_json or "{}"),
        order=row.original_order,
        verified=row.verified,
        directness=row.directness,
    )


def load_evidence_records(
    db: Session,
    *,
    resume_id: str | None = None,
    experience_bank_id: str | None = None,
) -> list[EvidenceRecord]:
    query = select(ExperienceBank).options(
        selectinload(ExperienceBank.evidence_records).selectinload(
            EvidenceRecordORM.skills
        )
    )
    if experience_bank_id:
        query = query.where(ExperienceBank.id == experience_bank_id)
    elif resume_id:
        query = query.where(ExperienceBank.resume_id == resume_id)
    else:
        return []
    bank = db.scalar(query)
    if bank is None:
        return []
    return [
        _to_schema(row, bank.resume_id)
        for row in sorted(bank.evidence_records, key=lambda item: item.original_order)
    ]


def evidence_by_skill(
    records: list[EvidenceRecord],
) -> dict[str, list[EvidenceRecord]]:
    result: dict[str, list[EvidenceRecord]] = defaultdict(list)
    for record in records:
        for skill in record.skills:
            result[normalize_text(skill)].append(record)
    return dict(result)
