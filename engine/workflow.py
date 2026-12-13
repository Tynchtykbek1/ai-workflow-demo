"""Load a workflow from YAML and validate it BEFORE running.

Validation at "deploy time" finds mistakes early:
unknown plugin, duplicate step id, reference to a later or unknown step,
bad retry or failure policy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .errors import WorkflowError
from .registry import Registry
from .templating import references

FAILURE_POLICIES = ("compensate", "continue")


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 1        # 1 = no retry
    backoff_seconds: float = 0.0  # wait before attempt 2; doubles every time


@dataclass(frozen=True)
class Step:
    id: str
    uses: str
    params: dict[str, Any] = field(default_factory=dict)
    when: str | None = None        # run the step only if true
    end_if: str | None = None      # after the step: if true, finish the run early (success)
    retry: RetryPolicy = RetryPolicy()
    on_failure: str = "compensate"  # compensate = Saga rollback; continue = ignore


@dataclass(frozen=True)
class Workflow:
    name: str
    description: str
    inputs: dict[str, Any]
    steps: tuple[Step, ...]


def load_workflow(path: str | Path, registry: Registry) -> Workflow:
    with open(path, encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    return parse_workflow(data, registry)


def parse_workflow(data: Any, registry: Registry) -> Workflow:
    if not isinstance(data, dict):
        raise WorkflowError("A workflow must be a YAML mapping")
    for key in ("name", "steps"):
        if key not in data:
            raise WorkflowError(f"Missing top-level key: {key}")
    raw_steps = data["steps"]
    if not isinstance(raw_steps, list) or not raw_steps:
        raise WorkflowError("`steps` must be a non-empty list")

    inputs = dict(data.get("inputs") or {})
    steps: list[Step] = []
    seen: set[str] = set()
    for index, raw in enumerate(raw_steps, start=1):
        step = _parse_step(raw, index, registry)
        if step.id in seen:
            raise WorkflowError(f"Duplicate step id: {step.id}")
        _check_references(step, seen, inputs)
        seen.add(step.id)
        steps.append(step)

    return Workflow(
        name=str(data["name"]),
        description=str(data.get("description", "")),
        inputs=inputs,
        steps=tuple(steps),
    )


def _parse_step(raw: Any, index: int, registry: Registry) -> Step:
    if not isinstance(raw, dict):
        raise WorkflowError(f"Step #{index} must be a mapping")
    step_id = raw.get("id")
    uses = raw.get("uses")
    if not step_id or not uses:
        raise WorkflowError(f"Step #{index} needs `id` and `uses`")
    if uses not in registry:
        raise WorkflowError(f"Step {step_id}: unknown plugin {uses!r}")

    on_failure = raw.get("on_failure", "compensate")
    if on_failure not in FAILURE_POLICIES:
        raise WorkflowError(f"Step {step_id}: on_failure must be one of {FAILURE_POLICIES}")

    retry_raw = raw.get("retry") or {}
    retry = RetryPolicy(
        max_attempts=int(retry_raw.get("max_attempts", 1)),
        backoff_seconds=float(retry_raw.get("backoff_seconds", 0.0)),
    )
    if retry.max_attempts < 1 or retry.backoff_seconds < 0:
        raise WorkflowError(f"Step {step_id}: bad retry policy")

    return Step(
        id=str(step_id),
        uses=str(uses),
        params=dict(raw.get("with") or {}),
        when=raw.get("when"),
        end_if=raw.get("end_if"),
        retry=retry,
        on_failure=on_failure,
    )


def _check_references(step: Step, earlier: set[str], inputs: dict[str, Any]) -> None:
    """A step may read only inputs and EARLIER steps (no cycles, no future)."""
    refs = references(step.params) + (references(step.when) if step.when else [])
    own = references(step.end_if) if step.end_if else []  # end_if may read this step too
    for ref in refs + own:
        parts = ref.split(".")
        if parts[0] == "inputs":
            if len(parts) < 2 or parts[1] not in inputs:
                raise WorkflowError(f"Step {step.id}: unknown input in ${{{ref}}}")
        elif parts[0] == "steps":
            allowed = earlier | ({step.id} if ref in own else set())
            if len(parts) < 2 or parts[1] not in allowed:
                raise WorkflowError(f"Step {step.id}: ${{{ref}}} points to an unknown or later step")
        else:
            raise WorkflowError(f"Step {step.id}: ${{{ref}}} must start with inputs. or steps.")
