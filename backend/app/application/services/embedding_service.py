"""Generate dense or sparse text embeddings with Qdrant FastEmbed models."""

from functools import lru_cache

from fastembed import SparseTextEmbedding, TextEmbedding

from app.core.config import settings
from app.presentation.schemas.embeddings import (
    EmbeddingMode,
    EmbeddingResponse,
    SparseEmbeddingData,
)

DENSE_MODEL = "intfloat/multilingual-e5-large"


@lru_cache(maxsize=1)
def _get_dense_model() -> TextEmbedding:
    """Load the configured multilingual dense model once per process."""
    return TextEmbedding(model_name=DENSE_MODEL)


@lru_cache(maxsize=1)
def _get_sparse_model() -> SparseTextEmbedding:
    """Load the BM25 sparse model once per process."""
    return SparseTextEmbedding(model_name=settings.SPARSE_EMBEDDING_MODEL)


def generate_embedding(text: str, mode: EmbeddingMode) -> EmbeddingResponse:
    """Generate an embedding for one text using the selected model."""
    if mode is EmbeddingMode.DENSE:
        vectors = list(_get_dense_model().embed([text]))
        if not vectors:
            raise RuntimeError("The dense embedding model returned no vector.")
        return EmbeddingResponse(
            mode=mode,
            model=DENSE_MODEL,
            embedding=[float(value) for value in vectors[0]],
        )

    vectors = list(_get_sparse_model().embed([text]))
    if not vectors:
        raise RuntimeError("The sparse embedding model returned no vector.")
    vector = vectors[0]
    return EmbeddingResponse(
        mode=mode,
        model=settings.SPARSE_EMBEDDING_MODEL,
        embedding=SparseEmbeddingData(
            indices=[int(index) for index in vector.indices],
            values=[float(value) for value in vector.values],
        ),
    )
