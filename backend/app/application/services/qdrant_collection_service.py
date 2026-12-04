"""Create hybrid dense and sparse collections in the configured Qdrant cluster."""

from qdrant_client import QdrantClient, models

from app.core.config import settings
from app.core.exceptions import QdrantConfigurationError
from app.presentation.schemas.qdrant import HybridCollectionResponse

DENSE_VECTOR_NAME = "dense"
DENSE_VECTOR_SIZE = 1024
SPARSE_VECTOR_NAME = "sparse"


def create_hybrid_collection() -> HybridCollectionResponse:
    """Create the configured Qdrant collection with dense and sparse vectors."""
    endpoint = settings.CLUSTER_ENDPOINT.strip()
    collection_name = settings.COLLECTION_NAME.strip()
    if not endpoint:
        raise QdrantConfigurationError("CLUSTER_ENDPOINT must be configured.")
    if not collection_name:
        raise QdrantConfigurationError("COLLECTION_NAME must be configured.")

    client = QdrantClient(
        url=endpoint,
        api_key=settings.QDRANT_API_KEY.strip() or None,
    )
    try:
        created = client.create_collection(
            collection_name=collection_name,
            vectors_config={
                DENSE_VECTOR_NAME: models.VectorParams(
                    size=DENSE_VECTOR_SIZE,
                    distance=models.Distance.COSINE,
                )
            },
            sparse_vectors_config={
                SPARSE_VECTOR_NAME: models.SparseVectorParams(
                    modifier=models.Modifier.IDF,
                )
            },
        )
        if not created:
            raise RuntimeError("Qdrant did not create the collection.")
    finally:
        client.close()

    return HybridCollectionResponse(
        collection_name=collection_name,
        dense_vector_name=DENSE_VECTOR_NAME,
        dense_vector_size=DENSE_VECTOR_SIZE,
        sparse_vector_name=SPARSE_VECTOR_NAME,
        created=True,
    )
