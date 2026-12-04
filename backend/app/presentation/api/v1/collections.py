"""Qdrant collection management endpoints."""

from fastapi import APIRouter, HTTPException
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
from starlette.concurrency import run_in_threadpool

from app.application.services.qdrant_collection_service import (
    create_hybrid_collection,
)
from app.core.exceptions import QdrantConfigurationError
from app.presentation.schemas.qdrant import HybridCollectionResponse
from app.presentation.schemas.response_schema import ResponseSchema

router = APIRouter()


@router.post(
    "/collections",
    response_model=ResponseSchema[HybridCollectionResponse],
    responses={
        409: {"model": ResponseSchema[None]},
        502: {"model": ResponseSchema[None]},
        503: {"model": ResponseSchema[None]},
    },
    tags=["qdrant"],
)
async def create_collection() -> ResponseSchema[HybridCollectionResponse]:
    """Create the configured collection in the existing Qdrant cluster."""
    try:
        collection = await run_in_threadpool(create_hybrid_collection)
    except QdrantConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except UnexpectedResponse as exc:
        if exc.status_code == 409:
            raise HTTPException(
                status_code=409,
                detail="The configured Qdrant collection already exists.",
            ) from exc
        raise HTTPException(
            status_code=502,
            detail="Qdrant rejected the collection creation request.",
        ) from exc
    except ResponseHandlingException as exc:
        raise HTTPException(
            status_code=502,
            detail="Could not communicate with the configured Qdrant cluster.",
        ) from exc

    return ResponseSchema[HybridCollectionResponse].success(
        data=collection,
        message="Hybrid collection created.",
    )
