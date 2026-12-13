"""AI steps. The AI only proposes; other steps check its work."""

from engine import StepError


def draft_update(ctx, card: dict, page_text: str, page_hash: str, today: str):
    """Ask the AI for a new answer and save it as a DRAFT version."""
    llm = ctx.services["llm"]
    proposal = llm.draft_update(card, page_text)
    if not proposal.get("answer"):
        raise StepError("AI returned an empty answer")
    new_card = {
        **{k: v for k, v in card.items() if k not in ("version", "state")},
        "answer": proposal["answer"],
        "valid_until": proposal.get("valid_until"),
        "source_urls": proposal["source_urls"],
        "checked_at": today,
        "source_hash": page_hash,
    }
    version = ctx.services["store"].add_draft(new_card)
    ctx.note(f"{llm.name} AI wrote draft v{version}: {new_card['answer'][:70]}...")
    return {"card_id": card["intent_id"], "version": version, "card": {**new_card, "version": version}}


def undo_draft_update(ctx, output, **params):
    """Compensation: delete the draft we created."""
    ctx.services["store"].delete_draft(output["card_id"], output["version"])


def select_card(ctx, question: str, candidates: list):
    """AI chooses ONE card id from the candidates, or none (-> refuse)."""
    llm = ctx.services["llm"]
    chosen = llm.select_card(question, candidates) if candidates else None
    ctx.note(f"{llm.name} AI selected: {chosen}")
    card = next((c for c in candidates if c["intent_id"] == chosen), None)
    return {"selected": chosen is not None, "card": card}


def register(registry):
    registry.add("ai.draft_update", draft_update, compensate=undo_draft_update)
    registry.add("ai.select_card", select_card)
