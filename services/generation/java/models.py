"""
Java code models for rule generation.
"""

from dataclasses import dataclass
from typing import Any


@dataclass
class JavaMethod:
    """Represents a Java method implementing a rule."""

    name: str
    return_type: str
    parameters: list[dict[str, Any]]  # [{"type": "int", "name": "x"}]
    body: list[str]  # Lines of code
    docstring: str = ""
    modifiers: list[str] | None = None  # ["public", "static"]
    metadata: dict[str, Any] | None = None


@dataclass
class JavaClass:
    """Represents a Java class implementing rules."""

    package_name: str
    class_name: str
    methods: list[JavaMethod]
    fields: list[dict[str, Any]] | None = None
    imports: list[str] | None = None
    docstring: str = ""
    metadata: dict[str, Any] | None = None



