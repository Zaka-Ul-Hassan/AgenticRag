"""Document upload and structured extraction endpoints.
Provides documents functionality.
"""

from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.application.services.extraction_service import extract_document
from app.core.config import settings
from app.core.exceptions import DocumentExtractionError, UnsupportedDocumentTypeError
from app.presentation.schemas.extraction import FinalResponse
from app.presentation.schemas.response_schema import ResponseSchema

router = APIRouter()


@router.post(
    "/documents/extract",
    response_model=ResponseSchema[FinalResponse],
    responses={
        413: {"model": ResponseSchema[None]},
        415: {"model": ResponseSchema[None]},
        422: {"model": ResponseSchema[None]},
    },
    tags=["documents"],
    summary="Extract text, tables, images, and OCR from an uploaded document",
)
async def extract_uploaded_document(
    file: Annotated[
        UploadFile,
        File(description="PDF, DOCX, or supported raster image."),
    ],
) -> ResponseSchema[FinalResponse]:
    """Return page-level text, locations, tables, and OCR success/failure statistics."""
    max_bytes = settings.EXTRACTION_MAX_UPLOAD_MB * 1024 * 1024
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        await file.close()
        raise HTTPException(
            status_code=413,
            detail=f"The uploaded file exceeds the {settings.EXTRACTION_MAX_UPLOAD_MB} MB limit.",
        )
    try:
        result = await extract_document(file.filename or "", content)
    except UnsupportedDocumentTypeError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except DocumentExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        await file.close()

    message = (
        "Document extracted."
        if result.status == "done"
        else "Document partially extracted; see page warnings and OCR statistics."
    )
    return ResponseSchema[FinalResponse].success(data=result, message=message)
