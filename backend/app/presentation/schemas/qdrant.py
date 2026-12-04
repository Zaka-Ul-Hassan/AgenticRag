"""Response models for Qdrant collection management."""

from pydantic import BaseModel


class HybridCollectionResponse(BaseModel):
    """Created collection configuration for hybrid vector search."""

    collection_name: str
    dense_vector_name: str
    dense_vector_size: int
    sparse_vector_name: str
    created: bool
