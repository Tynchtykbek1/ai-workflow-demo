"""Search index (word -> card ids) and retrieval for the answer pipeline."""

import json
from pathlib import Path

from knowledge.text import words


def _index_path(ctx) -> Path:
    return Path(ctx.services["state_dir"]) / "index.json"


def reindex(ctx):
    """Rebuild the word index from active cards. Remember the old index for undo."""
    path = _index_path(ctx)
    previous = path.read_text(encoding="utf-8") if path.exists() else None
    index: dict[str, list[str]] = {}
    for card in ctx.services["store"].all_active():
        for word in words(card["title"] + " " + card["answer"]):
            index.setdefault(word, []).append(card["intent_id"])
    path.write_text(json.dumps(index, indent=1, sort_keys=True), encoding="utf-8")
    return {"words": len(index), "previous_index": previous}


def restore_index(ctx, output, **params):
    """Compensation: put the old index file back."""
    path = _index_path(ctx)
    if output["previous_index"] is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(output["previous_index"], encoding="utf-8")


def retrieve(ctx, question: str, top_k: int):
    """Score active cards by shared words with the question. Return the best ones."""
    asked = words(question)
    scored = []
    for card in ctx.services["store"].all_active():
        card_words = words(card["title"] + " " + " ".join(card.get("examples", [])))
        score = len(asked & card_words) / len(asked) if asked else 0.0
        if score > 0:
            scored.append({**card, "score": round(score, 2)})
    scored.sort(key=lambda c: c["score"], reverse=True)
    ctx.note("candidates: " + ", ".join(f"{c['intent_id']}={c['score']}" for c in scored[:top_k]))
    return {"candidates": scored[:top_k]}


def register(registry):
    registry.add("search.reindex", reindex, compensate=restore_index)
    registry.add("search.retrieve", retrieve)
