from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class ContactInformation(APIModel):
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    location: str | None = None
    linkedin: str | None = None
    website: str | None = None
    other: list[str] = Field(default_factory=list)


class ResumeBullet(APIModel):
    id: str
    text: str
    order: int


class ResumeSection(APIModel):
    id: str
    heading: str
    normalized_type: str
    order: int
    lines: list[str] = Field(default_factory=list)
    bullet_line_indexes: list[int] = Field(default_factory=list)
    original_text: str


class ExperienceEntry(APIModel):
    id: str
    employer: str | None = None
    role: str | None = None
    location: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    raw_header: str
    bullets: list[ResumeBullet] = Field(default_factory=list)
    order: int


class EducationEntry(APIModel):
    id: str
    institution: str | None = None
    degree: str | None = None
    field_of_study: str | None = None
    graduation_date: str | None = None
    raw_text: str
    bullets: list[ResumeBullet] = Field(default_factory=list)
    order: int


class ProjectEntry(APIModel):
    id: str
    name: str
    role: str | None = None
    raw_header: str
    bullets: list[ResumeBullet] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    order: int


class ParsedResume(APIModel):
    id: str
    filename: str
    original_text: str
    contact_info: ContactInformation
    professional_summary: str | None = None
    skills: list[str] = Field(default_factory=list)
    experience: list[ExperienceEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    sections: list[ResumeSection] = Field(default_factory=list)
    section_order: list[str] = Field(default_factory=list)


class EvidenceRecord(APIModel):
    id: str
    resume_id: str
    experience_bank_id: str
    record_type: Literal[
        "summary", "resume_skill", "experience", "project", "education", "additional"
    ]
    source_id: str
    source_section: str
    content: str
    skills: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    order: int = 0
    verified: bool = True
    directness: Literal["contextual", "declared"] = "contextual"


class ResumeParseResponse(APIModel):
    resume_id: str
    experience_bank_id: str
    resume: ParsedResume
    evidence_records: list[EvidenceRecord]


class RequirementCategory(str, Enum):
    required_skill = "required_skill"
    preferred_skill = "preferred_skill"
    responsibility = "responsibility"
    education = "education"
    experience = "experience"
    tool = "tool"
    soft_skill = "soft_skill"


class JobRequirement(APIModel):
    id: str
    text: str
    canonical_name: str
    category: RequirementCategory
    required: bool
    priority: Literal["high", "medium", "low"]
    occurrences: int = 1
    contexts: list[str] = Field(default_factory=list)


class JobAnalysis(APIModel):
    id: str
    original_text: str
    job_title: str | None = None
    company: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    education_requirements: list[str] = Field(default_factory=list)
    experience_requirements: list[str] = Field(default_factory=list)
    tools_and_technologies: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    emphasized_requirements: list[str] = Field(default_factory=list)
    requirements: list[JobRequirement] = Field(default_factory=list)


class JobAnalyzeRequest(APIModel):
    description: str = Field(min_length=1)
    title: str | None = None
    company: str | None = None


class JobAnalyzeResponse(APIModel):
    analysis: JobAnalysis


class MatchLevel(str, Enum):
    strong = "strong"
    partial = "partial"
    missing = "missing"


class RequirementMatch(APIModel):
    requirement_id: str
    requirement: str
    category: RequirementCategory
    match_level: MatchLevel
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    explanation: str
    confidence_score: float = Field(ge=0, le=1)
    priority: Literal["high", "medium", "low"]


class MatchesGenerateRequest(APIModel):
    job_analysis: JobAnalysis
    resume_id: str | None = None
    experience_bank_id: str | None = None
    resume: ParsedResume | None = None
    evidence_records: list[EvidenceRecord] | None = None

    @model_validator(mode="after")
    def require_evidence_source(self) -> "MatchesGenerateRequest":
        if not (
            self.resume_id
            or self.experience_bank_id
            or self.resume
            or self.evidence_records
        ):
            raise ValueError(
                "Provide resume_id, experience_bank_id, resume, or evidence_records."
            )
        return self


class MatchCounts(APIModel):
    strong: int = 0
    partial: int = 0
    missing: int = 0


class MatchesGenerateResponse(APIModel):
    matches: list[RequirementMatch]
    coverage_score: int = Field(ge=0, le=100)
    counts: MatchCounts


class RewriteStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class ValidationResult(APIModel):
    rewrite_id: str
    valid: bool
    unsupported_fragments: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class ProposedRewrite(APIModel):
    id: str
    change_type: Literal[
        "professional_summary",
        "skills_ordering",
        "experience_bullet",
        "project_selection_ordering",
    ]
    section: str
    target_id: str
    before: str
    after: str
    evidence_ids: list[str] = Field(min_length=1)
    requirement_ids: list[str] = Field(default_factory=list)
    matched_requirements: list[str] = Field(default_factory=list)
    unmatched_reason: str | None = None
    status: RewriteStatus = RewriteStatus.pending
    rationale: str
    structured_value: dict[str, Any] = Field(default_factory=dict)
    validation: ValidationResult | None = None


class RewritesGenerateRequest(APIModel):
    job_analysis: JobAnalysis
    matches: list[RequirementMatch]
    resume_id: str | None = None
    experience_bank_id: str | None = None
    resume: ParsedResume | None = None
    evidence_records: list[EvidenceRecord] | None = None

    @model_validator(mode="after")
    def require_resume_source(self) -> "RewritesGenerateRequest":
        if not (self.resume_id or self.resume):
            raise ValueError("Provide resume_id or resume.")
        return self


class RewritesGenerateResponse(APIModel):
    rewrites: list[ProposedRewrite]
    rejected_rewrites: list[ProposedRewrite] = Field(default_factory=list)


class RewritesValidateRequest(APIModel):
    rewrites: list[ProposedRewrite]
    evidence_records: list[EvidenceRecord] | None = None
    resume_id: str | None = None
    experience_bank_id: str | None = None
    resume: ParsedResume | None = None

    @model_validator(mode="after")
    def require_evidence_source(self) -> "RewritesValidateRequest":
        if not (
            self.evidence_records
            or self.resume_id
            or self.experience_bank_id
            or self.resume
        ):
            raise ValueError(
                "Provide evidence_records, resume, resume_id, or experience_bank_id."
            )
        return self


class RewritesValidateResponse(APIModel):
    valid: bool
    results: list[ValidationResult]
    rewrites: list[ProposedRewrite]
    tailored_resume: ParsedResume | None = None


class ResumeExportRequest(APIModel):
    resume: ParsedResume | None = None
    resume_id: str | None = None
    rewrites: list[ProposedRewrite] = Field(default_factory=list)
    approved_rewrite_ids: list[str] = Field(default_factory=list)
    job_analysis: JobAnalysis | None = None
    filename: str | None = None

    @model_validator(mode="after")
    def require_resume_source(self) -> "ResumeExportRequest":
        if not (self.resume or self.resume_id):
            raise ValueError("Provide resume or resume_id.")
        return self
