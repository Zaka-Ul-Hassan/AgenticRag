"""Shared types used by document extractors and the OCR orchestration service.
Provides base functionality.
"""

from dataclasses import dataclass
from typing import Literal

from app.presentation.schemas.extraction import BoundingBox, ExtractedImage


@dataclass
class OCRJob:
    """An image or PDF page waiting for vision OCR."""

    page_number: int
    target_image: ExtractedImage
    media_type: str
    image_bytes: bytes | None = None
    pdf_page_index: int | None = None
    pdf_image_xref: int | None = None
    page_box: BoundingBox | None = None
    is_page_ocr: bool = False
    image_dimensions: tuple[int, int] | None = None
    location_note: str | None = None

    @property
    def source_kind(self) -> Literal["bytes", "pdf_page", "pdf_image"]:
        """Identify the source type for this OCR task."""
        if self.pdf_page_index is not None:
            return "pdf_page"
        if self.pdf_image_xref is not None:
            return "pdf_image"
        return "bytes"
