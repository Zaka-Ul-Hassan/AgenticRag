"""Extract DOCX paragraph/table order and OCR embedded images with Cohere vision.
Provides docx extractor functionality.
"""

import io
import logging
import zipfile

from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image

from app.core.exceptions import DocumentExtractionError
from app.ingestion.extractors.base import OCRJob
from app.presentation.schemas.extraction import (
    ExtractedImage,
    ExtractedLine,
    ExtractedTable,
    ExtractedTableCell,
    PageExtraction,
)

logger = logging.getLogger(__name__)
_MAX_IMAGE_PIXELS = 40_000_000


def extract_docx_structure(
    content: bytes,
) -> tuple[list[PageExtraction], list[OCRJob], list[str]]:
    """Read DOCX content in body order; layout positions are not available in DOCX XML."""
    try:
        _validate_archive(content)
        document = Document(io.BytesIO(content))
    except Exception as exc:
        raise DocumentExtractionError("The uploaded file could not be opened as DOCX.") from exc

    pages = [_new_page(1)]
    jobs: list[OCRJob] = []
    table_number = 0
    image_number = 0
    paragraph_number = 0
    for element in document.element.body.iterchildren():
        if element.tag == qn("w:p"):
            paragraph_number += 1
            paragraph = Paragraph(element, document)
            text = " ".join(paragraph.text.split())
            if text:
                pages[-1].lines.append(
                    ExtractedLine(
                        text=text,
                        coordinate_system="document_order",
                    )
                )
            image_jobs = _paragraph_images(
                paragraph,
                document,
                len(pages),
                paragraph_number,
                image_number,
            )
            if image_jobs:
                image_number += len(image_jobs)
                pages[-1].images.extend(job.target_image for job in image_jobs)
                jobs.extend(image_jobs)

            page_breaks = sum(
                1
                for node in element.iter()
                if node.tag == qn("w:lastRenderedPageBreak")
                or (
                    node.tag == qn("w:br")
                    and node.get(qn("w:type")) == "page"
                )
            )
            for _ in range(page_breaks):
                pages.append(_new_page(len(pages) + 1))

        elif element.tag == qn("w:tbl"):
            table_number += 1
            table = Table(element, document)
            table_rows: list[list[ExtractedTableCell]] = []
            seen_cells = set()
            for row_index, row in enumerate(table.rows):
                table_cells: list[ExtractedTableCell] = []
                row_text: list[str] = []
                for column_index, cell in enumerate(row.cells):
                    if cell._tc in seen_cells:
                        continue
                    seen_cells.add(cell._tc)
                    text = " ".join(cell.text.split())
                    row_text.append(text)
                    table_cells.append(
                        ExtractedTableCell(
                            row=row_index,
                            column=column_index,
                            text=text,
                        )
                    )
                    for paragraph in cell.paragraphs:
                        paragraph_number += 1
                        image_jobs = _paragraph_images(
                            paragraph,
                            document,
                            len(pages),
                            paragraph_number,
                            image_number,
                        )
                        if image_jobs:
                            image_number += len(image_jobs)
                            pages[-1].images.extend(job.target_image for job in image_jobs)
                            jobs.extend(image_jobs)
                table_rows.append(table_cells)
                if any(row_text):
                    pages[-1].lines.append(
                        ExtractedLine(
                            text=" | ".join(row_text),
                            coordinate_system="document_order",
                        )
                    )
            pages[-1].tables.append(
                ExtractedTable(
                    id=f"t{table_number}",
                    rows=table_rows,
                )
            )

    for page in pages:
        page.text = "\n".join(line.text for line in page.lines)
        page.read_method = "docx_structure"

    warnings = [
        "DOCX page numbers use explicit page breaks; automatic layout depends on the viewer."
    ]
    return pages, jobs, warnings


def _new_page(page_number: int) -> PageExtraction:
    """Create an empty page result in document order."""
    return PageExtraction(
        page_number=page_number,
        coordinate_system="document_order",
        read_method="docx_structure",
    )


def _paragraph_images(
    paragraph: Paragraph,
    document: object,
    page_number: int,
    paragraph_number: int,
    first_image_number: int,
) -> list[OCRJob]:
    """Build OCR jobs for images embedded in a paragraph."""
    jobs: list[OCRJob] = []
    for blip in paragraph._p.iter(qn("a:blip")):
        relationship_id = blip.get(qn("r:embed"))
        if not relationship_id:
            continue
        try:
            relationship = document.part.related_parts.get(relationship_id)
            if relationship is None:
                continue
            with Image.open(io.BytesIO(relationship.blob)) as image:
                width, height = image.size
                if width * height > _MAX_IMAGE_PIXELS:
                    raise DocumentExtractionError(
                        "An embedded DOCX image exceeds the pixel limit."
                    )
                image.load()
                output = io.BytesIO()
                image.convert("RGB").save(output, format="PNG")
                image_bytes = output.getvalue()
        except DocumentExtractionError:
            raise
        except Exception as exc:
            logger.warning(
                "Could not decode an embedded DOCX image in paragraph %s: %s",
                paragraph_number,
                exc,
            )
            continue

        image_number = first_image_number + len(jobs) + 1
        extracted_image = ExtractedImage(
            id=f"docx-i{image_number}",
            page_number=page_number,
            width=width,
            height=height,
            media_type="image/png",
            source="docx_embedded",
            location_note=(
                f"Document order: paragraph {paragraph_number}, image {image_number}; "
                "DOCX does not expose final rendered page coordinates."
            ),
        )
        jobs.append(
            OCRJob(
                page_number=page_number,
                target_image=extracted_image,
                image_bytes=image_bytes,
                media_type="image/png",
                image_dimensions=(width, height),
                is_page_ocr=False,
                location_note=extracted_image.location_note,
            )
        )
    return jobs


def _validate_archive(content: bytes) -> None:
    """Reject malformed or oversized DOCX ZIP archives."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
            if len(members) > 10_000:
                raise DocumentExtractionError("The DOCX archive contains too many files.")
            if not {"[Content_Types].xml", "word/document.xml"}.issubset(
                archive.namelist()
            ):
                raise DocumentExtractionError("The uploaded ZIP is not a DOCX document.")
            uncompressed_size = sum(member.file_size for member in members)
            if uncompressed_size > 100 * 1024 * 1024:
                raise DocumentExtractionError("The DOCX expands beyond the 100 MB limit.")
            for member in members:
                if member.file_size and not member.compress_size:
                    raise DocumentExtractionError("The DOCX contains an invalid ZIP entry.")
                if (
                    member.compress_size
                    and member.file_size / member.compress_size > 1000
                ):
                    raise DocumentExtractionError(
                        "The DOCX contains a suspiciously compressed ZIP entry."
                    )
    except DocumentExtractionError:
        raise
    except (OSError, zipfile.BadZipFile) as exc:
        raise DocumentExtractionError("The uploaded file is not a valid DOCX archive.") from exc
