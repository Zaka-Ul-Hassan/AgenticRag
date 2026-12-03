"""SQLAlchemy model for rows preserved from arbitrary extracted tables."""

from __future__ import annotations

import uuid

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base


class AnalyticsExtractedRow(Base):
    """Keep original row values as JSON and deduplicate by table and row hash."""

    __tablename__ = "extracted_rows"
    __table_args__ = (
        UniqueConstraint("table_id", "row_hash", name="uq_extracted_rows_table_hash"),
        Index("ix_extracted_rows_data_gin", "data", postgresql_using="gin"),
        CheckConstraint("page_number > 0", name="ck_extracted_rows_page_number"),
        CheckConstraint("row_index >= 0", name="ck_extracted_rows_row_index"),
        {"comment": "Original extracted values are preserved in data."},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    table_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("extracted_tables.id", ondelete="CASCADE"),
        nullable=False,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    data: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    row_hash: Mapped[str] = mapped_column(Text, nullable=False)
