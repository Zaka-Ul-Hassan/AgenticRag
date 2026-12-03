"""Health endpoint using the shared API response envelope.
The response confirms the API process is serving requests.
"""

from fastapi import APIRouter

from app.presentation.schemas.response_schema import ResponseSchema

router = APIRouter()


@router.get("/health", response_model=ResponseSchema[dict[str, str]])
async def health() -> ResponseSchema[dict[str, str]]:
    """Report that the API is healthy."""
    return ResponseSchema[dict[str, str]].success(data={"status": "ok"})
