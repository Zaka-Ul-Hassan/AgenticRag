"""Request and response models for chunk reranking."""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

NonEmptyText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
]


class RerankRequest(BaseModel):
    """Query and candidate text chunks to rerank."""

    query: NonEmptyText = Field(description="Search query used to rank the chunks.")
    chunks: list[NonEmptyText] = Field(
        min_length=1,
        description="Candidate text chunks to rank by relevance.",
    )


class RerankedChunk(BaseModel):
    """A chunk ranked by the provider with its original input index."""

    index: int
    relevance_score: float
    chunk: str


class RerankResponse(BaseModel):
    """Ranked chunks and the model that produced the ranking."""

    model: str
    results: list[RerankedChunk]
