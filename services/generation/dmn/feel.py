"""
FEEL (Friendly Enough Expression Language) expression generator.
"""

import re
from typing import Any

from config import get_logger
from models.dmn import BuiltinType, FEELExpression
from models.rule import Condition, ConditionOperator, DataType

logger = get_logger(__name__)


class FEELGenerator:
    """
    Generates FEEL expressions from extracted rules.
    
    FEEL is the expression language used in DMN for:
    - Input expressions in decision tables
    - Condition expressions (input entries)
    - Output expressions (output entries)
    - Context definitions
    - Business Knowledge Model logic
    """

    # Operator mappings from rule operators to FEEL
    OPERATOR_MAP = {
        ConditionOperator.EQUALS: "=",
        ConditionOperator.NOT_EQUALS: "!=",
        ConditionOperator.GREATER_THAN: ">",
        ConditionOperator.GREATER_THAN_OR_EQUAL: ">=",
        ConditionOperator.LESS_THAN: "<",
        ConditionOperator.LESS_THAN_OR_EQUAL: "<=",
        ConditionOperator.CONTAINS: None,  # Special handling
        ConditionOperator.NOT_CONTAINS: None,  # Special handling
        ConditionOperator.IN: None,  # Special handling
        ConditionOperator.NOT_IN: None,  # Special handling
        ConditionOperator.IS_NULL: None,  # Special handling
        ConditionOperator.IS_NOT_NULL: None,  # Special handling
        ConditionOperator.BETWEEN: None,  # Special handling
        ConditionOperator.MATCHES: None,  # Special handling
    }

    # Data type mappings
    TYPE_MAP = {
        DataType.STRING: BuiltinType.STRING,
        DataType.NUMBER: BuiltinType.NUMBER,
        DataType.BOOLEAN: BuiltinType.BOOLEAN,
        DataType.DATE: BuiltinType.DATE,
        DataType.DATETIME: BuiltinType.DATE_TIME,
        DataType.LIST: BuiltinType.ANY,
        DataType.OBJECT: BuiltinType.ANY,
    }

    def __init__(self) -> None:
        """Initialize the FEEL generator."""
        pass

    def condition_to_feel(
        self,
        condition: Condition,
        input_name: str | None = None,
    ) -> FEELExpression:
        """
        Convert a rule condition to a FEEL expression.

        Args:
            condition: The condition to convert
            input_name: Optional override for the input name

        Returns:
            FEEL expression
        """
        var_name = input_name or condition.variable
        operator = condition.operator
        value = condition.value
        value2 = condition.value2

        # Format value for FEEL
        formatted_value = self._format_value(value)
        formatted_value2 = self._format_value(value2) if value2 is not None else None

        # Generate expression based on operator
        expression = self._generate_operator_expression(
            var_name, operator, formatted_value, formatted_value2
        )

        return FEELExpression(
            expression=expression,
            return_type=BuiltinType.BOOLEAN,
            variables_used=[var_name],
        )

    def _generate_operator_expression(
        self,
        var_name: str,
        operator: ConditionOperator,
        value: str,
        value2: str | None = None,
    ) -> str:
        """Generate FEEL expression for an operator."""
        # Simple comparison operators
        if operator in self.OPERATOR_MAP and self.OPERATOR_MAP[operator]:
            return f"{var_name} {self.OPERATOR_MAP[operator]} {value}"

        # Special operators
        if operator == ConditionOperator.CONTAINS:
            return f'contains({var_name}, {value})'

        if operator == ConditionOperator.NOT_CONTAINS:
            return f'not(contains({var_name}, {value}))'

        if operator == ConditionOperator.IN:
            return f'{var_name} in {value}'

        if operator == ConditionOperator.NOT_IN:
            return f'not({var_name} in {value})'

        if operator == ConditionOperator.IS_NULL:
            return f'{var_name} = null'

        if operator == ConditionOperator.IS_NOT_NULL:
            return f'{var_name} != null'

        if operator == ConditionOperator.BETWEEN:
            if value2:
                return f'{var_name} >= {value} and {var_name} <= {value2}'
            return f'{var_name} >= {value}'

        if operator == ConditionOperator.MATCHES:
            return f'matches({var_name}, {value})'

        # Default to equality
        return f'{var_name} = {value}'

    def _format_value(self, value: Any) -> str:
        """Format a value for FEEL expression."""
        if value is None:
            return "null"

        if isinstance(value, bool):
            return "true" if value else "false"

        if isinstance(value, (int, float)):
            return str(value)

        if isinstance(value, str):
            # Check if it's already a FEEL expression or needs quoting
            if self._is_feel_expression(value):
                return value
            # Quote strings
            return f'"{value}"'

        if isinstance(value, list):
            items = ", ".join(self._format_value(v) for v in value)
            return f"[{items}]"

        return str(value)

    def _is_feel_expression(self, value: str) -> bool:
        """Check if a string is already a FEEL expression."""
        # Starts with function call, comparison, or is a number/boolean
        feel_patterns = [
            r'^\d+(\.\d+)?$',  # Number
            r'^(true|false|null)$',  # Boolean/null
            r'^[\w]+\s*\(',  # Function call
            r'^[\w]+\s*[<>=!]',  # Comparison
            r'^\[.*\]$',  # List
            r'^".*"$',  # Already quoted
        ]
        return any(re.match(p, value) for p in feel_patterns)

    def generate_input_entry(
        self,
        condition: Condition | None,
    ) -> str:
        """
        Generate a decision table input entry.

        Args:
            condition: The condition, or None for "any" (-)

        Returns:
            FEEL input entry expression
        """
        if condition is None:
            return "-"  # FEEL "any" value

        # For simple equality, just return the value
        if condition.operator == ConditionOperator.EQUALS:
            return self._format_value(condition.value)

        # For ranges and comparisons, return the expression
        return self._generate_unary_test(condition)

    def _generate_unary_test(self, condition: Condition) -> str:
        """Generate a FEEL unary test for decision table input."""
        operator = condition.operator
        value = self._format_value(condition.value)
        value2 = self._format_value(condition.value2) if condition.value2 else None

        if operator == ConditionOperator.EQUALS:
            return value

        if operator == ConditionOperator.NOT_EQUALS:
            return f"not({value})"

        if operator == ConditionOperator.GREATER_THAN:
            return f"> {value}"

        if operator == ConditionOperator.GREATER_THAN_OR_EQUAL:
            return f">= {value}"

        if operator == ConditionOperator.LESS_THAN:
            return f"< {value}"

        if operator == ConditionOperator.LESS_THAN_OR_EQUAL:
            return f"<= {value}"

        if operator == ConditionOperator.BETWEEN:
            if value2:
                return f"[{value}..{value2}]"
            return f">= {value}"

        if operator == ConditionOperator.IN:
            return value  # Should already be a list

        if operator == ConditionOperator.NOT_IN:
            return f"not({value})"

        if operator == ConditionOperator.IS_NULL:
            return "null"

        if operator == ConditionOperator.IS_NOT_NULL:
            return "not(null)"

        # Default
        return value

    def generate_output_entry(
        self,
        value: Any,
    ) -> str:
        """
        Generate a decision table output entry.

        Args:
            value: The output value

        Returns:
            FEEL output entry expression
        """
        return self._format_value(value)

    def generate_context(
        self,
        entries: dict[str, Any],
    ) -> str:
        """
        Generate a FEEL context expression.

        Args:
            entries: Dictionary of context entries

        Returns:
            FEEL context expression
        """
        formatted_entries = []
        for key, value in entries.items():
            formatted_value = self._format_value(value)
            formatted_entries.append(f"{key}: {formatted_value}")

        return "{ " + ", ".join(formatted_entries) + " }"

    def generate_list(
        self,
        items: list[Any],
    ) -> str:
        """
        Generate a FEEL list expression.

        Args:
            items: List items

        Returns:
            FEEL list expression
        """
        formatted_items = [self._format_value(item) for item in items]
        return "[" + ", ".join(formatted_items) + "]"

    def generate_function(
        self,
        name: str,
        parameters: list[str],
        body: str,
    ) -> str:
        """
        Generate a FEEL function definition.

        Args:
            name: Function name
            parameters: Parameter names
            body: Function body expression

        Returns:
            FEEL function definition
        """
        params = ", ".join(parameters)
        return f"function({params}) {body}"

    def validate_expression(
        self,
        expression: str,
    ) -> tuple[bool, list[str]]:
        """
        Validate a FEEL expression (basic validation).

        Args:
            expression: FEEL expression to validate

        Returns:
            Tuple of (is_valid, list of errors)
        """
        errors = []

        # Check for balanced brackets
        brackets = {"{": "}", "[": "]", "(": ")"}
        stack = []

        for char in expression:
            if char in brackets:
                stack.append(brackets[char])
            elif char in brackets.values():
                if not stack or stack.pop() != char:
                    errors.append(f"Unbalanced bracket: {char}")

        if stack:
            errors.append("Unclosed brackets")

        # Check for balanced quotes
        in_string = False
        for char in expression:
            if char == '"' and (not expression or expression[expression.index(char) - 1] != '\\'):
                in_string = not in_string

        if in_string:
            errors.append("Unclosed string literal")

        return len(errors) == 0, errors

    def data_type_to_feel_type(self, data_type: DataType) -> BuiltinType:
        """Convert a rule DataType to FEEL BuiltinType."""
        return self.TYPE_MAP.get(data_type, BuiltinType.ANY)

