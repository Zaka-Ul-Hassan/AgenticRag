"""Load model prompt sections from the Markdown prompt catalog.
Prompt resources are resolved relative to this module, not the process directory.
"""

import re
from functools import lru_cache
from pathlib import Path

_PROMPT_FILE = Path(__file__).with_name("vision_ocr_instructions.md")


@lru_cache(maxsize=16)
def load_prompt(name: str) -> str:
    """Load a named prompt section from the Markdown catalog."""
    content = _PROMPT_FILE.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^##\s+", content)
    for section in sections[1:]:
        title, separator, body = section.partition("\n")
        if separator and title.strip().casefold() == name.casefold():
            prompt = body.strip()
            if prompt:
                return prompt
            break
    raise LookupError(f"Prompt section {name!r} is missing or empty in {_PROMPT_FILE}.")
