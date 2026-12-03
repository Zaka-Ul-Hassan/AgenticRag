"""SQLAlchemy model for searchable metadata about generated table views."""

from __future__ import annotations

import uuid

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Index, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base


class AnalyticsTableCatalog(Base):
    """Describe generated views, their columns, examples, and embedding."""

    __tablename__ = "table_catalog"
    __table_args__ = (
        Index(
            "ix_table_catalog_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    table_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("extracted_tables.id", ondelete="CASCADE"),
        primary_key=True,
    )
    view_name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    columns: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
    )
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1024))
