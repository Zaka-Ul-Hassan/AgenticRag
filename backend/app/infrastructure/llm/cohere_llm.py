"""Cohere client adapter for text and image chat requests.
Provides cohere llm functionality.
"""

import base64
from typing import Any

import litellm
from litellm.exceptions import APIError

from app.core.exceptions import LLMProviderError


class CohereLLM:
    """Call the configured Cohere chat model through LiteLLM."""

    def __init__(self, model: str, api_key: str) -> None:
        """Create an adapter for the configured Cohere model."""
        if not api_key.strip():
            raise LLMProviderError("COHERE_API_KEY must be configured.")
        self._model = model
        self._api_key = api_key

    async def chat(
        self,
        query: str,
        image: bytes | None = None,
        image_content_type: str | None = None,
    ) -> str:
        """Generate a response from text and an optional image."""
        if image is not None and image_content_type not in {
            "image/png",
            "image/jpeg",
            "image/webp",
            "image/gif",
        }:
            raise LLMProviderError("Cohere does not support this image content type.")

        content: str | list[dict[str, Any]] = query
        if image is not None:
            encoded_image = base64.b64encode(image).decode("ascii")
            content = [
                {"type": "text", "text": query},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{image_content_type};base64,{encoded_image}",
                    },
                },
            ]

        try:
            response = await litellm.acompletion(
                model=f"cohere_chat/{self._model}",
                messages=[{"role": "user", "content": content}],
                api_key=self._api_key,
            )
        except APIError as exc:
            raise LLMProviderError("Cohere rejected the chat request.") from exc

        answer = response.choices[0].message.content
        if not isinstance(answer, str) or not answer.strip():
            raise LLMProviderError("Cohere returned an empty answer.")
        return answer.strip()
