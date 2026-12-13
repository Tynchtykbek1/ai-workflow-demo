"""A small, generic workflow engine.

The engine knows NOTHING about cards, Telegram or Gemini.
It only knows: workflows (from YAML), steps, plugins, retries,
failure policies, Saga compensation and the run log.
"""

from .errors import StepError, TransientError, WorkflowError
from .registry import Registry, StepContext, StepPlugin
from .runlog import RunLog
from .runner import Engine, RunResult
from .workflow import RetryPolicy, Step, Workflow, load_workflow, parse_workflow

__all__ = [
    "Engine",
    "Registry",
    "RetryPolicy",
    "RunLog",
    "RunResult",
    "Step",
    "StepContext",
    "StepError",
    "StepPlugin",
    "TransientError",
    "Workflow",
    "WorkflowError",
    "load_workflow",
    "parse_workflow",
]
