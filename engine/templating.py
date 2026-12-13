"""Tiny template language for step params: ${inputs.x} and ${steps.id.field}.

  "${steps.draft.version}"          -> the value itself (int, dict, ...)
  "Card ${inputs.card_id} updated"  -> a string with the value inside
"""

from __future__ import annotations

import re
from typing import Any

_REF = re.compile(r"\$\{([^}]+)\}")


class TemplateError(Exception):
    pass


def lookup(path: str, scope: dict[str, Any]) -> Any:
    """Follow a dotted path like 'steps.draft.card.answer' inside nested dicts."""
    value: Any = scope
    for part in path.strip().split("."):
        if isinstance(value, dict) and part in value:
            value = value[part]
        else:
            raise TemplateError(f"Cannot resolve ${{{path}}}: no {part!r}")
    return value


def resolve(value: Any, scope: dict[str, Any]) -> Any:
    """Replace every ${...} inside value (works on str, list, dict)."""
    if isinstance(value, dict):
        return {key: resolve(item, scope) for key, item in value.items()}
    if isinstance(value, list):
        return [resolve(item, scope) for item in value]
    if not isinstance(value, str):
        return value
    whole = _REF.fullmatch(value.strip())
    if whole:
        return lookup(whole.group(1), scope)
    return _REF.sub(lambda m: str(lookup(m.group(1), scope)), value)


def references(value: Any) -> list[str]:
    """All paths used inside value. Used by the validator before the run."""
    if isinstance(value, dict):
        return [ref for item in value.values() for ref in references(item)]
    if isinstance(value, list):
        return [ref for item in value for ref in references(item)]
    if isinstance(value, str):
        return [m.group(1).strip() for m in _REF.finditer(value)]
    return []


def condition(expression: str, scope: dict[str, Any]) -> bool:
    """`when:` support. Only two forms: "${path}" and "not ${path}"."""
    text = expression.strip()
    negate = text.startswith("not ")
    if negate:
        text = text[4:].strip()
    result = bool(resolve(text, scope))
    return not result if negate else result
