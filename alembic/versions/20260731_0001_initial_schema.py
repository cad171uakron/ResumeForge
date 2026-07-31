"""Create the initial ResumeForge experience-bank schema.

Revision ID: 20260731_0001
Revises:
Create Date: 2026-07-31
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20260731_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "resumes",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column("parsed_json", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "experience_banks",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("resume_id", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["resume_id"],
            ["resumes.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_experience_banks_resume_id",
        "experience_banks",
        ["resume_id"],
        unique=True,
    )
    op.create_table(
        "evidence_records",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column(
            "experience_bank_id",
            sa.String(length=40),
            nullable=False,
        ),
        sa.Column("record_type", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.String(length=40), nullable=False),
        sa.Column("source_section", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=False),
        sa.Column("original_order", sa.Integer(), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column("directness", sa.String(length=16), nullable=False),
        sa.ForeignKeyConstraint(
            ["experience_bank_id"],
            ["experience_banks.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_evidence_records_experience_bank_id",
        "evidence_records",
        ["experience_bank_id"],
        unique=False,
    )
    op.create_table(
        "skills",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "experience_bank_id",
            sa.String(length=40),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("normalized_name", sa.String(length=120), nullable=False),
        sa.ForeignKeyConstraint(
            ["experience_bank_id"],
            ["experience_banks.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "experience_bank_id",
            "normalized_name",
            name="uq_bank_skill",
        ),
    )
    op.create_index(
        "ix_skills_experience_bank_id",
        "skills",
        ["experience_bank_id"],
        unique=False,
    )
    op.create_table(
        "evidence_skill",
        sa.Column("evidence_id", sa.String(length=40), nullable=False),
        sa.Column("skill_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["evidence_id"],
            ["evidence_records.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["skill_id"],
            ["skills.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("evidence_id", "skill_id"),
    )


def downgrade() -> None:
    op.drop_table("evidence_skill")
    op.drop_index("ix_skills_experience_bank_id", table_name="skills")
    op.drop_table("skills")
    op.drop_index(
        "ix_evidence_records_experience_bank_id",
        table_name="evidence_records",
    )
    op.drop_table("evidence_records")
    op.drop_index(
        "ix_experience_banks_resume_id",
        table_name="experience_banks",
    )
    op.drop_table("experience_banks")
    op.drop_table("resumes")
