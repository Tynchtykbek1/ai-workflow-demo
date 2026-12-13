"""Error types. The engine decides what to do based on the error type."""


class WorkflowError(Exception):
    """The YAML definition is wrong. Found BEFORE the run starts."""


class StepError(Exception):
    """A step failed for good. Retrying will not help (bad data, rejected, ...)."""


class TransientError(StepError):
    """A step failed for a temporary reason (timeout, rate limit). Retry may help."""
