"""Tell the live Telegram bot to load the new cards (simulated with a file).

bot='down' always times out, to demo a failure that needs a Saga rollback:
if the bot cannot load the new card, the store must go back to the old one,
so the store and the bot never disagree.
"""

import json
from pathlib import Path

from engine import TransientError


def reload(ctx, bot: str):
    """Write the active card versions into state/bot_live.json."""
    if bot == "down":
        raise TransientError("bot did not answer the reload request (timeout)")
    path = Path(ctx.services["state_dir"]) / "bot_live.json"
    previous = path.read_text(encoding="utf-8") if path.exists() else None
    live = {card["intent_id"]: card["version"] for card in ctx.services["store"].all_active()}
    path.write_text(json.dumps(live, indent=2), encoding="utf-8")
    return {"live_cards": len(live), "previous": previous}


def undo_reload(ctx, output, **params):
    """Compensation: give the bot the old file back."""
    path = Path(ctx.services["state_dir"]) / "bot_live.json"
    if output["previous"] is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(output["previous"], encoding="utf-8")


def register(registry):
    registry.add("bot.reload", reload, compensate=undo_reload)
