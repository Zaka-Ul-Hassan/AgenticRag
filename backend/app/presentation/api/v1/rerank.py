"""API endpoint for reranking candidate chunks against a query."""

from fastapi import APIRouter, HTTPException

from app.application.services.openrouter_rerank_service import rerank_chunks
from app.core.exceptions import (
    RerankingConfigurationError,
    RerankingProviderError,
)
from app.presentation.schemas.rerank import RerankRequest, RerankResponse
from app.presentation.schemas.response_schema import ResponseSchema

router = APIRouter()


@router.post(
    "/rerank",
    response_model=ResponseSchema[RerankResponse],
    responses={
        502: {"model": ResponseSchema[None]},
        503: {"model": ResponseSchema[None]},
    },
    tags=["reranking"],
)
async def rerank(
    request: RerankRequest,
) -> ResponseSchema[RerankResponse]:
    """Rank the submitted chunks by relevance to the query."""
    try:
        result = await rerank_chunks(request.query, request.chunks)
    except RerankingConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except RerankingProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return ResponseSchema[RerankResponse].success(
        data=result,
        message="Chunks reranked.",
    )
