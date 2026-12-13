"""Watch an official page for changes. `page` is a local file OR an https URL."""

import hashlib
from pathlib import Path

from engine import StepError
from knowledge.web import fetch_text


def read_page(page: str) -> str:
    if page.startswith(("http://", "https://")):
        return fetch_text(page)
    path = Path(page)
    if not path.exists():
        raise StepError(f"source page not found: {page}")
    return path.read_text(encoding="utf-8")


def detect_change(ctx, page: str, card_id: str):
    """Compare the page hash with the hash saved in the active card."""
    text = read_page(page)
    page_hash = hashlib.sha256(text.encode()).hexdigest()[:12]
    card = ctx.services["store"].active(card_id)
    changed = page_hash != card.get("source_hash")
    ctx.note(f"page hash {page_hash}, card has {card.get('source_hash')} -> changed={changed}")
    return {"changed": changed, "page_text": text, "page_hash": page_hash, "card": card}


def register(registry):
    registry.add("source.detect_change", detect_change)  # read-only: no compensation
