"""
Python code models for rule generation.
"""

from dataclasses import dataclass
from typing import Any


@dataclass
class PythonFunction:
    """Represents a Python function implementing a rule."""

    name: str
    parameters: list[dict[str, Any]]  # [{"name": "x", "type": "int", "default": None}]
    return_type: str
    docstring: str
    body: list[str]  # Lines of code
    metadata: dict[str, Any] | None = None


@dataclass
class PythonClass:
    """Represents a Python class implementing rules."""

    name: str
    methods: list[PythonFunction]
    attributes: list[dict[str, Any]] | None = None
    docstring: str = ""
    metadata: dict[str, Any] | None = None


@dataclass
class PythonModule:
    """Represents a Python module with functions/classes."""

    module_name: str
    functions: list[PythonFunction]
    classes: list[PythonClass]
    imports: list[str] | None = None
    metadata: dict[str, Any] | None = None



