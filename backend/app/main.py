"""FastAPI application setup and lifecycle.
Shared provider resources are released when the server shuts down.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.application.services.chat_service import close_chat_service
from app.presentation.api.middleware.error_handler import register_error_handlers
from app.presentation.api.v1.router import api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application-scoped provider resources."""
    try:
        yield
    finally:
        await close_chat_service()


def create_app() -> FastAPI:
    """Create the configured FastAPI application."""
    app = FastAPI(title="Agentic RAG", lifespan=lifespan)
    app.include_router(api_router, prefix="/api/v1")
    register_error_handlers(app)
    return app


app = create_app()
