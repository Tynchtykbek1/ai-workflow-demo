"""Step plugins for the demo. Each module has register(registry).

To add a new step type: write a function, register it here. The engine
does not change.
"""

from engine import Registry

from . import ai, answer, bot, cards, checks, moderation, notify, search, source

MODULES = (source, ai, checks, moderation, cards, search, bot, notify, answer)


def build_registry() -> Registry:
    registry = Registry()
    for module in MODULES:
        module.register(registry)
    return registry
