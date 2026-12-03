"""Structured response models for document extraction and OCR.
Provides extraction functionality.
"""

from typing import Literal

from pydantic import BaseModel, Field


class BoundingBox(BaseModel):
    """Top-left-origin coordinates in the containing page or image."""

    x0: float
    y0: float
    x1: float
    y1: float


class ExtractedWord(BaseModel):
    text: str
    box: BoundingBox | None = None


class ExtractedLine(BaseModel):
    text: str
    box: BoundingBox | None = None
    words: list[ExtractedWord] = Field(default_factory=list)
    box_source: Literal["document", "llm_estimate"] = "document"
    coordinate_system: Literal["pdf_points", "image_pixels", "document_order"]


class ExtractedTableCell(BaseModel):
    row: int
    column: int
    text: str
    box: BoundingBox | None = None


class ExtractedTable(BaseModel):
    id: str
    box: BoundingBox | None = None
    rows: list[list[ExtractedTableCell]] = Field(default_factory=list)
    source: Literal["document", "llm_ocr"] = "document"


class ExtractedImage(BaseModel):
    id: str
    page_number: int
    box: BoundingBox | None = None
    width: int
    height: int
    media_type: str
    source: Literal["embedded", "page_render", "uploaded_image", "docx_embedded"]
    ocr_status: Literal["not_needed", "succeeded", "failed", "skipped"] = "not_needed"
    ocr_text: str = ""
    ocr_error: str | None = None
    location_note: str | None = None


class PageExtraction(BaseModel):
    page_number: int
    width: float | None = None
    height: float | None = None
    coordinate_system: Literal["pdf_points", "image_pixels", "document_order"]
    read_method: Literal[
        "text_layer",
        "ocr",
        "text_layer+image_ocr",
        "docx_structure",
        "image_ocr",
        "ocr_skipped",
        "failed",
    ]
    ocr_reason: str | None = None
    text: str = ""
    word_count: int = 0
    character_count: int = 0
    lines: list[ExtractedLine] = Field(default_factory=list)
    tables: list[ExtractedTable] = Field(default_factory=list)
    images: list[ExtractedImage] = Field(default_factory=list)
    ocr_status: Literal["not_needed", "succeeded", "failed", "skipped"] = "not_needed"
    ocr_error: str | None = None
    warnings: list[str] = Field(default_factory=list)


class ExtractionStatistics(BaseModel):
    page_count: int
    text_layer_pages: int
    page_ocr_attempted: int
    page_ocr_succeeded: int
    page_ocr_failed: int
    images_found: int
    image_ocr_attempted: int
    image_ocr_succeeded: int
    image_ocr_failed: int
    ocr_skipped: int
    tables_found: int
    word_count: int
    character_count: int


class FinalResponse(BaseModel):
    """Complete extraction result, including per-page OCR and layout details."""

    file_name: str
    media_type: str
    status: Literal["done", "partial"]
    full_text: str
    pages: list[PageExtraction]
    statistics: ExtractionStatistics
    warnings: list[str] = Field(default_factory=list)
