"""Built-in checks.

To add a check: subclass :class:`Check` in a new module, give it a unique
``rule_id``, and append an instance to :data:`DEFAULT_CHECKS`.
"""

from __future__ import annotations

from repodoctor.checks.base import Check, CheckConfig, FileContext
from repodoctor.checks.lines import LongLineCheck
from repodoctor.checks.secrets import SecretCheck
from repodoctor.checks.size import LargeFileCheck, LongFileCheck
from repodoctor.checks.todos import TodoCheck

DEFAULT_CHECKS: tuple[Check, ...] = (
    LargeFileCheck(),
    TodoCheck(),
    LongLineCheck(),
    LongFileCheck(),
    SecretCheck(),
)

__all__ = [
    "DEFAULT_CHECKS",
    "Check",
    "CheckConfig",
    "FileContext",
    "LargeFileCheck",
    "LongFileCheck",
    "LongLineCheck",
    "SecretCheck",
    "TodoCheck",
]
