"""
Python code generator from extracted rules.
Generates standalone Python functions/classes.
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
from services.generation.python.models import (
    PythonFunction,
    PythonClass,
    PythonModule,
)

logger = get_logger(__name__)


class PythonGenerator:
    """
    Generates Python code from extracted rules.
    
    Creates standalone Python functions or classes that implement
    the business rules as executable code.
    """

    # Operator mappings to Python operators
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
        DataType.OBJECT: "dict",
    }

    def __init__(self) -> None:
        """Initialize the Python generator."""
        pass

    def generate_module(
        self,
        rules: list[ExtractedRuleBase],
        module_name: str = "policy_rules",
        as_class: bool = False,
    ) -> PythonModule:
        """
        Generate Python module from extracted rules.

        Args:
            rules: List of extracted rules
            module_name: Name of the module
            as_class: If True, generate as a class; if False, as functions

        Returns:
            PythonModule object
        """
        functions: list[PythonFunction] = []
        classes: list[PythonClass] = []

        if as_class:
            # Generate as a class with methods
            methods = []
            for rule in rules:
                method = self._rule_to_function(rule)
                methods.append(method)
            
            rule_class = PythonClass(
                name="PolicyRules",
                methods=methods,
                docstring="Policy rules implementation class",
            )
            classes.append(rule_class)
        else:
            # Generate as standalone functions
            for rule in rules:
                func = self._rule_to_function(rule)
                functions.append(func)

        return PythonModule(
            module_name=module_name,
            functions=functions,
            classes=classes,
            imports=[
                "from typing import Any, Optional",
                "from datetime import date, datetime",
            ],
        )

    def _rule_to_function(self, rule: ExtractedRuleBase) -> PythonFunction:
        """Convert a rule to a Python function."""
        # Collect all inputs as parameters
        parameters = []
        for inp in rule.inputs:
            param = {
                "name": inp.name,
                "type": self.TYPE_MAP.get(inp.data_type, "Any"),
                "default": inp.default_value,
                "required": inp.required,
            }
            parameters.append(param)

        # Generate function body
        body_lines = []
        
        # Add condition checks
        if rule.conditions:
            for i, cond in enumerate(rule.conditions):
                cond_expr = self._condition_to_python(cond)
                if i == 0:
                    body_lines.append(f"    if not ({cond_expr}):")
                else:
                    body_lines.append(f"    if not ({cond_expr}):")
                body_lines.append("        return None")

        # Add calculations
        if rule.calculations:
            for calc in rule.calculations:
                expr = self._convert_expression(calc.expression)
                body_lines.append(f"    {calc.output_variable} = {expr}")

        # Build return value
        if rule.outputs:
            if len(rule.outputs) == 1:
                output = rule.outputs[0]
                if rule.calculations:
                    # Find calculation for this output
                    calc = next(
                        (c for c in rule.calculations if c.output_variable == output.name),
                        None,
                    )
                    if calc:
                        body_lines.append(f"    return {output.name}")
                    else:
                        body_lines.append(f"    return {output.name}  # Set by calculation")
                else:
                    body_lines.append(f"    return {output.name}")
            else:
                # Multiple outputs - return dict
                output_dict = ", ".join(
                    f'"{out.name}": {out.name}' for out in rule.outputs
                )
                body_lines.append(f"    return {{{output_dict}}}")
        else:
            body_lines.append("    return True")

        # Determine return type
        if rule.outputs:
            if len(rule.outputs) == 1:
                return_type = self.TYPE_MAP.get(rule.outputs[0].data_type, "Any")
            else:
                return_type = "dict[str, Any]"
        else:
            return_type = "bool"

        return PythonFunction(
            name=self._sanitize_name(rule.name),
            parameters=parameters,
            return_type=return_type,
            docstring=rule.description or f"Rule: {rule.name}",
            body=body_lines,
            metadata={
                "confidence_score": rule.confidence_score,
                "original_name": rule.name,
            },
        )

    def _condition_to_python(self, condition: Condition) -> str:
        """Convert a condition to Python expression."""
        var_name = condition.variable
        operator = self.OPERATOR_MAP.get(condition.operator, "==")
        
        if condition.operator in [ConditionOperator.IS_NULL, ConditionOperator.IS_NOT_NULL]:
            return f"{var_name} {operator}"
        elif condition.operator in [ConditionOperator.IN, ConditionOperator.NOT_IN]:
            value_str = self._format_value(condition.value)
            return f"{var_name} {operator} {value_str}"
        elif condition.operator in [ConditionOperator.CONTAINS, ConditionOperator.NOT_CONTAINS]:
            value_str = self._format_value(condition.value)
            return f"{value_str} {operator} {var_name}"
        else:
            value_str = self._format_value(condition.value)
            expr = f"{var_name} {operator} {value_str}"
            
            # Handle range
            if condition.value2 is not None:
                value2_str = self._format_value(condition.value2)
                expr = f"{expr} and {var_name} <= {value2_str}"
            
            return expr

    def _convert_expression(self, expression: str) -> str:
        """Convert calculation expression to Python syntax."""
        # Basic conversion - assumes expression is already Python-like
        # In a full implementation, this would parse and convert operators
        return expression

    def _format_value(self, value: Any) -> str:
        """Format a value for Python code."""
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

    def _sanitize_name(self, name: str) -> str:
        """Sanitize a name for use as Python identifier."""
        # Replace spaces and special chars with underscores
        import re
        name = re.sub(r'[^a-zA-Z0-9_]', '_', name)
        # Remove leading numbers
        name = re.sub(r'^\d+', '', name)
        # Ensure it starts with letter or underscore
        if not name or name[0].isdigit():
            name = f"rule_{name}"
        return name.lower()

    def to_python_code(self, module: PythonModule) -> str:
        """
        Generate Python code string from module.

        Args:
            module: PythonModule to convert

        Returns:
            Python code as string
        """
        lines = [
            '"""',
            f"Python code generated from policy rules.",
            f"Module: {module.module_name}",
            '"""',
            "",
        ]

        # Add imports
        if module.imports:
            for imp in module.imports:
                lines.append(imp)
            lines.append("")

        # Generate functions
        for func in module.functions:
            lines.extend(self._function_to_code(func))
            lines.append("")

        # Generate classes
        for cls in module.classes:
            lines.extend(self._class_to_code(cls))
            lines.append("")

        return "\n".join(lines)

    def _function_to_code(self, func: PythonFunction) -> list[str]:
        """Convert a function to Python code lines."""
        lines = []
        
        # Function signature
        param_strs = []
        for param in func.parameters:
            param_str = param["name"]
            if param.get("type"):
                param_str += f": {param['type']}"
            if param.get("default") is not None:
                param_str += f" = {self._format_value(param['default'])}"
            elif not param.get("required", True):
                param_str += " = None"
            param_strs.append(param_str)
        
        signature = f"def {func.name}({', '.join(param_strs)}) -> {func.return_type}:"
        lines.append(signature)
        
        # Docstring
        lines.append(f'    """{func.docstring}"""')
        
        # Body
        lines.extend(func.body)
        
        return lines

    def _class_to_code(self, cls: PythonClass) -> list[str]:
        """Convert a class to Python code lines."""
        lines = []
        
        # Class definition
        lines.append(f"class {cls.name}:")
        lines.append(f'    """{cls.docstring}"""')
        lines.append("")
        
        # Methods
        for method in cls.methods:
            method_lines = self._function_to_code(method)
            # Indent method lines
            indented = ["    " + line for line in method_lines]
            lines.extend(indented)
            lines.append("")
        
        return lines



