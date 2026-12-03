"""Application service for model-backed chat requests.
It reuses the configured provider client across requests.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.infrastructure.llm.llm_client_factory import create_llm_client

if TYPE_CHECKING:
    from app.infrastructure.llm.cohere_llm import CohereLLM

_llm_client: CohereLLM | None = None


def _get_llm_client() -> CohereLLM:
    """Return the shared configured language model client."""
    global _llm_client
    if _llm_client is None:
        _llm_client = create_llm_client()
    return _llm_client


async def generate_chat_response(
    query: str,
    image: bytes | None = None,
    image_content_type: str | None = None,
) -> str:
    """Generate a chat reply using the configured language model."""
    return await _get_llm_client().chat(
        query=query,
        image=image,
        image_content_type=image_content_type,
    )


async def close_chat_service() -> None:
    """Clear the cached model adapter when the application shuts down."""
    global _llm_client
    _llm_client = None
