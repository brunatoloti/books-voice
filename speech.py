from __future__ import annotations

import asyncio
import re

import edge_tts
import streamlit as st

from text_cleanup import repair_spaced_initial


ABBREVIATIONS = {
    "sr.": "senhor",
    "sra.": "senhora",
    "srta.": "senhorita",
    "dr.": "doutor",
    "dra.": "doutora",
    "prof.": "professor",
    "profa.": "professora",
}

ROMAN_CONTEXT_PATTERN = re.compile(
    r"\b(cap[ií]tulo|parte|livro|seção|ato|volume)\s+([IVXLCDM]+)\b",
    flags=re.IGNORECASE,
)
VALID_ROMAN_PATTERN = re.compile(
    r"M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})"
)
FOOTNOTE_PATTERN = re.compile(
    r"\s*(?:\[\d{1,3}\]|\((?:nota|n\.)\s*\d{1,3}\))",
    flags=re.IGNORECASE,
)
TERMINAL_PUNCTUATION = ".!?…:;"
SPACED_LETTERS_PATTERN = re.compile(
    r"(?<!\w)(?:[^\W\d_]\s+){3,}[^\W\d_](?!\w)",
    flags=re.UNICODE,
)


def parse_pronunciations(value: str) -> tuple[tuple[str, str], ...]:
    """Parse one ``written = spoken`` pronunciation rule per line."""
    entries: dict[str, tuple[str, str]] = {}
    for line_number, raw_line in enumerate(str(value or "").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(
                f"Pronúncia inválida na linha {line_number}. Use: termo = pronúncia"
            )
        written, spoken = (part.strip() for part in line.split("=", 1))
        if not written or not spoken:
            raise ValueError(
                f"Pronúncia inválida na linha {line_number}. Use: termo = pronúncia"
            )
        entries[written.casefold()] = (written, spoken)
    return tuple(sorted(entries.values(), key=lambda entry: len(entry[0]), reverse=True))


def _roman_to_int(value: str) -> int:
    if not value or not VALID_ROMAN_PATTERN.fullmatch(value.upper()):
        return 0
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    total = 0
    previous = 0
    for character in reversed(value.upper()):
        current = values[character]
        total += -current if current < previous else current
        previous = max(previous, current)
    return total


def _normalize_roman_context(match: re.Match[str]) -> str:
    label, roman = match.groups()
    number = _roman_to_int(roman)
    return f"{label} {number}" if number else match.group(0)


def _replace_pronunciation(text: str, written: str, spoken: str) -> str:
    prefix = r"(?<!\w)" if written[0].isalnum() else ""
    suffix = r"(?!\w)" if written[-1].isalnum() else ""
    return re.sub(
        f"{prefix}{re.escape(written)}{suffix}",
        lambda _match: spoken,
        text,
        flags=re.IGNORECASE,
    )


def _collapse_spaced_letters(text: str) -> str:
    return SPACED_LETTERS_PATTERN.sub(
        lambda match: re.sub(r"\s+", "", match.group(0)),
        text,
    )


def _sentence_case_heading(value: str) -> str:
    letters = [character for character in value if character.isalpha()]
    if len(letters) >= 4 and all(character.isupper() for character in letters):
        return value.capitalize()
    return value


def _normalize_paragraph(paragraph: str) -> str:
    paragraph = re.sub(r"[\t \f\v]+", " ", paragraph).strip()
    paragraph = _collapse_spaced_letters(paragraph)
    paragraph = FOOTNOTE_PATTERN.sub("", paragraph)
    for abbreviation, expanded in ABBREVIATIONS.items():
        paragraph = re.sub(
            rf"(?<!\w){re.escape(abbreviation)}",
            expanded,
            paragraph,
            flags=re.IGNORECASE,
        )
    return ROMAN_CONTEXT_PATTERN.sub(_normalize_roman_context, paragraph)


def prepare_text_for_speech(
    text: str,
    pronunciations: str = "",
    chapter_title: str = "",
) -> str:
    """Normalize EPUB text while preserving pauses that help narration."""
    paragraphs = [
        _normalize_paragraph(part)
        for part in re.split(r"\r?\n+", str(text or ""))
        if part.strip()
    ]
    paragraphs = [paragraph for paragraph in paragraphs if paragraph]
    context = "\n\n".join(paragraphs)
    paragraphs = [
        repair_spaced_initial(paragraph, context=context) for paragraph in paragraphs
    ]

    if paragraphs and chapter_title:
        normalized_first = re.sub(r"\W+", " ", paragraphs[0]).strip().casefold()
        normalized_title = re.sub(
            r"\W+", " ", _normalize_paragraph(chapter_title)
        ).strip().casefold()
        if normalized_first == normalized_title:
            paragraphs[0] = _sentence_case_heading(paragraphs[0])
            if paragraphs[0][-1] not in TERMINAL_PUNCTUATION:
                paragraphs[0] += "."

    normalized = "\n\n".join(paragraphs)
    for written, spoken in parse_pronunciations(pronunciations):
        normalized = _replace_pronunciation(normalized, written, spoken)
    return normalized


@st.cache_data(show_spinner=False, max_entries=300)
def generate_audio(
    text: str,
    voice: str,
    rate: int,
    pronunciations: str = "",
    chapter_title: str = "",
) -> bytes:
    narration_text = prepare_text_for_speech(
        text,
        pronunciations=pronunciations,
        chapter_title=chapter_title,
    )

    async def synthesize() -> bytes:
        communication = edge_tts.Communicate(
            text=narration_text,
            voice=voice,
            rate=f"{rate:+d}%",
        )
        audio_parts: list[bytes] = []
        async for chunk in communication.stream():
            if chunk["type"] == "audio":
                audio_parts.append(chunk["data"])
        if not audio_parts:
            raise RuntimeError("O serviço de voz não retornou áudio.")
        return b"".join(audio_parts)

    return asyncio.run(synthesize())
