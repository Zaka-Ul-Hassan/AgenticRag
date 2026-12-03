"""Chat endpoint for text prompts with optional image input.
Responses use the generic API envelope shared by backend endpoints.
"""

from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.application.services.chat_service import generate_chat_response
from app.core.config import settings
from app.core.exceptions import LLMProviderError
from app.presentation.schemas.chat import ChatRequest, ChatResponse
from app.presentation.schemas.response_schema import ResponseSchema

router = APIRouter()


@router.post(
    "/chat",
    response_model=ResponseSchema[ChatResponse],
    responses={
        400: {"model": ResponseSchema[None]},
        415: {"model": ResponseSchema[None]},
        422: {"model": ResponseSchema[None]},
        502: {"model": ResponseSchema[None]},
    },
    tags=["chat"],
)
async def chat(
    query: Annotated[str, Form(min_length=1)],
    image: Annotated[UploadFile | None, File()] = None,
) -> ResponseSchema[ChatResponse]:
    """Generate a model response from the submitted text and optional image."""
    if not query.strip():
        raise HTTPException(status_code=422, detail="The query must not be blank.")
    request = ChatRequest(query=query.strip())
    image_bytes = None
    image_content_type = None
    if image is not None:
        image_content_type = (
            image.content_type.casefold() if image.content_type is not None else None
        )
        supported_image_types = {
            "image/png",
            "image/jpeg",
            "image/webp",
            "image/gif",
        }
        if image_content_type is None or not image_content_type.startswith("image/"):
            raise HTTPException(
                status_code=415,
                detail="The uploaded file must be an image.",
            )
        if image_content_type not in supported_image_types:
            raise HTTPException(
                status_code=415,
                detail="The uploaded image must be PNG, JPEG, WebP, or GIF.",
            )
        image_bytes = await image.read()
        if not image_bytes:
            raise HTTPException(status_code=400, detail="The uploaded image is empty.")

    try:
        answer = await generate_chat_response(
            query=request.query,
            image=image_bytes,
            image_content_type=image_content_type,
        )
    except LLMProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return ResponseSchema[ChatResponse].success(
        data=ChatResponse(
            answer=answer,
            provider=settings.LLM_PROVIDER,
            model=settings.LLM_MODEL,
        ),
        message="Chat completed.",
    )
