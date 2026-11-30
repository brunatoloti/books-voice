from __future__ import annotations

import re


def _normalized_heading(value: object) -> str:
    normalized = re.sub(r"\s+", " ", str(value or "")).strip().casefold()
    return normalized.rstrip(".!?…:;").strip()


def chapter_paragraphs(chapter: dict) -> list[str]:
    """Return readable paragraphs from both current and legacy saved books.

    Books already stored in Google Sheets contain narration segments rather
    than the original EPUB markup. Line breaks kept during extraction recover
    most paragraph boundaries; a segment boundary is also a safe fallback for
    older content.
    """
    paragraphs: list[str] = []
    for segment in chapter.get("segments", []):
        parts = re.split(r"\n+", str(segment))
        paragraphs.extend(part.strip() for part in parts if part.strip())

    title = _normalized_heading(chapter.get("title", ""))
    if paragraphs:
        first = _normalized_heading(paragraphs[0])
        if title and first == title:
            paragraphs.pop(0)
    return paragraphs
