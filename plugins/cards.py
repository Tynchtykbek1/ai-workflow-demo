"""Publish a card version. Has a compensation (undo)."""


def publish(ctx, card_id: str, version: int):
    """New version becomes active; the old active version becomes stale."""
    previous = ctx.services["store"].publish(card_id, version)
    ctx.note(f"{card_id}: v{version} is active, v{previous} is stale")
    return {"card_id": card_id, "version": version, "previous": previous}


def unpublish(ctx, output, **params):
    """Compensation: the previous version is active again."""
    ctx.services["store"].unpublish(output["card_id"], output["version"], output["previous"])
    ctx.note(f"{output['card_id']}: rolled back to v{output['previous']}")


def register(registry):
    registry.add("cards.publish", publish, compensate=unpublish)
