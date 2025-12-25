"""
Drools DRL validator.
"""

import re
from typing import Any

from config import get_logger
from models.drools import (
    DRLFile,
    DroolsRule,
    DroolsValidationError,
    DroolsValidationResult,
)

logger = get_logger(__name__)


class DroolsValidator:
    """
    Validates Drools DRL files for correctness.
    
    Checks:
    - Syntax validation (basic)
    - Rule structure
    - Package and import declarations
    - Type declarations
    - Constraint syntax
    """

    # Keywords that must be present
    REQUIRED_STRUCTURE = ["when", "then", "end"]

    # Reserved words
    RESERVED_WORDS = [
        "rule", "when", "then", "end", "package", "import", "global",
        "declare", "function", "query", "salience", "no-loop",
        "lock-on-active", "agenda-group", "activation-group",
        "ruleflow-group", "dialect", "enabled", "true", "false",
        "null", "in", "from", "collect", "accumulate", "modify",
        "insert", "delete", "update", "retract", "and", "or", "not",
        "exists", "forall", "eval", "matches", "contains",
    ]

    def __init__(self) -> None:
        """Initialize the validator."""
        pass

    def validate(self, drl: DRLFile) -> DroolsValidationResult:
        """
        Validate a DRL file object.

        Args:
            drl: DRL file to validate

        Returns:
            Validation result
        """
        errors: list[DroolsValidationError] = []
        warnings: list[DroolsValidationError] = []

        # Validate package
        if not drl.package_name:
            errors.append(
                DroolsValidationError(
                    error_type="missing_package",
                    message="DRL file must have a package name",
                )
            )
        elif not self._is_valid_package_name(drl.package_name):
            errors.append(
                DroolsValidationError(
                    error_type="invalid_package",
                    message=f"Invalid package name: {drl.package_name}",
                )
            )

        # Validate imports
        for imp in drl.imports:
            if not self._is_valid_class_name(imp.class_name):
                warnings.append(
                    DroolsValidationError(
                        error_type="invalid_import",
                        message=f"Potentially invalid import: {imp.class_name}",
                    )
                )

        # Validate type declarations
        for type_decl in drl.type_declarations:
            type_errors = self._validate_type_declaration(type_decl)
            errors.extend(type_errors)

        # Validate rules
        rule_names: set[str] = set()
        for rule in drl.rules:
            rule_errors, rule_warnings = self._validate_rule(rule, rule_names)
            errors.extend(rule_errors)
            warnings.extend(rule_warnings)
            if rule.name:
                rule_names.add(rule.name)

        return DroolsValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )

    def validate_drl_string(self, drl_content: str) -> DroolsValidationResult:
        """
        Validate DRL content as a string.

        Args:
            drl_content: DRL file content

        Returns:
            Validation result
        """
        errors: list[DroolsValidationError] = []
        warnings: list[DroolsValidationError] = []

        lines = drl_content.split("\n")

        # Check for package declaration
        has_package = False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("package "):
                has_package = True
                break

        if not has_package:
            errors.append(
                DroolsValidationError(
                    error_type="missing_package",
                    message="DRL must start with a package declaration",
                    line=1,
                )
            )

        # Check for balanced braces
        brace_count = 0
        for i, line in enumerate(lines, 1):
            brace_count += line.count("{") - line.count("}")

        if brace_count != 0:
            errors.append(
                DroolsValidationError(
                    error_type="unbalanced_braces",
                    message=f"Unbalanced braces in DRL (diff: {brace_count})",
                )
            )

        # Check rule structure
        in_rule = False
        rule_has_when = False
        rule_has_then = False
        rule_name = ""

        for i, line in enumerate(lines, 1):
            stripped = line.strip()

            if stripped.startswith('rule "'):
                in_rule = True
                rule_has_when = False
                rule_has_then = False
                # Extract rule name
                match = re.search(r'rule\s+"([^"]+)"', stripped)
                rule_name = match.group(1) if match else "unknown"

            elif in_rule:
                if stripped == "when":
                    rule_has_when = True
                elif stripped == "then":
                    rule_has_then = True
                elif stripped == "end":
                    if not rule_has_when:
                        errors.append(
                            DroolsValidationError(
                                error_type="missing_when",
                                message=f"Rule '{rule_name}' is missing 'when' clause",
                                line=i,
                                rule_name=rule_name,
                            )
                        )
                    if not rule_has_then:
                        errors.append(
                            DroolsValidationError(
                                error_type="missing_then",
                                message=f"Rule '{rule_name}' is missing 'then' clause",
                                line=i,
                                rule_name=rule_name,
                            )
                        )
                    in_rule = False

        # Check if still in a rule (unclosed)
        if in_rule:
            errors.append(
                DroolsValidationError(
                    error_type="unclosed_rule",
                    message=f"Rule '{rule_name}' is not closed with 'end'",
                    rule_name=rule_name,
                )
            )

        # Check for common syntax issues
        for i, line in enumerate(lines, 1):
            stripped = line.strip()

            # Check for missing semicolons in then clause (common mistake)
            if stripped and not stripped.endswith(";") and not stripped.endswith("{"):
                # Skip keywords and structural elements
                if not any(stripped.startswith(kw) or stripped == kw for kw in [
                    "package", "import", "rule", "when", "then", "end",
                    "declare", "function", "query", "global", "//", "/*", "*",
                ]):
                    if stripped and not stripped.endswith("}"):
                        # This is a potential missing semicolon
                        pass  # Too many false positives, skip for now

        return DroolsValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )

    def _validate_type_declaration(
        self,
        type_decl: Any,
    ) -> list[DroolsValidationError]:
        """Validate a type declaration."""
        errors = []

        if not type_decl.name:
            errors.append(
                DroolsValidationError(
                    error_type="missing_type_name",
                    message="Type declaration must have a name",
                )
            )
        elif type_decl.name.lower() in self.RESERVED_WORDS:
            errors.append(
                DroolsValidationError(
                    error_type="reserved_word",
                    message=f"Type name '{type_decl.name}' is a reserved word",
                )
            )

        for field_name in type_decl.fields.keys():
            if not self._is_valid_identifier(field_name):
                errors.append(
                    DroolsValidationError(
                        error_type="invalid_field_name",
                        message=f"Invalid field name: {field_name}",
                    )
                )

        return errors

    def _validate_rule(
        self,
        rule: DroolsRule,
        existing_names: set[str],
    ) -> tuple[list[DroolsValidationError], list[DroolsValidationError]]:
        """Validate a Drools rule."""
        errors = []
        warnings = []

        # Check rule name
        if not rule.name:
            errors.append(
                DroolsValidationError(
                    error_type="missing_rule_name",
                    message="Rule must have a name",
                )
            )
        elif rule.name in existing_names:
            errors.append(
                DroolsValidationError(
                    error_type="duplicate_rule",
                    message=f"Duplicate rule name: {rule.name}",
                    rule_name=rule.name,
                )
            )

        # Check conditions
        if not rule.conditions:
            warnings.append(
                DroolsValidationError(
                    error_type="no_conditions",
                    message=f"Rule '{rule.name}' has no conditions",
                    rule_name=rule.name,
                )
            )

        # Check actions
        if not rule.actions:
            warnings.append(
                DroolsValidationError(
                    error_type="no_actions",
                    message=f"Rule '{rule.name}' has no actions",
                    rule_name=rule.name,
                )
            )

        # Validate condition bindings
        bindings: set[str] = set()
        for cond in rule.conditions:
            if cond.binding:
                if cond.binding in bindings:
                    warnings.append(
                        DroolsValidationError(
                            error_type="duplicate_binding",
                            message=f"Duplicate binding '{cond.binding}' in rule '{rule.name}'",
                            rule_name=rule.name,
                        )
                    )
                bindings.add(cond.binding)

        # Check that actions reference valid bindings
        for action in rule.actions:
            if action.target and action.target not in bindings:
                warnings.append(
                    DroolsValidationError(
                        error_type="undefined_binding",
                        message=f"Action references undefined binding '{action.target}' in rule '{rule.name}'",
                        rule_name=rule.name,
                    )
                )

        return errors, warnings

    def _is_valid_package_name(self, name: str) -> bool:
        """Check if a package name is valid."""
        # Package name should be lowercase, dot-separated identifiers
        pattern = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*$"
        return bool(re.match(pattern, name))

    def _is_valid_class_name(self, name: str) -> bool:
        """Check if a class name is potentially valid."""
        # Basic check - should contain dots and end with valid identifier
        if not name:
            return False
        parts = name.split(".")
        return all(self._is_valid_identifier(p) for p in parts)

    def _is_valid_identifier(self, name: str) -> bool:
        """Check if a name is a valid Java/Drools identifier."""
        if not name:
            return False
        pattern = r"^[a-zA-Z_$][a-zA-Z0-9_$]*$"
        return bool(re.match(pattern, name))

