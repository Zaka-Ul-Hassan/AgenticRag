"""Decode uploaded raster images and prepare bounded frame-by-frame OCR jobs.
Provides image extractor functionality.
"""

import io
import logging
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import settings
from app.core.exceptions import DocumentExtractionError
from app.ingestion.extractors.base import OCRJob
from app.presentation.schemas.extraction import (
    BoundingBox,
    ExtractedImage,
    PageExtraction,
)

logger = logging.getLogger(__name__)
_SUPPORTED_IMAGE_FORMATS = {"BMP", "GIF", "JPEG", "PNG", "TIFF", "WEBP"}
_MAX_IMAGE_PIXELS = 40_000_000


def extract_image_frames(
    content: bytes,
) -> tuple[list[PageExtraction], list[OCRJob], list[str], str]:
    """Decode supported raster formats one frame at a time."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(content))
    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        UnidentifiedImageError,
        OSError,
        ValueError,
    ) as exc:
        raise DocumentExtractionError("The uploaded file is not a readable image.") from exc

    pages: list[PageExtraction] = []
    jobs: list[OCRJob] = []
    warnings_list: list[str] = []
    try:
        image_format = (image.format or "").upper()
        if image_format not in _SUPPORTED_IMAGE_FORMATS:
            raise DocumentExtractionError("This image format is not supported.")
        media_type = {
            "BMP": "image/bmp",
            "GIF": "image/gif",
            "JPEG": "image/jpeg",
            "PNG": "image/png",
            "TIFF": "image/tiff",
            "WEBP": "image/webp",
        }[image_format]
        frame_count = int(getattr(image, "n_frames", 1))
        frame_limit = settings.EXTRACTION_MAX_IMAGE_FRAMES
        if frame_count > frame_limit:
            warnings_list.append(
                f"Only the first {frame_limit} of {frame_count} image frames were extracted."
            )

        for frame_index in range(min(frame_count, frame_limit)):
            page_number = frame_index + 1
            try:
                image.seek(frame_index)
                width, height = image.size
                if width * height > _MAX_IMAGE_PIXELS:
                    raise DocumentExtractionError(
                        f"Image frame {page_number} exceeds the pixel limit."
                    )
                frame = image.copy()
                if frame_count == 1:
                    frame = ImageOps.exif_transpose(frame)
                frame.load()
                width, height = frame.size
                rgb_frame = frame.convert("RGB")
                output = io.BytesIO()
                rgb_frame.save(output, format="PNG")
                frame_bytes = output.getvalue()
            except Exception as exc:
                logger.warning("Could not decode image frame %s: %s", page_number, exc)
                failed_image = ExtractedImage(
                    id=f"frame-{page_number}",
                    page_number=page_number,
                    width=0,
                    height=0,
                    media_type=media_type,
                    source="uploaded_image",
                    ocr_status="failed",
                    ocr_error="The image frame could not be decoded.",
                )
                page = PageExtraction(
                    page_number=page_number,
                    coordinate_system="image_pixels",
                    read_method="failed",
                    ocr_status="failed",
                    ocr_error=str(exc),
                    images=[failed_image],
                    warnings=[f"Frame {page_number} could not be decoded."],
                )
                pages.append(page)
                continue

            page_box = BoundingBox(x0=0, y0=0, x1=width, y1=height)
            extracted_image = ExtractedImage(
                id=f"frame-{page_number}",
                page_number=page_number,
                box=page_box,
                width=width,
                height=height,
                media_type="image/png",
                source="uploaded_image",
            )
            page = PageExtraction(
                page_number=page_number,
                width=float(width),
                height=float(height),
                coordinate_system="image_pixels",
                read_method="image_ocr",
                ocr_reason="uploaded_image",
                images=[extracted_image],
            )
            pages.append(page)
            jobs.append(
                OCRJob(
                    page_number=page_number,
                    target_image=extracted_image,
                    image_bytes=frame_bytes,
                    media_type="image/png",
                    image_dimensions=(width, height),
                    is_page_ocr=False,
                )
            )
    except DocumentExtractionError:
        raise
    except Exception as exc:
        raise DocumentExtractionError("The uploaded image could not be decoded.") from exc
    finally:
        image.close()

    if not pages:
        raise DocumentExtractionError("No readable image frames were found.")
    return pages, jobs, warnings_list, media_type
