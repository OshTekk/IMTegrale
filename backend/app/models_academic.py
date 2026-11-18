from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.model_helpers import new_id


class AcademicImport(Base):
    __tablename__ = "academic_imports"
    __table_args__ = (
        UniqueConstraint("id", "account_id", name="uq_academic_import_account"),
        UniqueConstraint("sync_request_id", name="uq_academic_import_request"),
        CheckConstraint(
            "competences_status IN ('cached', 'failed', 'rejected', 'partial', 'fresh', 'empty')",
            name="ck_academic_import_competences_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    # Sync requests are pruned independently of academic history.
    sync_request_id: Mapped[str | None] = mapped_column(String(36))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    pass_digest: Mapped[str] = mapped_column(String(64))
    competences_digest: Mapped[str | None] = mapped_column(String(64))
    competences_status: Mapped[str] = mapped_column(String(16))


class AcademicChange(Base):
    __tablename__ = "academic_changes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["import_id", "account_id"], ["academic_imports.id", "academic_imports.account_id"],
            name="fk_academic_change_import", ondelete="CASCADE",
        ),
        Index("ix_academic_changes_import_id", "import_id"),
        CheckConstraint("source IN ('pass', 'competences')", name="ck_academic_change_source"),
        CheckConstraint(
            "(revision = 1 AND previous_digest IS NULL) OR "
            "(revision > 1 AND previous_digest IS NOT NULL)",
            name="ck_academic_change_revision",
        ),
    )

    account_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source: Mapped[str] = mapped_column(String(16), primary_key=True)
    entity_key: Mapped[str] = mapped_column(String(96), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    import_id: Mapped[str] = mapped_column(String(36))
    previous_digest: Mapped[str | None] = mapped_column(String(64))
    entity_digest: Mapped[str | None] = mapped_column(String(64))
    revision_digest: Mapped[str] = mapped_column(String(64))
