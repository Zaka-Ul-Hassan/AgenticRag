"""Application service coordinating native document extraction and Cohere vision OCR.
Provides extraction service functionality.
"""

import asyncio
import io
import json
import logging
import re
from pathlib import PurePosixPath
from typing import Any

from PIL import Image, ImageOps

from app.application.services.chat_service import generate_chat_response
from app.core.config import settings
from app.core.exceptions import (
    DocumentExtractionError,
    LLMProviderError,
    UnsupportedDocumentTypeError,
)
from app.ingestion.extractors.base import OCRJob
from app.ingestion.extractors.docx_extractor import extract_docx_structure
from app.ingestion.extractors.image_extractor import extract_image_frames
from app.ingestion.extractors.pdf_extractor import (
    extract_pdf_image,
    extract_pdf_structure,
    render_pdf_page,
)
from app.knowledge.prompt_loader import load_prompt
from app.presentation.schemas.extraction import (
    BoundingBox,
    ExtractedLine,
    ExtractedTable,
    ExtractedTableCell,
    ExtractionStatistics,
    FinalResponse,
    PageExtraction,
)

logger = logging.getLogger(__name__)
_SUPPORTED_IMAGE_EXTENSIONS = {".bmp", ".gif", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}
_MAX_VISION_IMAGE_BYTES = 12 * 1024 * 1024
_MAX_VISION_IMAGE_DIMENSION = 2048
_MAX_OCR_REGIONS = 2000
_MAX_OCR_TABLES = 100


async def extract_document(
    file_name: str,
    content: bytes,
) -> FinalResponse:
    """Extract a PDF, DOCX, or raster image and return layout/OCR status details."""
    safe_name = _safe_file_name(file_name)
    if not content:
        raise DocumentExtractionError("The uploaded file is empty.")
    max_bytes = settings.EXTRACTION_MAX_UPLOAD_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise DocumentExtractionError(
            f"The uploaded file exceeds the {settings.EXTRACTION_MAX_UPLOAD_MB} MB limit."
        )

    extension = PurePosixPath(safe_name).suffix.casefold()
    if extension == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise DocumentExtractionError("The uploaded file does not have a valid PDF header.")
        media_type = "application/pdf"
        pages, jobs, warnings = await asyncio.to_thread(
            extract_pdf_structure,
            content,
            safe_name,
        )
    elif extension == ".docx":
        media_type = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        pages, jobs, warnings = await asyncio.to_thread(extract_docx_structure, content)
    elif extension in _SUPPORTED_IMAGE_EXTENSIONS:
        pages, jobs, warnings, media_type = await asyncio.to_thread(
            extract_image_frames,
            content,
        )
    else:
        raise UnsupportedDocumentTypeError(
            "Supported file types are PDF, DOCX, PNG, JPEG, WebP, GIF, TIFF, and BMP."
        )

    logger.info(
        "Document extraction started: file=%s pages=%s OCR jobs=%s",
        safe_name,
        len(pages),
        len(jobs),
    )
    pages_by_number = {page.page_number: page for page in pages}
    ocr_limit = settings.EXTRACTION_MAX_OCR_UNITS
    for job_index, job in enumerate(jobs):
        page = pages_by_number[job.page_number]
        if job_index >= ocr_limit:
            _skip_ocr_job(job, page)
            warnings.append(
                f"OCR stopped at the configured limit of {ocr_limit} images/pages."
            )
            continue

        try:
            image_bytes, image_type, width, height = await _load_ocr_image(content, job)
            image_bytes, image_type = await asyncio.to_thread(
                _prepare_vision_image,
                image_bytes,
            )
            job.target_image.width = width
            job.target_image.height = height
            response_text = await generate_chat_response(
                query=load_prompt("vision-ocr"),
                image=image_bytes,
                image_content_type=image_type,
            )
            result = _parse_ocr_response(response_text)
            _apply_ocr_result(job, page, result)
            logger.info(
                "Vision OCR succeeded: file=%s page=%s image=%s page_ocr=%s",
                safe_name,
                job.page_number,
                job.target_image.id,
                job.is_page_ocr,
            )
        except (DocumentExtractionError, LLMProviderError, ValueError, TypeError) as exc:
            _fail_ocr_job(job, page, str(exc))
            logger.warning(
                "Vision OCR failed: file=%s page=%s image=%s error=%s",
                safe_name,
                job.page_number,
                job.target_image.id,
                exc,
            )
        except Exception as exc:
            _fail_ocr_job(job, page, "The OCR provider returned an unexpected error.")
            logger.exception(
                "Unexpected vision OCR failure: file=%s page=%s image=%s",
                safe_name,
                job.page_number,
                job.target_image.id,
            )

    jobs_by_page: dict[int, list[OCRJob]] = {}
    for job in jobs:
        jobs_by_page.setdefault(job.page_number, []).append(job)

    for page in pages:
        _update_page_ocr_status(page, jobs_by_page.get(page.page_number, []))
        page.word_count = len(page.text.split())
        page.character_count = len(page.text)
    full_text = "\n\n".join(page.text.strip() for page in pages if page.text.strip())
    statistics = _statistics(pages, jobs, full_text)
    has_ocr_issues = statistics.page_ocr_failed + statistics.image_ocr_failed > 0
    has_skips = statistics.ocr_skipped > 0
    return FinalResponse(
        file_name=safe_name,
        media_type=media_type,
        status="partial" if has_ocr_issues or has_skips else "done",
        full_text=full_text,
        pages=pages,
        statistics=statistics,
        warnings=warnings,
    )


