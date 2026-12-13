"""The engine: runs the steps of a workflow one by one.

For each step:
  1. `when` is false?          -> skip the step
     (after the step, `end_if` true -> finish the run early, as success)
  2. resolve ${...} in params  -> real values
  3. run the plugin            -> retry on TransientError (with backoff)
  4. step failed for good?     -> on_failure: continue  -> go on
                                  on_failure: compensate -> SAGA ROLLBACK:
                                  undo finished steps in REVERSE order
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable

from .errors import StepError, TransientError
from .registry import Registry, StepContext
from .runlog import RunLog
from .templating import condition, resolve
from .workflow import Step, Workflow

SUCCEEDED = "succeeded"
COMPENSATED = "failed_and_compensated"        # failed, but everything was undone
COMPENSATION_FAILED = "failed_needs_manual_fix"  # failed AND an undo also failed


@dataclass
class RunResult:
    run_id: str
    status: str
    outputs: dict[str, Any]
    log: RunLog
    failed_step: str | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.status == SUCCEEDED


@dataclass
class _Done:
    """A finished step, remembered so that Saga can undo it later."""

    step: Step
    params: dict[str, Any]
    output: Any


class Engine:
    def __init__(
        self,
        registry: Registry,
        services: dict[str, Any] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        echo: bool = True,
    ) -> None:
        self.registry = registry
        self.services = services or {}
        self.sleep = sleep  # tests pass a fake sleep, so they run fast
        self.echo = echo

    def run(self, workflow: Workflow, inputs: dict[str, Any] | None = None) -> RunResult:
        run_id = uuid.uuid4().hex[:8]
        log = RunLog(run_id, workflow.name, echo=self.echo)
        merged_inputs = {**workflow.inputs, **(inputs or {})}
        scope: dict[str, Any] = {"inputs": merged_inputs, "steps": {}}
        done: list[_Done] = []

        log.add("-", "run_started", f"workflow={workflow.name} run={run_id}")
        for step in workflow.steps:
            if step.when and not condition(step.when, scope):
                log.add(step.id, "skipped", f"condition is false: {step.when}")
                scope["steps"][step.id] = {"skipped": True}
                continue

            params = resolve(step.params, scope)
            try:
                output = self._run_with_retry(step, params, run_id, log)
            except StepError as error:
                if step.on_failure == "continue":
                    log.add(step.id, "ignored", f"failed, policy=continue: {error}")
                    scope["steps"][step.id] = {"failed": True, "error": str(error)}
                    continue
                log.add(step.id, "failed", str(error))
                status = self._compensate(done, run_id, log)
                log.add("-", "run_finished", status)
                return RunResult(run_id, status, scope["steps"], log, step.id, str(error))

            scope["steps"][step.id] = output if output is not None else {}
            done.append(_Done(step, params, output))
            if step.end_if and condition(step.end_if, scope):
                log.add(step.id, "ended_early", f"end_if is true: {step.end_if}")
                break

        log.add("-", "run_finished", SUCCEEDED)
        return RunResult(run_id, SUCCEEDED, scope["steps"], log)

    # ---- one step, with retries -------------------------------------------
    def _run_with_retry(self, step: Step, params: dict[str, Any], run_id: str, log: RunLog) -> Any:
        plugin = self.registry.get(step.uses)
        delay = step.retry.backoff_seconds
        for attempt in range(1, step.retry.max_attempts + 1):
            ctx = StepContext(run_id, step.id, self.services, log, attempt)
            log.add(step.id, "started", f"{step.uses} (attempt {attempt}/{step.retry.max_attempts})")
            try:
                output = plugin.run(ctx, **params)
            except TransientError as error:
                if attempt == step.retry.max_attempts:
                    raise StepError(f"gave up after {attempt} attempts: {error}") from error
                log.add(step.id, "retry", f"temporary error: {error}; wait {delay:g}s")
                self.sleep(delay)
                delay *= 2  # exponential backoff
                continue
            except StepError:
                raise  # permanent error: retry will not help
            except Exception as error:  # a bug in a plugin is also a permanent failure
                raise StepError(f"{type(error).__name__}: {error}") from error
            log.add(step.id, "succeeded", _short(output))
            return output
        raise AssertionError("unreachable")

    # ---- Saga compensation --------------------------------------------------
    def _compensate(self, done: list[_Done], run_id: str, log: RunLog) -> str:
        """Undo finished steps from the LAST to the FIRST. Never stop halfway."""
        status = COMPENSATED
        for item in reversed(done):
            plugin = self.registry.get(item.step.uses)
            if plugin.compensate is None:
                continue  # read-only step: nothing to undo
            ctx = StepContext(run_id, item.step.id, self.services, log)
            log.add(item.step.id, "compensating", f"undo {item.step.uses}")
            try:
                self._undo_with_retry(plugin.compensate, ctx, item, log)
            except Exception as error:  # continue with the other undos anyway
                log.add(item.step.id, "undo_failed", str(error))
                status = COMPENSATION_FAILED
            else:
                log.add(item.step.id, "compensated", "done")
        return status

    def _undo_with_retry(self, undo: Callable[..., Any], ctx: StepContext, item: _Done, log: RunLog) -> None:
        attempts = max(item.step.retry.max_attempts, 1)
        for attempt in range(1, attempts + 1):
            try:
                undo(ctx, item.output, **item.params)
                return
            except TransientError as error:
                if attempt == attempts:
                    raise
                log.add(item.step.id, "retry", f"undo temporary error: {error}")
                self.sleep(item.step.retry.backoff_seconds)


def _short(value: Any, limit: int = 90) -> str:
    text = "" if value is None else str(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."
