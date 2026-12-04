"""OpenRouter client for reranking text chunks."""

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.core.exceptions import (
    RerankingConfigurationError,
    RerankingProviderError,
)
from app.presentation.schemas.rerank import (
    RerankResponse,
    RerankedChunk,
)

_OPENROUTER_RERANK_URL = "https://openrouter.ai/api/v1/rerank"


class _ProviderResult(BaseModel):
    index: int
    relevance_score: float


class _ProviderResponse(BaseModel):
    results: list[_ProviderResult]


async def rerank_chunks(query: str, chunks: list[str]) -> RerankResponse:
    """Rerank chunks against a query using the configured OpenRouter model."""
    api_key = settings.OPENROUTER_API_KEY.strip()
    if not api_key:
        raise RerankingConfigurationError("OPENROUTER_API_KEY must be configured.")

    model = settings.OPENROUTER_RERANK_MODEL
    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            response = await client.post(
                _OPENROUTER_RERANK_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "query": query,
                    "documents": chunks,
                },
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise RerankingProviderError(
                f"OpenRouter reranking failed with HTTP {exc.response.status_code}."
            ) from exc
        except httpx.RequestError as exc:
            raise RerankingProviderError(
                "Could not communicate with OpenRouter."
            ) from exc

    try:
        provider_response = _ProviderResponse.model_validate(response.json())
    except (ValueError, ValidationError) as exc:
        raise RerankingProviderError(
            "OpenRouter returned an invalid reranking response."
        ) from exc

    indexes = [result.index for result in provider_response.results]
    if len(indexes) != len(chunks) or set(indexes) != set(range(len(chunks))):
        raise RerankingProviderError(
            "OpenRouter returned an incomplete or invalid ranking."
        )

    return RerankResponse(
        model=model,
        results=[
            RerankedChunk(
                index=result.index,
                relevance_score=result.relevance_score,
                chunk=chunks[result.index],
            )
            for result in provider_response.results
        ],
    )
