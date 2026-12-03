
"""Plain Text / CSV / Markdown / JSON / XML Extractor.
Handles multiple encodings, including Arabic (Windows-1256, ISO-8859-6, UTF-8). Uses chardet for auto-detection, with a confidence threshold and an Arabic-priority fallback order (see _read_with_encoding for details).
"""

import logging
from pathlib import Path

import chardet

logger = logging.getLogger(__name__)

# Below this confidence, chardet's guess is not trusted — we go straight to
# the fallback list instead. Short Arabic files in particular are often
# misdetected (e.g. as windows-1252) with confidence as low as ~0.3.
CHARDET_CONFIDENCE_THRESHOLD = 0.6

# Fallback order, Arabic-priority. windows-1256 / iso-8859-6 are tried before
# latin-1 / cp1252 on purpose: latin-1 accepts virtually any byte sequence
# without raising, so it "succeeds" even on Arabic bytes it's decoding
# incorrectly — letting it run first would silently mask text that should
# have been decoded as windows-1256.
ENCODINGS_TO_TRY = [
    "utf-8",
    "utf-8-sig",    # UTF-8 with BOM (common in Windows Arabic files)
    "windows-1256", # Arabic Windows encoding
    "iso-8859-6",   # Arabic ISO encoding
    "utf-16",
    "cp1252",
    "latin-1",      # Tried last: almost never fails, so a "success" here
                     # doesn't mean it's correct — only trust it once
                     # Arabic-aware encodings have already been ruled out.
]


def extract_text(file_path: str) -> dict:
    """Read a text file and return its extracted line data."""
    logger.info(f"Opening text file: {Path(file_path).name}")

    try:
        text = _read_with_encoding(file_path)
    except Exception as e:
        logger.exception(f"Unhandled error while reading text file: {file_path}")
        return _error(f"Failed to read file: {e}")

    if text is None:
        return _error(f"Could not decode file with any known encoding: {file_path}")

    # Split by lines first to preserve row structure, then clean up extra
    # whitespace within each line while keeping lines separate.
    lines = text.splitlines()
    cleaned_lines = [" ".join(line.split()) for line in lines if line.strip()]
    fixed = "\n".join(cleaned_lines)

    page_entry = {
        "page": 1,
        "method": "plain_text",
        "text": fixed,
        "word_count": len(fixed.split()),
        "char_count": len(fixed),
    }

    logger.info(f"Successfully extracted text from file: {Path(file_path).name}")

    return {
        "status": "done",
        "extractor": "text_extractor",
        "page_count": 1,
        "full_text": fixed,
        "pages": [page_entry],
    }


def _read_with_encoding(file_path: str) -> str | None:
    """Try chardet first (only if confident enough), then a fallback list ordered to favor correctly decoding Arabic over silently \"succeeding\" with the wrong encoding."""
    try:
        with open(file_path, "rb") as f:
            raw = f.read()
    except (OSError, PermissionError) as e:
        logger.error(f"Could not open file for reading: {file_path}: {e}")
        return None

    if not raw:
        logger.info(f"File is empty: {Path(file_path).name}")
        return ""

    detected = chardet.detect(raw)
    enc = detected.get("encoding")
    confidence = detected.get("confidence") or 0.0

    if enc and confidence >= CHARDET_CONFIDENCE_THRESHOLD:
        try:
            text = raw.decode(enc)
            logger.info(f"Heuristic encoding detection: {enc} with confidence {confidence:.2f}")
            return text
        except Exception:
            pass
    elif enc:
        logger.info(
            f"chardet guessed '{enc}' with low confidence ({confidence:.2f}); "
            f"skipping it and using the Arabic-priority fallback list instead."
        )

    # Fallback: try each encoding in order (Arabic-priority).
    for fallback_enc in ENCODINGS_TO_TRY:
        try:
            text = raw.decode(fallback_enc, errors="strict")
            logger.info(f"File successfully decoded with fallback encoding: {fallback_enc}")
            return text
        except (UnicodeDecodeError, LookupError):
            continue

    # Last resort: ignore bad chars.
    try:
        logger.warning(f"Using lenient decoding for file: {Path(file_path).name}")
        return raw.decode("utf-8", errors="ignore")
    except Exception:
        logger.error(f"Failed to decode file: {Path(file_path).name}")
        return None


def _error(msg: str) -> dict:
    """Build a failure response for text extraction."""
    logger.error(msg)
    return {"status": "error", "extractor": "text_extractor", "error": msg,
            "page_count": 0, "full_text": "", "pages": []}