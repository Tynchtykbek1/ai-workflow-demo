"""Human approval. Simulated: the decision comes from the workflow input."""

from engine import StepError


def approve(ctx, card_id: str, version: int, decision: str):
    """A moderator approves or rejects the draft (here: simulated)."""
    ctx.note(f"moderator (simulated) says '{decision}' for {card_id} v{version}")
    if decision != "approve":
        raise StepError(f"moderator rejected {card_id} v{version}")
    return {"approved_by": "moderator (simulated)"}


def register(registry):
    registry.add("moderation.approve", approve)
