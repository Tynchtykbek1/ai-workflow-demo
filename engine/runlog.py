"""Run log: every important event, in order, with time.

It answers the questions "what happened?" and "why did it fail?".
It is printed live and saved as JSON.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class RunLog:
    def __init__(self, run_id: str, workflow: str, echo: bool = True) -> None:
        self.run_id = run_id
        self.workflow = workflow
        self.echo = echo
        self.events: list[dict[str, Any]] = []

    def add(self, step: str, event: str, message: str = "", **data: Any) -> None:
        entry = {
            "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "step": step,
            "event": event,
            "message": message,
        }
        if data:
            entry["data"] = data
        self.events.append(entry)
        if self.echo:
            print(f"  [{event:<12}] {step:<16} {message}")

    def events_of(self, event: str) -> list[dict[str, Any]]:
        return [entry for entry in self.events if entry["event"] == event]

    def save(self, path: str | Path, status: str, inputs: dict[str, Any]) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        document = {
            "run_id": self.run_id,
            "workflow": self.workflow,
            "status": status,
            "inputs": inputs,
            "events": self.events,
        }
        Path(path).write_text(json.dumps(document, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
