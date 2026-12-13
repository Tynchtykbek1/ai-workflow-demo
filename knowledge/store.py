"""Card store: all versions of all cards in one JSON file.

Each card version has a `state`:
  draft  -> written by AI, not visible to students yet
  active -> the version the bot uses now (max one per card)
  stale  -> an old version, kept for history and for rollback
Every change is saved to disk at once, so a crash in the middle is visible.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any


class CardStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.data = json.loads(self.path.read_text(encoding="utf-8"))

    # ---- read ---------------------------------------------------------------
    def versions(self, card_id: str) -> list[dict[str, Any]]:
        return [card for card in self.data["cards"] if card["intent_id"] == card_id]

    def get(self, card_id: str, version: int) -> dict[str, Any]:
        for card in self.versions(card_id):
            if card["version"] == version:
                return card
        raise KeyError(f"{card_id} v{version} not found")

    def active(self, card_id: str) -> dict[str, Any]:
        for card in self.versions(card_id):
            if card["state"] == "active":
                return copy.deepcopy(card)
        raise KeyError(f"No active version of {card_id}")

    def all_active(self) -> list[dict[str, Any]]:
        return [copy.deepcopy(card) for card in self.data["cards"] if card["state"] == "active"]

    # ---- write --------------------------------------------------------------
    def add_draft(self, card: dict[str, Any]) -> int:
        version = max(c["version"] for c in self.versions(card["intent_id"])) + 1
        self.data["cards"].append({**card, "version": version, "state": "draft"})
        self.save()
        return version

    def delete_draft(self, card_id: str, version: int) -> None:
        card = self.get(card_id, version)
        if card["state"] != "draft":
            raise ValueError(f"{card_id} v{version} is {card['state']}, not a draft")
        self.data["cards"].remove(card)
        self.save()

    def publish(self, card_id: str, version: int) -> int:
        """Make `version` active, mark the old active version stale. Return old version."""
        old = self.active(card_id)
        self.get(card_id, old["version"])["state"] = "stale"
        self.get(card_id, version)["state"] = "active"
        self.save()
        return old["version"]

    def unpublish(self, card_id: str, version: int, previous: int) -> None:
        """Undo publish: the new version goes back to draft, the old one is active again."""
        self.get(card_id, version)["state"] = "draft"
        self.get(card_id, previous)["state"] = "active"
        self.save()

    def save(self) -> None:
        self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
