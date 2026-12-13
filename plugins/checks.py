"""Automatic checks. A failed check is a permanent StepError (no retry)."""

from datetime import date
from urllib.parse import urlsplit

from engine import StepError
from knowledge.text import jaccard


def check_dates(ctx, card: dict, today: str):
    """valid_until must exist and not be in the past."""
    if not card.get("valid_until"):
        raise StepError("check failed: card has no valid_until date")
    if date.fromisoformat(card["valid_until"]) < date.fromisoformat(today):
        raise StepError(f"check failed: valid_until {card['valid_until']} is in the past")
    return {"valid_until": card["valid_until"]}


def check_links(ctx, card: dict, allowed_domains: list):
    """Every source link must be https and on an official domain."""
    if not card.get("source_urls"):
        raise StepError("check failed: no source links")
    for url in card["source_urls"]:
        parts = urlsplit(url)
        host = parts.hostname or ""
        official = any(host == d or host.endswith("." + d) for d in allowed_domains)
        if parts.scheme != "https" or not official:
            raise StepError(f"check failed: link not allowed: {url}")
    return {"links": len(card["source_urls"])}


def check_duplicates(ctx, card: dict, max_similarity: float):
    """The new answer must not copy ANOTHER card (wrong card updated?)."""
    for other in ctx.services["store"].all_active():
        if other["intent_id"] == card["intent_id"]:
            continue
        score = jaccard(card["answer"], other["answer"])
        if score > max_similarity:
            raise StepError(f"check failed: {score:.2f} similar to {other['intent_id']}")
    return {"duplicates": 0}


def check_freshness(ctx, card: dict, today: str):
    """Answer pipeline: an expired card is still shown, but with a warning."""
    expired = bool(card.get("valid_until")) and card["valid_until"] < today
    return {"warning": "This info may be outdated. Check the official site." if expired else ""}


def register(registry):
    registry.add("checks.dates", check_dates)
    registry.add("checks.links", check_links)
    registry.add("checks.duplicates", check_duplicates)
    registry.add("checks.freshness", check_freshness)
