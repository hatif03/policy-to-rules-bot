"""
Blaze rule models for code generation.
"""

from dataclasses import dataclass
from typing import Any


@dataclass
class BlazeRule:
    """Represents a single Blaze rule."""

    name: str
    conditions: list[str]  # List of condition expressions
    actions: list[str]  # List of action expressions
    priority: int = 0
    salience: int = 0
    metadata: dict[str, Any] | None = None


@dataclass
class BlazeRuleSet:
    """Represents a complete Blaze rule set."""

    package_name: str
    rules: list[BlazeRule]
    imports: list[str] | None = None
    globals: dict[str, str] | None = None  # name -> type
    metadata: dict[str, Any] | None = None



