from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.presentation.api.v1.router import api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup: init db engine, vector store, tracing, etc.
    yield
    # shutdown: dispose connections


def create_app() -> FastAPI:
    app = FastAPI(title="Agentic RAG", lifespan=lifespan)
    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
