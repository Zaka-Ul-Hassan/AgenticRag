"""Request and response models for chat API operations.
The request is submitted as multipart form data with an optional image upload.
"""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


class ChatRequest(BaseModel):
    """Text prompt submitted to the chat endpoint."""

    query: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1),
    ] = Field(description="Text prompt for the model.")


class ChatResponse(BaseModel):
    """Generated chat answer and the model configuration used."""

    answer: str
    provider: str
    model: str
