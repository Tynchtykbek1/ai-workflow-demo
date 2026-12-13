"""Plugin registry: a name -> code table.

A workflow says `uses: cards.publish`. The registry finds the Python
function for that name. New step types are added WITHOUT changing the engine
(Open/Closed principle).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

# A step function: run(ctx, **params) -> dict | None
StepFunction = Callable[..., Any]
# A compensation function: undo(ctx, output, **params) -> None
CompensateFunction = Callable[..., Any]


@dataclass
class StepPlugin:
    name: str
    run: StepFunction
    compensate: CompensateFunction | None = None
    description: str = ""


@dataclass
class StepContext:
    """What a plugin receives besides its params.

    `services` holds domain objects (card store, LLM client, ...).
    The engine passes them through but never looks inside.
    """

    run_id: str
    step_id: str
    services: dict[str, Any]
    log: Any  # RunLog; typed as Any to avoid an import cycle
    attempt: int = 1

    def note(self, message: str) -> None:
        """Let a plugin write a human-readable line into the run log."""
        self.log.add(self.step_id, "note", message)


class Registry:
    def __init__(self) -> None:
        self._plugins: dict[str, StepPlugin] = {}

    def add(
        self,
        name: str,
        run: StepFunction,
        compensate: CompensateFunction | None = None,
    ) -> None:
        if name in self._plugins:
            raise ValueError(f"Plugin {name!r} is already registered")
        doc = (run.__doc__ or "").strip().splitlines()
        self._plugins[name] = StepPlugin(name, run, compensate, doc[0] if doc else "")

    def get(self, name: str) -> StepPlugin:
        return self._plugins[name]

    def __contains__(self, name: object) -> bool:
        return name in self._plugins

    def names(self) -> list[str]:
        return sorted(self._plugins)
