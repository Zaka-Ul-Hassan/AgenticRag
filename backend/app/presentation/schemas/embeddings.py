"""Request and response models for dense and sparse text embeddings."""

from enum import Enum
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class EmbeddingMode(str, Enum):
    """Supported text embedding representations."""

    DENSE = "dense"
    SPARSE = "sparse"


class EmbeddingRequest(BaseModel):
    """Text and representation requested from the embeddings API."""

    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1),
    ] = Field(description="Text to embed.")
    mode: EmbeddingMode = Field(description="Select dense or sparse embeddings.")


class SparseEmbeddingData(BaseModel):
    """Sparse vector represented by non-zero dimension indices and weights."""

    indices: list[int]
    values: list[float]


class EmbeddingResponse(BaseModel):
    """Embedding result and the model used to generate it."""

    mode: EmbeddingMode
    model: str
    embedding: list[float] | SparseEmbeddingData
