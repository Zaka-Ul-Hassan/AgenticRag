"""Registers the active version-one API routes.
Registers the active version-one API routes.
"""
from fastapi import APIRouter

from app.presentation.api.v1 import (
    chat,
    collections,
    documents,
    embeddings,
    health,
    rerank,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(chat.router)
api_router.include_router(documents.router)
api_router.include_router(embeddings.router)
api_router.include_router(collections.router)
api_router.include_router(rerank.router)
