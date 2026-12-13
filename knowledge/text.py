"""Very small text helpers (no ML): words, overlap score, dates, links."""

from __future__ import annotations

import re

_WORD = re.compile(r"[^\W_]{3,}", re.UNICODE)
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_URL = re.compile(r"https?://[^\s)\"'>]+")


def words(text: str) -> set[str]:
    return {word.lower() for word in _WORD.findall(text or "")}


def jaccard(a: str, b: str) -> float:
    """Similarity 0..1 of two texts by shared words. Used for duplicate checks."""
    left, right = words(a), words(b)
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def iso_dates(text: str) -> list[str]:
    return ["-".join(m.groups()) for m in _ISO_DATE.finditer(text or "")]


def urls(text: str) -> list[str]:
    return [url.rstrip(".,;") for url in _URL.findall(text or "")]
