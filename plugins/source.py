"""Watch an official page (here: a local text file) for changes."""

import hashlib
from pathlib import Path

from engine import StepError


def detect_change(ctx, page: str, card_id: str):
    """Compare the page hash with the hash saved in the active card."""
    path = Path(page)
    if not path.exists():
        raise StepError(f"source page not found: {page}")
    text = path.read_text(encoding="utf-8")
    page_hash = hashlib.sha256(text.encode()).hexdigest()[:12]
    card = ctx.services["store"].active(card_id)
    changed = page_hash != card.get("source_hash")
    ctx.note(f"page hash {page_hash}, card has {card.get('source_hash')} -> changed={changed}")
    return {"changed": changed, "page_text": text, "page_hash": page_hash, "card": card}


def register(registry):
    registry.add("source.detect_change", detect_change)  # read-only: no compensation
