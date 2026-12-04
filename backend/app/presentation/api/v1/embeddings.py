"""Text embedding API for dense and BM25 sparse vectors."""

from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool

from app.application.services.embedding_service import generate_embedding
from app.presentation.schemas.embeddings import (
    EmbeddingRequest,
    EmbeddingResponse,
)
from app.presentation.schemas.response_schema import ResponseSchema

router = APIRouter()


@router.post(
    "/embeddings",
    response_model=ResponseSchema[EmbeddingResponse],
    tags=["embeddings"],
)
async def create_embedding(
    request: EmbeddingRequest,
) -> ResponseSchema[EmbeddingResponse]:
    """Embed text using the dense or sparse model selected by the request."""
    embedding = await run_in_threadpool(
        generate_embedding,
        request.text,
        request.mode,
    )
    return ResponseSchema[EmbeddingResponse].success(
        data=embedding,
        message="Embedding generated.",
    )
