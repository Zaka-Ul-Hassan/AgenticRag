"""Extract PDF text and table geometry before sending scanned content to vision OCR.
Provides pdf extractor functionality.
"""

import io
import re
from collections import defaultdict

import fitz
from PIL import Image

from app.core.config import settings
from app.core.exceptions import DocumentExtractionError
from app.ingestion.extractors.base import OCRJob
from app.presentation.schemas.extraction import (
    BoundingBox,
    ExtractedImage,
    ExtractedLine,
    ExtractedTable,
    ExtractedTableCell,
    ExtractedWord,
    PageExtraction,
)

_UNMAPPED_GLYPH = re.compile(r"\(cid:\d+\)|�")
_OCR_IMAGE_AREA_RATIO = 0.08
_INVISIBLE_TEXT_RATIO = 0.5


def extract_pdf_structure(
    content: bytes,
    file_name: str,
) -> tuple[list[PageExtraction], list[OCRJob], list[str]]:
    """Extract native PDF text/layout and identify scanned pages and text-bearing images."""
    try:
        document = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise DocumentExtractionError("The uploaded file could not be opened as a PDF.") from exc

    pages: list[PageExtraction] = []
    ocr_jobs: list[OCRJob] = []
    warnings: list[str] = []
    try:
        total_pages = document.page_count
        if total_pages == 0:
            raise DocumentExtractionError("The PDF contains no pages.")
        page_limit = settings.EXTRACTION_MAX_PDF_PAGES
        if total_pages > page_limit:
            warnings.append(
                f"Only the first {page_limit} of {total_pages} PDF pages were extracted."
            )

        for page_index in range(min(total_pages, page_limit)):
            source_page = document.load_page(page_index)
            page_number = page_index + 1
            width, height = float(source_page.rect.width), float(source_page.rect.height)
            page_warnings: list[str] = []
            raw_words = _page_words(source_page, page_warnings, page_number)
            native_text = " ".join(word.text for line in raw_words for word in line.words)
            lines = raw_words
            tables = _extract_tables(source_page, page_number, page_warnings)
            images, image_jobs = _page_images(
                document,
                source_page,
                page_number,
                width,
                height,
                page_warnings,
            )
            reason = _ocr_reason(source_page, native_text, images)

            page = PageExtraction(
                page_number=page_number,
                width=width,
                height=height,
                coordinate_system="pdf_points",
                read_method="text_layer",
                text="\n".join(line.text for line in lines),
                lines=lines,
                tables=tables,
                images=images,
                warnings=page_warnings,
            )
            pages.append(page)

            if reason:
                page.read_method = "ocr"
                page.ocr_reason = reason
                page.text = ""
                page.lines = []
                page.tables = []
                page_box = BoundingBox(x0=0, y0=0, x1=width, y1=height)
                page_image = ExtractedImage(
                    id=f"p{page_number}-render",
                    page_number=page_number,
                    box=page_box,
                    width=0,
                    height=0,
                    media_type="image/png",
                    source="page_render",
                    location_note=f"Full-page render; OCR reason: {reason}.",
                )
                page.images.append(page_image)
                page.warnings.append(f"Page sent to vision OCR: {reason}.")
                ocr_jobs.append(
                    OCRJob(
                        page_number=page_number,
                        target_image=page_image,
                        media_type="image/png",
                        pdf_page_index=page_index,
                        page_box=page_box,
                        is_page_ocr=True,
                    )
                )
            else:
                ocr_jobs.extend(image_jobs)
                if image_jobs:
                    page.read_method = "text_layer+image_ocr"
    except DocumentExtractionError:
        raise
    except Exception as exc:
        raise DocumentExtractionError(
            f"An error occurred while reading {file_name}."
        ) from exc
    finally:
        document.close()

    if not pages:
        raise DocumentExtractionError("The PDF contains no readable pages.")
    return pages, ocr_jobs, warnings


def render_pdf_page(content: bytes, page_index: int) -> bytes:
    """Render a scanned PDF page to a bounded PNG image for vision OCR."""
    try:
        document = fitz.open(stream=content, filetype="pdf")
        try:
            page = document.load_page(page_index)
            max_dimension = 4096
            scale = min(200 / 72, max_dimension / max(page.rect.width, page.rect.height))
            pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            output = io.BytesIO()
            image.save(output, format="PNG")
            return output.getvalue()
        finally:
            document.close()
    except Exception as exc:
        raise DocumentExtractionError("The scanned PDF page could not be rendered.") from exc


def extract_pdf_image(content: bytes, xref: int) -> tuple[bytes, str, int, int]:
    """Extract a PDF image by object reference and normalize it to a vision-safe format."""
    try:
        document = fitz.open(stream=content, filetype="pdf")
        try:
            extracted = document.extract_image(xref)
        finally:
            document.close()
        image = Image.open(io.BytesIO(extracted["image"]))
        width, height = image.size
        if width * height > 40_000_000:
            raise DocumentExtractionError("An embedded PDF image exceeds the pixel limit.")
        image.load()
        output = io.BytesIO()
        image.convert("RGB").save(output, format="PNG")
        return output.getvalue(), "image/png", width, height
    except DocumentExtractionError:
        raise
    except Exception as exc:
        raise DocumentExtractionError("An embedded PDF image could not be decoded.") from exc


