"""Tell subscribers about the update. Channel 'broken' always times out (to demo on_failure: continue)."""

from datetime import datetime
from pathlib import Path

from engine import TransientError


def send(ctx, channel: str, card_id: str, version: int):
    """Append a message to the channel log file."""
    if channel == "broken":
        raise TransientError(f"channel '{channel}' timed out")
    path = Path(ctx.services["state_dir"]) / f"notifications_{channel}.log"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"{datetime.now().isoformat(timespec='seconds')} {card_id} updated to v{version}\n")
    return {"channel": channel}


def register(registry):
    registry.add("notify.send", send)
