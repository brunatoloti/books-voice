from __future__ import annotations

import re


SPACED_INITIAL_PATTERN = re.compile(
    r"^(?P<prefix>\s*[“”‘’\"'—–-]?\s*)"
    r"(?P<initial>[^\W\d_])\s+(?P<remainder>[^\W\d_]+)\b",
    flags=re.UNICODE,
)

# These common opening words are safe to repair even when they appear only
# once in a chapter. Less common candidates are repaired only if the complete
# word also appears elsewhere in the available context.
COMMON_DROP_CAP_WORDS = {
    "aquela",
    "aquele",
    "como",
    "depois",
    "ela",
    "ele",
    "então",
    "era",
    "esta",
    "este",
    "foi",
    "mas",
    "não",
    "quando",
    "uma",
}


def repair_spaced_initial(text: str, context: str = "") -> str:
    """Join an EPUB drop cap that was extracted as ``N ão``."""
    value = str(text or "")
    match = SPACED_INITIAL_PATTERN.match(value)
    if not match:
        return value

    initial = match.group("initial")
    remainder = match.group("remainder")
    if not initial.isupper() or not remainder.islower():
        return value

    joined = f"{initial}{remainder}"
    appears_elsewhere = re.search(
        rf"(?<!\w){re.escape(joined)}(?!\w)",
        str(context or ""),
        flags=re.IGNORECASE,
    )
    if joined.casefold() not in COMMON_DROP_CAP_WORDS and not appears_elsewhere:
        return value

    return f"{match.group('prefix')}{joined}{value[match.end():]}"