async def _load_ocr_image(
    content: bytes,
    job: OCRJob,
) -> tuple[bytes, str, int, int]:
    """Load an image for a vision OCR job."""
    if job.image_bytes is not None:
        image_bytes = job.image_bytes
        image_type = job.media_type
        dimensions = job.image_dimensions
    elif job.pdf_page_index is not None:
        image_bytes = await asyncio.to_thread(
            render_pdf_page,
            content,
            job.pdf_page_index,
        )
        image_type = "image/png"
        dimensions = None
    elif job.pdf_image_xref is not None:
        image_bytes, image_type, width, height = await asyncio.to_thread(
            extract_pdf_image,
            content,
            job.pdf_image_xref,
        )
        dimensions = (width, height)
    else:
        raise DocumentExtractionError("The OCR image source is unavailable.")

    try:
        with Image.open(io.BytesIO(image_bytes)) as image:
            width, height = dimensions or image.size
    except Exception as exc:
        raise DocumentExtractionError("The image could not be decoded for OCR.") from exc
    return image_bytes, image_type, width, height


def _prepare_vision_image(image_bytes: bytes) -> tuple[bytes, str]:
    """Resize and encode an image for the vision provider."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as source_image:
            image = ImageOps.exif_transpose(source_image).convert("RGB")
            image.thumbnail(
                (_MAX_VISION_IMAGE_DIMENSION, _MAX_VISION_IMAGE_DIMENSION),
                Image.Resampling.LANCZOS,
            )
            output = io.BytesIO()
            image.save(output, format="PNG", optimize=True)
            prepared = output.getvalue()
            prepared_type = "image/png"
            if len(prepared) > _MAX_VISION_IMAGE_BYTES:
                output = io.BytesIO()
                image.save(output, format="JPEG", quality=88, optimize=True)
                prepared = output.getvalue()
                prepared_type = "image/jpeg"
            if len(prepared) > _MAX_VISION_IMAGE_BYTES:
                raise DocumentExtractionError(
                    "The image remains too large to send to the OCR provider."
                )
            return prepared, prepared_type
    except DocumentExtractionError:
        raise
    except Exception as exc:
        raise DocumentExtractionError("The image could not be prepared for OCR.") from exc


def _parse_ocr_response(raw: str) -> dict[str, Any]:
    """Validate and parse the provider OCR response."""
    candidate = raw.strip()
    if candidate.startswith("```"):
        candidate = candidate.removeprefix("```json").removeprefix("```").strip()
        if candidate.endswith("```"):
            candidate = candidate[:-3].strip()
    try:
        payload = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise ValueError("The OCR model did not return valid JSON.") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
        raise ValueError("The OCR model response is missing its text field.")
    regions = payload.get("regions", [])
    tables = payload.get("tables", [])
    if not isinstance(regions, list) or not isinstance(tables, list):
        raise ValueError("The OCR model returned invalid region or table data.")
    if len(regions) > _MAX_OCR_REGIONS or len(tables) > _MAX_OCR_TABLES:
        raise ValueError("The OCR model returned more layout data than allowed.")
    for region in regions:
        if not isinstance(region, dict) or not isinstance(region.get("text"), str):
            raise ValueError("The OCR model returned an invalid text region.")
        if region.get("box") is not None and not isinstance(region["box"], dict):
            raise ValueError("The OCR model returned invalid region coordinates.")
    for table in tables:
        if not isinstance(table, dict) or not isinstance(table.get("rows"), list):
            raise ValueError("The OCR model returned an invalid table.")
        if any(
            not isinstance(row, list)
            or any(not isinstance(cell, str) for cell in row)
            for row in table["rows"]
        ):
            raise ValueError("The OCR model returned invalid table cells.")
        if table.get("box") is not None and not isinstance(table["box"], dict):
            raise ValueError("The OCR model returned invalid table coordinates.")
    return payload


def _apply_ocr_result(
    job: OCRJob,
    page: PageExtraction,
    result: dict[str, Any],
) -> None:
    """Store OCR text, regions, and tables on the page."""
    fallback_text = result["text"].strip()
    coordinate_system = (
        page.coordinate_system if job.page_box is not None else "image_pixels"
    )
    ocr_lines = _make_ocr_lines(
        result.get("regions", []),
        job,
        coordinate_system,
    )
    text = "\n".join(line.text for line in ocr_lines) or fallback_text
    expected_regions = len(
        [
            region
            for region in result.get("regions", [])
            if isinstance(region, dict)
            and isinstance(region.get("text"), str)
            and region["text"].strip()
        ]
    )
    boxes_without_coordinates = sum(line.box is None for line in ocr_lines)
    if boxes_without_coordinates:
        page.warnings.append(
            f"Cohere could not estimate locations for "
            f"{boxes_without_coordinates} of {expected_regions} OCR text regions."
        )
    if not ocr_lines and text:
        ocr_lines = [
            ExtractedLine(
                text=text,
                coordinate_system=coordinate_system,
                box_source="llm_estimate",
            )
        ]

    ocr_tables = _make_ocr_tables(
        result.get("tables", []),
        job,
        len(page.tables),
    )
    if not ocr_tables:
        ocr_tables = _infer_ocr_key_value_table(
            result.get("regions", []),
            job,
            len(page.tables),
        )
    job.target_image.ocr_status = "succeeded"
    job.target_image.ocr_text = text
    job.target_image.ocr_error = None
    if job.is_page_ocr or job.target_image.source == "uploaded_image":
        page.text = text
        page.lines = ocr_lines
        page.tables.extend(ocr_tables)
        page.ocr_status = "succeeded"
        page.ocr_error = None
    elif text:
        page.text = "\n\n".join(part for part in (page.text, f"[Image OCR]\n{text}") if part)
        page.lines.extend(ocr_lines)
        page.tables.extend(ocr_tables)


def _make_ocr_lines(
    regions: list[Any],
    job: OCRJob,
    coordinate_system: str,
) -> list[ExtractedLine]:
    """Create schema lines from OCR regions."""
    lines: list[ExtractedLine] = []
    for region in regions:
        if not isinstance(region, dict) or not isinstance(region.get("text"), str):
            continue
        text = region["text"].strip()
        if not text:
            continue
        box = _map_normalized_box(region.get("box"), job)
        lines.append(
            ExtractedLine(
                text=text,
                box=box,
                box_source="llm_estimate",
                coordinate_system=coordinate_system,
            )
        )
    if lines and all(line.box is not None for line in lines):
        lines.sort(key=lambda line: (line.box.y0, line.box.x0))
    return lines


def _infer_ocr_key_value_table(
    regions: list[Any],
    job: OCRJob,
    table_index: int,
) -> list[ExtractedTable]:
    """Infer a key/value table from repeated OCR rows when the model omitted it."""
    positioned: list[tuple[str, BoundingBox]] = []
    delimited_rows: list[list[tuple[str, BoundingBox | None]]] = []
    for region in regions:
        if not isinstance(region, dict) or not isinstance(region.get("text"), str):
            continue
        text = region["text"].strip()
        if not text:
            continue
        box = _map_normalized_box(region.get("box"), job)
        if box is not None:
            positioned.append((text, box))
        match = re.fullmatch(r"\s*(.{1,80}?)\s*[:：]\s*(.+?)\s*", text)
        if match:
            delimited_rows.append(
                [
                    (match.group(1).strip(), box),
                    (match.group(2).strip(), box),
                ]
            )

    rows = _group_positioned_ocr_regions(positioned)
    positioned_rows = _select_repeated_ocr_rows([row for row in rows if len(row) >= 2])
    positioned_rows = _filter_consistent_ocr_columns(positioned_rows, job)
    paired_rows: list[list[tuple[str, BoundingBox | None]]]
    if len(positioned_rows) < 2:
        paired_rows = delimited_rows
    else:
        paired_rows = [
            [(text, box) for text, box in row]
            for row in positioned_rows
        ]
    if len(paired_rows) < 2:
        return []

    table_rows: list[list[ExtractedTableCell]] = []
    boxes = [
        box
        for row in paired_rows
        for _, box in row
    ]
    for row_index, row in enumerate(paired_rows):
        table_rows.append(
            [
                ExtractedTableCell(
                    row=row_index,
                    column=column_index,
                    text=text,
                    box=box,
                )
                for column_index, (text, box) in enumerate(row)
            ]
        )

    known_boxes = [box for box in boxes if box is not None]
    table_box = (
        BoundingBox(
            x0=min(box.x0 for box in known_boxes),
            y0=min(box.y0 for box in known_boxes),
            x1=max(box.x1 for box in known_boxes),
            y1=max(box.y1 for box in known_boxes),
        )
        if known_boxes
        else None
    )
    return [
        ExtractedTable(
            id=f"p{job.page_number}-ocr-t{table_index + 1}",
            box=table_box,
            rows=table_rows,
            source="llm_ocr",
        )
    ]


def _filter_consistent_ocr_columns(
    rows: list[list[tuple[str, BoundingBox]]],
    job: OCRJob,
) -> list[list[tuple[str, BoundingBox]]]:
    """Keep repeated rows whose text regions align to the same column starts."""
    if len(rows) < 2:
        return []
    image_width = (
        job.page_box.x1 - job.page_box.x0
        if job.page_box is not None
        else (job.image_dimensions[0] if job.image_dimensions is not None else 0)
    )
    if image_width <= 0:
        return []
    anchors = [box.x0 for _, box in rows[0]]
    tolerance = image_width * 0.08
    aligned_rows = [
        row
        for row in rows
        if len(row) == len(anchors)
        and all(
            abs(box.x0 - anchor) <= tolerance
            for anchor, (_, box) in zip(anchors, row)
        )
    ]
    return aligned_rows if len(aligned_rows) >= 2 else []


def _group_positioned_ocr_regions(
    regions: list[tuple[str, BoundingBox]],
) -> list[list[tuple[str, BoundingBox]]]:
    """Group positioned OCR regions whose boxes overlap on the same visual row."""
    rows: list[list[tuple[str, BoundingBox]]] = []
    for region in sorted(regions, key=lambda item: (item[1].y0, item[1].x0)):
        text, box = region
        for row in rows:
            row_top = min(member_box.y0 for _, member_box in row)
            row_bottom = max(member_box.y1 for _, member_box in row)
            overlap = min(box.y1, row_bottom) - max(box.y0, row_top)
            if overlap >= 0.5 * min(box.y1 - box.y0, row_bottom - row_top):
                row.append((text, box))
                break
        else:
            rows.append([(text, box)])
    for row in rows:
        row.sort(key=lambda item: item[1].x0)
    return rows


def _select_repeated_ocr_rows(
    rows: list[list[tuple[str, BoundingBox]]],
) -> list[list[tuple[str, BoundingBox]]]:
    """Keep the densest contiguous group of repeated rows, excluding isolated footers."""
    if len(rows) <= 2:
        return rows
    rows.sort(
        key=lambda row: sum((box.y0 + box.y1) / 2 for _, box in row) / len(row)
    )
    centers = [
        sum((box.y0 + box.y1) / 2 for _, box in row) / len(row)
        for row in rows
    ]
    gaps = [right - left for left, right in zip(centers, centers[1:])]
    minimum_gap = min(gaps)
    row_heights = [max(box.y1 - box.y0 for _, box in row) for row in rows]
    threshold = max(minimum_gap * 2.5, max(row_heights) * 2)

    groups: list[list[list[tuple[str, BoundingBox]]]] = []
    current = [rows[0]]
    for gap, row in zip(gaps, rows[1:]):
        if gap > threshold:
            groups.append(current)
            current = []
        current.append(row)
    groups.append(current)
    return max(groups, key=len)


def _make_ocr_tables(
    tables: list[Any],
    job: OCRJob,
    first_table_index: int,
) -> list[ExtractedTable]:
    """Create schema tables from OCR output."""
    extracted_tables: list[ExtractedTable] = []
    for table_index, table in enumerate(tables, start=1):
        if not isinstance(table, dict) or not isinstance(table.get("rows"), list):
            continue
        rows: list[list[ExtractedTableCell]] = []
        valid = True
        for row_index, row in enumerate(table["rows"]):
            if not isinstance(row, list):
                valid = False
                break
            rows.append(
                [
                    ExtractedTableCell(
                        row=row_index,
                        column=column_index,
                        text=cell,
                    )
                    for column_index, cell in enumerate(row)
                    if isinstance(cell, str)
                ]
            )
        if not valid:
            continue
        extracted_tables.append(
            ExtractedTable(
                id=f"p{job.page_number}-ocr-t{first_table_index + table_index}",
                box=_map_normalized_box(table.get("box"), job),
                rows=rows,
                source="llm_ocr",
            )
        )
    return extracted_tables


def _map_normalized_box(
    raw_box: Any,
    job: OCRJob,
) -> BoundingBox | None:
    """Map normalized OCR coordinates to source coordinates."""
    if not isinstance(raw_box, dict):
        return None
    try:
        x0, y0, x1, y1 = (
            float(raw_box[key]) for key in ("x0", "y0", "x1", "y1")
        )
    except (KeyError, TypeError, ValueError):
        return None
    if not (0 <= x0 <= x1 <= 1 and 0 <= y0 <= y1 <= 1):
        return None

    if job.page_box is not None:
        box = job.page_box
        width, height = box.x1 - box.x0, box.y1 - box.y0
        return BoundingBox(
            x0=box.x0 + x0 * width,
            y0=box.y0 + y0 * height,
            x1=box.x0 + x1 * width,
            y1=box.y0 + y1 * height,
        )
    if job.image_dimensions is not None:
        width, height = job.image_dimensions
        return BoundingBox(
            x0=x0 * width,
            y0=y0 * height,
            x1=x1 * width,
            y1=y1 * height,
        )
    return None


def _update_page_ocr_status(page: PageExtraction, jobs: list[OCRJob]) -> None:
    """Aggregate OCR job outcomes into the page-level status."""
    statuses = [job.target_image.ocr_status for job in jobs]
    if "failed" in statuses:
        page.ocr_status = "failed"
        page.ocr_error = next(
            (
                job.target_image.ocr_error
                for job in jobs
                if job.target_image.ocr_status == "failed"
            ),
            None,
        )
    elif "skipped" in statuses:
        page.ocr_status = "skipped"
        page.ocr_error = next(
            (
                job.target_image.ocr_error
                for job in jobs
                if job.target_image.ocr_status == "skipped"
            ),
            None,
        )
    elif "succeeded" in statuses:
        page.ocr_status = "succeeded"
        page.ocr_error = None


def _skip_ocr_job(job: OCRJob, page: PageExtraction) -> None:
    """Record an OCR job skipped by the processing limit."""
    job.target_image.ocr_status = "skipped"
    job.target_image.ocr_error = "The per-document OCR limit was reached."
    page.warnings.append(
        f"OCR skipped for {job.target_image.id}: the configured per-document limit was reached."
    )
    if job.is_page_ocr:
        page.ocr_status = "skipped"
        page.read_method = "ocr_skipped"
        page.ocr_error = job.target_image.ocr_error


def _fail_ocr_job(job: OCRJob, page: PageExtraction, message: str) -> None:
    """Record an OCR job failure on its page."""
    job.target_image.ocr_status = "failed"
    job.target_image.ocr_error = message
    page.warnings.append(f"OCR failed for {job.target_image.id}: {message}")
    if job.is_page_ocr:
        page.ocr_status = "failed"
        page.ocr_error = message
        page.read_method = "failed"


def _statistics(
    pages: list[PageExtraction],
    jobs: list[OCRJob],
    full_text: str,
) -> ExtractionStatistics:
    """Summarize extraction and OCR results."""
    page_jobs = [job for job in jobs if job.is_page_ocr]
    word_count = len(full_text.split())
    return ExtractionStatistics(
        page_count=len(pages),
        text_layer_pages=sum(
            page.read_method in {"text_layer", "text_layer+image_ocr", "docx_structure"}
            for page in pages
        ),
        page_ocr_attempted=sum(
            job.target_image.ocr_status in {"succeeded", "failed"} for job in page_jobs
        ),
        page_ocr_succeeded=sum(
            job.target_image.ocr_status == "succeeded" for job in page_jobs
        ),
        page_ocr_failed=sum(job.target_image.ocr_status == "failed" for job in page_jobs),
        images_found=sum(
            image.source != "page_render" for page in pages for image in page.images
        ),
        image_ocr_attempted=sum(
            image.ocr_status in {"succeeded", "failed"}
            for page in pages
            for image in page.images
            if image.source != "page_render"
        ),
        image_ocr_succeeded=sum(
            image.ocr_status == "succeeded"
            for page in pages
            for image in page.images
            if image.source != "page_render"
        ),
        image_ocr_failed=sum(
            image.ocr_status == "failed"
            for page in pages
            for image in page.images
            if image.source != "page_render"
        ),
        ocr_skipped=sum(
            image.ocr_status == "skipped"
            for page in pages
            for image in page.images
        ),
        tables_found=sum(len(page.tables) for page in pages),
        word_count=word_count,
        character_count=sum(page.character_count for page in pages),
    )


def _safe_file_name(file_name: str) -> str:
    """Reduce an upload name to its filename component."""
    name = file_name.replace("\\", "/").rsplit("/", maxsplit=1)[-1].strip()
    return name or "uploaded-document"


