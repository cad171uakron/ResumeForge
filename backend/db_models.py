from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


evidence_skill = Table(
    "evidence_skill",
    Base.metadata,
    Column(
        "evidence_id",
        String(40),
        ForeignKey("evidence_records.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "skill_id",
        Integer,
        ForeignKey("skills.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class ResumeRecord(Base):
    __tablename__ = "resumes"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    experience_bank: Mapped["ExperienceBank"] = relationship(
        back_populates="resume", cascade="all, delete-orphan", uselist=False
    )


class ExperienceBank(Base):
    __tablename__ = "experience_banks"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    resume_id: Mapped[str] = mapped_column(
        String(40),
        ForeignKey("resumes.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    resume: Mapped[ResumeRecord] = relationship(back_populates="experience_bank")
    evidence_records: Mapped[list["EvidenceRecordORM"]] = relationship(
        back_populates="experience_bank",
        cascade="all, delete-orphan",
        order_by="EvidenceRecordORM.original_order",
    )
    skills: Mapped[list["SkillORM"]] = relationship(
        back_populates="experience_bank", cascade="all, delete-orphan"
    )


class EvidenceRecordORM(Base):
    __tablename__ = "evidence_records"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    experience_bank_id: Mapped[str] = mapped_column(
        String(40),
        ForeignKey("experience_banks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    record_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_id: Mapped[str] = mapped_column(String(40), nullable=False)
    source_section: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    original_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    directness: Mapped[str] = mapped_column(
        String(16), default="contextual", nullable=False
    )

    experience_bank: Mapped[ExperienceBank] = relationship(
        back_populates="evidence_records"
    )
    skills: Mapped[list["SkillORM"]] = relationship(
        secondary=evidence_skill, back_populates="evidence_records"
    )


class SkillORM(Base):
    __tablename__ = "skills"
    __table_args__ = (
        UniqueConstraint(
            "experience_bank_id", "normalized_name", name="uq_bank_skill"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    experience_bank_id: Mapped[str] = mapped_column(
        String(40),
        ForeignKey("experience_banks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(120), nullable=False)

    experience_bank: Mapped[ExperienceBank] = relationship(back_populates="skills")
    evidence_records: Mapped[list[EvidenceRecordORM]] = relationship(
        secondary=evidence_skill, back_populates="skills"
    )