def _page_words(
    page: fitz.Page,
    warnings: list[str],
    page_number: int,
) -> list[ExtractedLine]:
    """Extract positioned words and group them into page lines."""
    try:
        words = page.get_text("words", sort=True)
    except Exception:
        warnings.append(f"Page {page_number}: the embedded text layer could not be read.")
        return []

    grouped: dict[tuple[int, int], list[tuple[float, float, float, float, str]]] = (
        defaultdict(list)
    )
    for word in words:
        x0, y0, x1, y1, text, block_no, line_no = word[:7]
        if text.strip():
            grouped[(block_no, line_no)].append((x0, y0, x1, y1, text))

    lines: list[ExtractedLine] = []
    for group in grouped.values():
        group.sort(key=lambda word: (word[0], word[1]))
        extracted_words = [
            ExtractedWord(
                text=word[4],
                box=BoundingBox(x0=word[0], y0=word[1], x1=word[2], y1=word[3]),
            )
            for word in group
        ]
        lines.append(
            ExtractedLine(
                text=" ".join(word.text for word in extracted_words),
                box=BoundingBox(
                    x0=min(word[0] for word in group),
                    y0=min(word[1] for word in group),
                    x1=max(word[2] for word in group),
                    y1=max(word[3] for word in group),
                ),
                words=extracted_words,
                coordinate_system="pdf_points",
            )
        )
    return lines


def _extract_tables(
    page: fitz.Page,
    page_number: int,
    warnings: list[str],
) -> list[ExtractedTable]:
    """Detect PDF tables and preserve cell geometry."""
    tables: list[ExtractedTable] = []
    try:
        found_tables = page.find_tables().tables
    except Exception:
        warnings.append(f"Page {page_number}: native table detection was unavailable.")
        return tables

    for table_index, table in enumerate(found_tables, start=1):
        try:
            extracted_rows = table.extract()
            rows: list[list[ExtractedTableCell]] = []
            for row_index, values in enumerate(extracted_rows):
                row_cells = table.rows[row_index].cells
                cells = []
                for column_index, value in enumerate(values):
                    box = None
                    if column_index < len(row_cells) and row_cells[column_index] is not None:
                        x0, y0, x1, y1 = row_cells[column_index]
                        box = BoundingBox(x0=x0, y0=y0, x1=x1, y1=y1)
                    cells.append(
                        ExtractedTableCell(
                            row=row_index,
                            column=column_index,
                            text=(value or "").strip(),
                            box=box,
                        )
                    )
                rows.append(cells)
            x0, y0, x1, y1 = table.bbox
            if any(cell.text for row in rows for cell in row):
                tables.append(
                    ExtractedTable(
                        id=f"p{page_number}-t{table_index}",
                        box=BoundingBox(x0=x0, y0=y0, x1=x1, y1=y1),
                        rows=rows,
                    )
                )
        except Exception:
            warnings.append(
                f"Page {page_number}: a detected table could not be fully extracted."
            )
    return tables


def _page_images(
    document: fitz.Document,
    page: fitz.Page,
    page_number: int,
    page_width: float,
    page_height: float,
    warnings: list[str],
) -> tuple[list[ExtractedImage], list[OCRJob]]:
    """Collect page image placements and eligible OCR jobs."""
    images: list[ExtractedImage] = []
    jobs: list[OCRJob] = []
    page_area = max(page_width * page_height, 1.0)
    try:
        image_info = page.get_image_info(xrefs=True)
    except Exception:
        warnings.append(f"Page {page_number}: embedded images could not be enumerated.")
        return images, jobs

    for image_index, info in enumerate(image_info, start=1):
        bbox = fitz.Rect(info["bbox"]) & page.rect
        if bbox.is_empty:
            continue
        xref = int(info.get("xref") or 0)
        box = BoundingBox(x0=bbox.x0, y0=bbox.y0, x1=bbox.x1, y1=bbox.y1)
        media_type = "application/octet-stream"
        image_width = int(info.get("width") or 0)
        image_height = int(info.get("height") or 0)
        if xref:
            try:
                extracted = document.extract_image(xref)
                extension = extracted.get("ext", "").casefold()
                media_type = {
                    "jpg": "image/jpeg",
                    "jpeg": "image/jpeg",
                    "png": "image/png",
                    "webp": "image/webp",
                    "gif": "image/gif",
                    "tif": "image/tiff",
                    "tiff": "image/tiff",
                }.get(extension, "application/octet-stream")
                image_width = int(extracted.get("width") or image_width)
                image_height = int(extracted.get("height") or image_height)
            except Exception:
                warnings.append(
                    f"Page {page_number}: image {image_index} metadata could not be read."
                )

        image = ExtractedImage(
            id=f"p{page_number}-i{image_index}",
            page_number=page_number,
            box=box,
            width=image_width,
            height=image_height,
            media_type=media_type,
            source="embedded",
        )
        images.append(image)
        if (
            xref
            and bbox.get_area() / page_area >= _OCR_IMAGE_AREA_RATIO
            and media_type.startswith("image/")
        ):
            jobs.append(
                OCRJob(
                    page_number=page_number,
                    target_image=image,
                    media_type=media_type,
                    pdf_image_xref=xref,
                    page_box=box,
                    image_dimensions=(image_width, image_height),
                )
            )
    return images, jobs


def _ocr_reason(
    page: fitz.Page,
    text: str,
    images: list[ExtractedImage],
) -> str | None:
    """Decide whether native PDF text should be replaced by OCR."""
    text = text.strip()
    if not text and not images and not page.get_drawings():
        return None
    if len(text) < settings.EXTRACTION_OCR_MIN_TEXT_CHARS:
        return "little_text"
    unmapped = sum(len(match) for match in _UNMAPPED_GLYPH.findall(text))
    if unmapped / max(len(text), 1) > 0.05:
        return "broken_text"
    try:
        spans = page.get_texttrace()
        total = sum(len(span.get("chars", ())) for span in spans)
        invisible = sum(
            len(span.get("chars", ())) for span in spans if span.get("type") == 3
        )
        if total and invisible / total > _INVISIBLE_TEXT_RATIO:
            return "invisible_text_overlay"
    except Exception:
        pass
    return None
