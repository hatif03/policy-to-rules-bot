"""
DMN model validator.
"""

from typing import Any

from config import get_logger
from models.dmn import (
    DMNDecision,
    DMNDecisionTable,
    DMNModel,
    DMNRule,
    DMNValidationError,
    DMNValidationResult,
    HitPolicy,
)
from services.generation.dmn.feel import FEELGenerator

logger = get_logger(__name__)


class DMNValidator:
    """
    Validates DMN models for correctness and completeness.
    
    Checks:
    - Decision table structure
    - FEEL expression syntax
    - Information requirement references
    - Type consistency
    - Hit policy appropriateness
    """

    def __init__(self) -> None:
        """Initialize the validator."""
        self._feel = FEELGenerator()

    def validate(self, model: DMNModel) -> DMNValidationResult:
        """
        Validate a DMN model.

        Args:
            model: DMN model to validate

        Returns:
            Validation result with errors and warnings
        """
        errors: list[DMNValidationError] = []
        warnings: list[DMNValidationError] = []

        # Validate model-level requirements
        model_errors = self._validate_model(model)
        errors.extend(model_errors)

        # Validate each decision
        for decision in model.decisions:
            dec_errors, dec_warnings = self._validate_decision(decision, model)
            errors.extend(dec_errors)
            warnings.extend(dec_warnings)

        return DMNValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )

    def _validate_model(self, model: DMNModel) -> list[DMNValidationError]:
        """Validate model-level requirements."""
        errors = []

        if not model.id:
            errors.append(
                DMNValidationError(
                    error_type="missing_id",
                    message="Model must have an ID",
                )
            )

        if not model.name:
            errors.append(
                DMNValidationError(
                    error_type="missing_name",
                    message="Model must have a name",
                )
            )

        if not model.decisions and not model.bkms:
            errors.append(
                DMNValidationError(
                    error_type="empty_model",
                    message="Model has no decisions or business knowledge models",
                )
            )

        return errors

    def _validate_decision(
        self,
        decision: DMNDecision,
        model: DMNModel,
    ) -> tuple[list[DMNValidationError], list[DMNValidationError]]:
        """Validate a decision element."""
        errors = []
        warnings = []

        if not decision.id:
            errors.append(
                DMNValidationError(
                    error_type="missing_id",
                    message=f"Decision '{decision.name}' must have an ID",
                    element_type="decision",
                )
            )

        if not decision.name:
            errors.append(
                DMNValidationError(
                    error_type="missing_name",
                    message="Decision must have a name",
                    element_id=decision.id,
                    element_type="decision",
                )
            )

        # Validate information requirements
        input_ids = {inp.id for inp in model.input_data}
        decision_ids = {dec.id for dec in model.decisions if dec.id != decision.id}

        for req_id in decision.information_requirements:
            if req_id not in input_ids and req_id not in decision_ids:
                warnings.append(
                    DMNValidationError(
                        error_type="missing_requirement",
                        message=f"Information requirement '{req_id}' not found",
                        element_id=decision.id,
                        element_type="decision",
                    )
                )

        # Validate decision table if present
        if decision.decision_logic:
            dt_errors, dt_warnings = self._validate_decision_table(decision.decision_logic)
            errors.extend(dt_errors)
            warnings.extend(dt_warnings)

        return errors, warnings

    def _validate_decision_table(
        self,
        dt: DMNDecisionTable,
    ) -> tuple[list[DMNValidationError], list[DMNValidationError]]:
        """Validate a decision table."""
        errors = []
        warnings = []

        if not dt.id:
            errors.append(
                DMNValidationError(
                    error_type="missing_id",
                    message="Decision table must have an ID",
                    element_type="decisionTable",
                )
            )

        # Validate input clauses
        if not dt.input_clauses:
            warnings.append(
                DMNValidationError(
                    error_type="no_inputs",
                    message="Decision table has no input clauses",
                    element_id=dt.id,
                    element_type="decisionTable",
                )
            )

        # Validate output clauses
        if not dt.output_clauses:
            errors.append(
                DMNValidationError(
                    error_type="no_outputs",
                    message="Decision table must have at least one output clause",
                    element_id=dt.id,
                    element_type="decisionTable",
                )
            )

        # Validate rules
        if not dt.rules:
            warnings.append(
                DMNValidationError(
                    error_type="no_rules",
                    message="Decision table has no rules",
                    element_id=dt.id,
                    element_type="decisionTable",
                )
            )

        expected_inputs = len(dt.input_clauses)
        expected_outputs = len(dt.output_clauses)

        for rule in dt.rules:
            rule_errors, rule_warnings = self._validate_rule(
                rule, expected_inputs, expected_outputs, dt.id
            )
            errors.extend(rule_errors)
            warnings.extend(rule_warnings)

        # Validate hit policy appropriateness
        hp_warnings = self._validate_hit_policy(dt)
        warnings.extend(hp_warnings)

        return errors, warnings

    def _validate_rule(
        self,
        rule: DMNRule,
        expected_inputs: int,
        expected_outputs: int,
        dt_id: str,
    ) -> tuple[list[DMNValidationError], list[DMNValidationError]]:
        """Validate a decision table rule."""
        errors = []
        warnings = []

        if not rule.id:
            errors.append(
                DMNValidationError(
                    error_type="missing_id",
                    message="Rule must have an ID",
                    element_type="rule",
                )
            )

        # Check input entry count
        if len(rule.input_entries) != expected_inputs:
            errors.append(
                DMNValidationError(
                    error_type="input_count_mismatch",
                    message=f"Rule has {len(rule.input_entries)} inputs, expected {expected_inputs}",
                    element_id=rule.id,
                    element_type="rule",
                    location=f"decisionTable/{dt_id}",
                )
            )

        # Check output entry count
        if len(rule.output_entries) != expected_outputs:
            errors.append(
                DMNValidationError(
                    error_type="output_count_mismatch",
                    message=f"Rule has {len(rule.output_entries)} outputs, expected {expected_outputs}",
                    element_id=rule.id,
                    element_type="rule",
                    location=f"decisionTable/{dt_id}",
                )
            )

        # Validate FEEL expressions
        for i, entry in enumerate(rule.input_entries):
            if entry and entry != "-":
                is_valid, expr_errors = self._feel.validate_expression(entry)
                if not is_valid:
                    for err in expr_errors:
                        errors.append(
                            DMNValidationError(
                                error_type="invalid_feel_expression",
                                message=f"Invalid FEEL in input entry {i}: {err}",
                                element_id=rule.id,
                                element_type="inputEntry",
                            )
                        )

        for i, entry in enumerate(rule.output_entries):
            if entry:
                is_valid, expr_errors = self._feel.validate_expression(entry)
                if not is_valid:
                    for err in expr_errors:
                        errors.append(
                            DMNValidationError(
                                error_type="invalid_feel_expression",
                                message=f"Invalid FEEL in output entry {i}: {err}",
                                element_id=rule.id,
                                element_type="outputEntry",
                            )
                        )

        return errors, warnings

    def _validate_hit_policy(
        self,
        dt: DMNDecisionTable,
    ) -> list[DMNValidationError]:
        """Check hit policy appropriateness."""
        warnings = []

        if dt.hit_policy == HitPolicy.UNIQUE:
            # Check for potentially overlapping rules
            if len(dt.rules) > 1:
                all_any_inputs = all(
                    all(entry == "-" for entry in rule.input_entries)
                    for rule in dt.rules
                )
                if all_any_inputs:
                    warnings.append(
                        DMNValidationError(
                            error_type="hit_policy_warning",
                            message="Multiple rules with all '-' inputs may conflict with UNIQUE policy",
                            element_id=dt.id,
                            element_type="decisionTable",
                        )
                    )

        return warnings

    def validate_xml(self, xml_content: str) -> DMNValidationResult:
        """
        Validate DMN XML content.

        Args:
            xml_content: DMN XML string

        Returns:
            Validation result
        """
        import xml.etree.ElementTree as ET

        errors = []
        warnings = []

        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError as e:
            errors.append(
                DMNValidationError(
                    error_type="xml_parse_error",
                    message=f"XML parse error: {str(e)}",
                )
            )
            return DMNValidationResult(is_valid=False, errors=errors)

        # Check for required DMN namespace
        if not root.tag.endswith("definitions"):
            errors.append(
                DMNValidationError(
                    error_type="invalid_root",
                    message="Root element must be 'definitions'",
                )
            )

        # Check for required attributes
        if not root.get("id"):
            errors.append(
                DMNValidationError(
                    error_type="missing_id",
                    message="definitions element must have an id attribute",
                )
            )

        if not root.get("name"):
            warnings.append(
                DMNValidationError(
                    error_type="missing_name",
                    message="definitions element should have a name attribute",
                )
            )

        return DMNValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )

