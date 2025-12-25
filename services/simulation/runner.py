"""
Simulation runner for executing rules with test inputs.
"""

import time
from typing import Any

from config import get_logger
from models.dmn import DMNDecisionTable, DMNModel
from models.drools import DRLFile, DroolsRule
from models.simulation import (
    CoverageReport,
    SimulationInput,
    SimulationResult,
)

logger = get_logger(__name__)


class SimulationRunner:
    """
    Runs simulations against DMN or Drools rules.
    
    Note: This is a Python-based simulation that evaluates rules
    without requiring a JVM runtime. For full compliance testing,
    use the external DMN/Drools engines.
    """

    def __init__(self) -> None:
        """Initialize the simulation runner."""
        self._rules_executed: list[str] = []
        self._execution_trace: list[str] = []

    def run_dmn_simulation(
        self,
        model: DMNModel,
        inputs: dict[str, Any],
    ) -> SimulationResult:
        """
        Run a simulation against a DMN model.

        Args:
            model: DMN model to simulate
            inputs: Input values

        Returns:
            Simulation result
        """
        start_time = time.perf_counter()
        self._rules_executed = []
        self._execution_trace = []

        outputs: dict[str, Any] = {}

        try:
            for decision in model.decisions:
                if decision.decision_logic:
                    decision_output = self._evaluate_decision_table(
                        decision.decision_logic,
                        inputs,
                        decision.name,
                    )
                    if decision_output is not None:
                        outputs[decision.name] = decision_output

            execution_time = (time.perf_counter() - start_time) * 1000

            return SimulationResult(
                scenario_name="dmn_simulation",
                inputs=inputs,
                outputs=outputs,
                rules_fired=self._rules_executed.copy(),
                execution_time_ms=round(execution_time, 3),
                trace=self._execution_trace.copy(),
            )

        except Exception as e:
            logger.exception("DMN simulation failed", error=str(e))
            return SimulationResult(
                scenario_name="dmn_simulation",
                inputs=inputs,
                outputs={"error": str(e)},
                execution_time_ms=(time.perf_counter() - start_time) * 1000,
            )

    def _evaluate_decision_table(
        self,
        dt: DMNDecisionTable,
        inputs: dict[str, Any],
        decision_name: str,
    ) -> Any:
        """Evaluate a decision table."""
        self._execution_trace.append(f"Evaluating decision table: {dt.name}")

        for rule_idx, rule in enumerate(dt.rules):
            # Check if rule matches
            matches = self._check_rule_conditions(
                rule.input_entries,
                dt.input_clauses,
                inputs,
            )

            if matches:
                self._rules_executed.append(f"{decision_name}_rule_{rule_idx}")
                self._execution_trace.append(
                    f"Rule {rule_idx} matched in {dt.name}"
                )

                # Return first output entry value
                if rule.output_entries:
                    output_value = self._parse_feel_value(rule.output_entries[0])
                    return output_value

        self._execution_trace.append(f"No rules matched in {dt.name}")
        return None

    def _check_rule_conditions(
        self,
        input_entries: list[str],
        input_clauses: list[Any],
        inputs: dict[str, Any],
    ) -> bool:
        """Check if rule conditions match the inputs."""
        for i, (entry, clause) in enumerate(zip(input_entries, input_clauses)):
            input_name = clause.name
            input_value = inputs.get(input_name)

            if entry == "-":
                # Any value matches
                continue

            if not self._evaluate_feel_condition(entry, input_value):
                return False

        return True

    def _evaluate_feel_condition(
        self,
        expression: str,
        value: Any,
    ) -> bool:
        """Evaluate a FEEL condition expression."""
        expr = expression.strip()

        # Handle null
        if expr == "null":
            return value is None

        if expr == "not(null)":
            return value is not None

        # Handle ranges
        if expr.startswith("[") and ".." in expr:
            return self._evaluate_range(expr, value)

        # Handle comparisons
        if expr.startswith(">= "):
            threshold = self._parse_feel_value(expr[3:])
            return value is not None and value >= threshold

        if expr.startswith("> "):
            threshold = self._parse_feel_value(expr[2:])
            return value is not None and value > threshold

        if expr.startswith("<= "):
            threshold = self._parse_feel_value(expr[3:])
            return value is not None and value <= threshold

        if expr.startswith("< "):
            threshold = self._parse_feel_value(expr[2:])
            return value is not None and value < threshold

        # Handle negation
        if expr.startswith("not("):
            inner = expr[4:-1]
            return not self._evaluate_feel_condition(inner, value)

        # Direct value comparison
        expected = self._parse_feel_value(expr)
        return value == expected

    def _evaluate_range(self, expr: str, value: Any) -> bool:
        """Evaluate a range expression like [0..100]."""
        try:
            # Remove brackets
            inner = expr.strip("[]")
            parts = inner.split("..")

            if len(parts) == 2:
                low = self._parse_feel_value(parts[0])
                high = self._parse_feel_value(parts[1])
                return low <= value <= high
        except Exception:
            pass

        return False

    def _parse_feel_value(self, expr: str) -> Any:
        """Parse a FEEL value expression."""
        expr = expr.strip()

        if expr == "null":
            return None

        if expr == "true":
            return True

        if expr == "false":
            return False

        # Try number
        try:
            if "." in expr:
                return float(expr)
            return int(expr)
        except ValueError:
            pass

        # String (remove quotes)
        if expr.startswith('"') and expr.endswith('"'):
            return expr[1:-1]

        return expr

    def run_drools_simulation(
        self,
        drl: DRLFile,
        fact_values: dict[str, Any],
    ) -> SimulationResult:
        """
        Run a simulation against a Drools DRL file.

        Args:
            drl: DRL file to simulate
            fact_values: Fact field values

        Returns:
            Simulation result
        """
        start_time = time.perf_counter()
        self._rules_executed = []
        self._execution_trace = []

        # Copy inputs for modification
        outputs = dict(fact_values)

        try:
            # Evaluate each rule
            for rule in drl.rules:
                if self._evaluate_drools_rule(rule, outputs):
                    self._rules_executed.append(rule.name)
                    self._execution_trace.append(f"Rule '{rule.name}' fired")

                    # Apply actions (simplified)
                    self._apply_drools_actions(rule, outputs)

            execution_time = (time.perf_counter() - start_time) * 1000

            return SimulationResult(
                scenario_name="drools_simulation",
                inputs=fact_values,
                outputs=outputs,
                rules_fired=self._rules_executed.copy(),
                execution_time_ms=round(execution_time, 3),
                trace=self._execution_trace.copy(),
            )

        except Exception as e:
            logger.exception("Drools simulation failed", error=str(e))
            return SimulationResult(
                scenario_name="drools_simulation",
                inputs=fact_values,
                outputs={"error": str(e)},
                execution_time_ms=(time.perf_counter() - start_time) * 1000,
            )

    def _evaluate_drools_rule(
        self,
        rule: DroolsRule,
        fact_values: dict[str, Any],
    ) -> bool:
        """Evaluate if a Drools rule should fire."""
        self._execution_trace.append(f"Evaluating rule: {rule.name}")

        for condition in rule.conditions:
            for constraint in condition.constraints:
                if not self._evaluate_drools_constraint(constraint, fact_values):
                    self._execution_trace.append(
                        f"Constraint '{constraint}' not satisfied"
                    )
                    return False

        return True

    def _evaluate_drools_constraint(
        self,
        constraint: str,
        fact_values: dict[str, Any],
    ) -> bool:
        """Evaluate a Drools constraint."""
        constraint = constraint.strip()

        if constraint == "true":
            return True

        # Parse constraint (simplified)
        # Handle: field == value, field >= value, etc.
        operators = ["==", "!=", ">=", "<=", ">", "<"]

        for op in operators:
            if op in constraint:
                parts = constraint.split(op, 1)
                if len(parts) == 2:
                    field = parts[0].strip()
                    value_str = parts[1].strip()
                    value = self._parse_drools_value(value_str)
                    fact_value = fact_values.get(field)

                    if op == "==":
                        return fact_value == value
                    elif op == "!=":
                        return fact_value != value
                    elif op == ">=":
                        return fact_value is not None and fact_value >= value
                    elif op == "<=":
                        return fact_value is not None and fact_value <= value
                    elif op == ">":
                        return fact_value is not None and fact_value > value
                    elif op == "<":
                        return fact_value is not None and fact_value < value

        return True  # Default to true if we can't parse

    def _parse_drools_value(self, value_str: str) -> Any:
        """Parse a Drools value."""
        value_str = value_str.strip()

        if value_str == "null":
            return None

        if value_str == "true":
            return True

        if value_str == "false":
            return False

        try:
            if "." in value_str:
                return float(value_str)
            return int(value_str)
        except ValueError:
            pass

        if value_str.startswith('"') and value_str.endswith('"'):
            return value_str[1:-1]

        return value_str

    def _apply_drools_actions(
        self,
        rule: DroolsRule,
        fact_values: dict[str, Any],
    ) -> None:
        """Apply rule actions to fact values (simplified)."""
        for action in rule.actions:
            if action.action_type == "modify":
                # Parse assignment from code
                code = action.code
                if "=" in code:
                    parts = code.split("=", 1)
                    field = parts[0].strip()
                    value_str = parts[1].strip()
                    value = self._parse_drools_value(value_str)
                    fact_values[field] = value
                    self._execution_trace.append(
                        f"Set {field} = {value}"
                    )

    def calculate_coverage(
        self,
        all_rule_names: list[str],
    ) -> CoverageReport:
        """
        Calculate coverage based on executed rules.

        Args:
            all_rule_names: List of all rule names

        Returns:
            Coverage report
        """
        executed_set = set(self._rules_executed)
        all_set = set(all_rule_names)

        uncovered = list(all_set - executed_set)
        coverage_pct = (
            (len(executed_set) / len(all_set) * 100) if all_set else 100.0
        )

        # Count executions
        execution_counts: dict[str, int] = {}
        for rule in self._rules_executed:
            execution_counts[rule] = execution_counts.get(rule, 0) + 1

        return CoverageReport(
            total_rules=len(all_rule_names),
            rules_executed=len(executed_set),
            coverage_percentage=round(coverage_pct, 2),
            uncovered_rules=uncovered,
            rule_execution_counts=execution_counts,
        )

