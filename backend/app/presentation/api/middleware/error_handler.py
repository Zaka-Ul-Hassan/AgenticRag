"""API exception handlers for generic response envelopes.
HTTP and request-validation failures retain their appropriate status codes.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.presentation.schemas.response_schema import ResponseSchema


def register_error_handlers(app: FastAPI) -> None:
    """Register generic envelopes for expected API errors."""

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        """Return HTTP errors in the generic response shape."""
        return JSONResponse(
            status_code=exc.status_code,
            content=ResponseSchema[None].error(str(exc.detail)).model_dump(),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_exception(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        """Return request-validation errors in the generic response shape."""
        return JSONResponse(
            status_code=422,
            content=ResponseSchema[None].error("Request validation failed.").model_dump(),
        )
