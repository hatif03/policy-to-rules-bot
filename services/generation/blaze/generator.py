"""
Blaze rule generator from extracted rules.
Generates standalone Blaze rules in Python format.
"""

from typing import Any

from config import get_logger
from models.rule import (
    Condition,
    ConditionOperator,
    DataType,
    ExtractedRuleBase,
    Calculation,
)
from services.generation.blaze.models import BlazeRule, BlazeRuleSet

logger = get_logger(__name__)


class BlazeGenerator:
    """
    Generates Blaze rules from extracted rules.
    
    Blaze is a Python-based rule engine. This generator creates
    standalone Python functions/classes that implement the rules.
    """

    # Operator mappings to Python/Blaze operators
    OPERATOR_MAP = {
        ConditionOperator.EQUALS: "==",
        ConditionOperator.NOT_EQUALS: "!=",
        ConditionOperator.GREATER_THAN: ">",
        ConditionOperator.GREATER_THAN_OR_EQUAL: ">=",
        ConditionOperator.LESS_THAN: "<",
        ConditionOperator.LESS_THAN_OR_EQUAL: "<=",
        ConditionOperator.CONTAINS: "in",
        ConditionOperator.NOT_CONTAINS: "not in",
        ConditionOperator.IN: "in",
        ConditionOperator.NOT_IN: "not in",
        ConditionOperator.IS_NULL: "is None",
        ConditionOperator.IS_NOT_NULL: "is not None",
    }

    # Data type mappings to Python types
    TYPE_MAP = {
        DataType.STRING: "str",
        DataType.NUMBER: "float",
        DataType.BOOLEAN: "bool",
        DataType.DATE: "datetime.date",
        DataType.DATETIME: "datetime.datetime",
        DataType.LIST: "list",
        DataType.OBJECT: "Any",
    }

    def __init__(self) -> None:
        """Initialize the Blaze generator."""
        pass

    def generate_rules(
        self,
        rules: list[ExtractedRuleBase],
        package_name: str = "policy_rules",
    ) -> BlazeRuleSet:
        """
        Generate Blaze rules from extracted rules.

        Args:
            rules: List of extracted rules
            package_name: Package/module name

        Returns:
            BlazeRuleSet object
        """
        blaze_rules: list[BlazeRule] = []

        for rule in rules:
            # Convert conditions to Blaze expressions
            conditions = self._convert_conditions(rule.conditions or [])
            
            # Convert calculations/actions to Blaze expressions
            actions = self._convert_actions(rule)

            blaze_rule = BlazeRule(
                name=rule.name,
                conditions=conditions,
                actions=actions,
                priority=0,
                salience=int(rule.confidence_score * 100) if rule.confidence_score else 0,
                metadata={
                    "description": rule.description,
                    "confidence_score": rule.confidence_score,
                },
            )
            blaze_rules.append(blaze_rule)

        return BlazeRuleSet(
            package_name=package_name,
            rules=blaze_rules,
            imports=["from typing import Any"],
        )

    def _convert_conditions(
        self,
        conditions: list[Condition],
    ) -> list[str]:
        """Convert rule conditions to Blaze condition expressions."""
        expressions = []
        
        for cond in conditions:
            operator = self.OPERATOR_MAP.get(cond.operator, "==")
            
            # Format condition based on operator
            if cond.operator in [ConditionOperator.IS_NULL, ConditionOperator.IS_NOT_NULL]:
                expr = f"fact.{cond.variable} {operator}"
            elif cond.operator in [ConditionOperator.IN, ConditionOperator.NOT_IN]:
                value_str = self._format_value(cond.value)
                expr = f"fact.{cond.variable} {operator} {value_str}"
            elif cond.operator in [ConditionOperator.CONTAINS, ConditionOperator.NOT_CONTAINS]:
                value_str = self._format_value(cond.value)
                expr = f"{value_str} {operator} fact.{cond.variable}"
            else:
                value_str = self._format_value(cond.value)
                expr = f"fact.{cond.variable} {operator} {value_str}"
                
                # Handle range conditions
                if cond.value2 is not None:
                    value2_str = self._format_value(cond.value2)
                    expr = f"{expr} and fact.{cond.variable} <= {value2_str}"
            
            expressions.append(expr)
        
        return expressions

    def _convert_actions(self, rule: ExtractedRuleBase) -> list[str]:
        """Convert rule calculations/outputs to Blaze action expressions."""
        actions = []
        
        # Convert calculations
        if rule.calculations:
            for calc in rule.calculations:
                # Convert expression to Python syntax
                expr = self._convert_expression(calc.expression)
                actions.append(f"fact.{calc.output_variable} = {expr}")
        
        # Convert outputs (set values)
        for output in rule.outputs:
            # If output has a default or calculated value, set it
            # Otherwise, it's set by calculations above
            pass
        
        return actions

    def _convert_expression(self, expression: str) -> str:
        """Convert a calculation expression to Python syntax."""
        # Basic conversion - in a full implementation, this would parse
        # the expression and convert operators, function names, etc.
        # For now, return as-is (assuming it's already Python-like)
        return expression

    def _format_value(self, value: Any) -> str:
        """Format a value for use in Python code."""
        if value is None:
            return "None"
        elif isinstance(value, str):
            return f'"{value}"'
        elif isinstance(value, bool):
            return str(value)
        elif isinstance(value, (int, float)):
            return str(value)
        elif isinstance(value, list):
            items = [self._format_value(item) for item in value]
            return f"[{', '.join(items)}]"
        else:
            return repr(value)

    def to_python_code(self, rule_set: BlazeRuleSet) -> str:
        """
        Generate Python code for Blaze rules.

        Args:
            rule_set: BlazeRuleSet to convert

        Returns:
            Python code as string
        """
        lines = [
            '"""',
            f"Blaze rules generated from policy document.",
            f"Package: {rule_set.package_name}",
            '"""',
            "",
            "from typing import Any",
            "from dataclasses import dataclass",
            "",
        ]

        # Add imports if specified
        if rule_set.imports:
            for imp in rule_set.imports:
                if imp not in lines:
                    lines.append(imp)
            lines.append("")

        # Define fact class
        lines.extend([
            "@dataclass",
            "class PolicyFact:",
            '    """Fact class representing policy data."""',
            "    pass",
            "",
        ])

        # Generate rule functions
        for rule in rule_set.rules:
            lines.extend([
                f"def rule_{rule.name.lower().replace(' ', '_').replace('-', '_')}(fact: PolicyFact) -> bool:",
                f'    """',
                f"    Rule: {rule.name}",
            ])
            
            if rule.metadata and rule.metadata.get("description"):
                lines.append(f"    {rule.metadata['description']}")
            
            lines.extend([
                '    """',
                "    # Conditions",
            ])
            
            # Add conditions
            if rule.conditions:
                for i, cond in enumerate(rule.conditions):
                    if i == 0:
                        lines.append(f"    if not ({cond}):")
                    else:
                        lines.append(f"    if not ({cond}):")
                    lines.append("        return False")
            else:
                lines.append("    # No conditions (always applies)")
            
            lines.append("")
            lines.append("    # Actions")
            
            # Add actions
            if rule.actions:
                for action in rule.actions:
                    lines.append(f"    {action}")
            else:
                lines.append("    # No actions defined")
            
            lines.extend([
                "",
                "    return True",
                "",
            ])

        # Add main execution function
        lines.extend([
            "def evaluate_rules(fact: PolicyFact) -> dict[str, Any]:",
            '    """',
            "    Evaluate all rules against a fact.",
            '    """',
            "    results = {}",
            "",
        ])

        for rule in rule_set.rules:
            rule_func = f"rule_{rule.name.lower().replace(' ', '_').replace('-', '_')}"
            lines.extend([
                f"    results['{rule.name}'] = {rule_func}(fact)",
            ])

        lines.extend([
            "    return results",
            "",
        ])

        return "\n".join(lines)



