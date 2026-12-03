"""Create a client for the configured language model provider.
Provider selection is driven by environment-loaded application settings.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.config import settings

if TYPE_CHECKING:
    from app.infrastructure.llm.cohere_llm import CohereLLM


def create_llm_client() -> CohereLLM:
    """Create the client for the configured language model provider."""
    if settings.LLM_PROVIDER.casefold() != "cohere":
        raise ValueError(f"Unsupported LLM provider: {settings.LLM_PROVIDER}")

    from app.infrastructure.llm.cohere_llm import CohereLLM

    return CohereLLM(
        model=settings.LLM_MODEL,
        api_key=settings.COHERE_API_KEY,
    )
