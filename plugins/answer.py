"""Final steps of the answer pipeline."""


def reply(ctx, card: dict, warning: str):
    """Answer the student with the selected card."""
    text = card["answer"] + (f"\n(!) {warning}" if warning else "")
    return {"reply": text, "card_id": card["intent_id"], "version": card["version"]}


def refuse(ctx, question: str):
    """No good card: say so honestly instead of guessing."""
    return {"reply": "Sorry, I have no checked answer for this. Please ask the ERSU / university office."}


def register(registry):
    registry.add("answer.reply", reply)
    registry.add("answer.refuse", refuse)
