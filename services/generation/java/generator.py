"""
Java code generator from extracted rules.
Generates standalone Java classes.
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
from services.generation.java.models import JavaClass, JavaMethod

logger = get_logger(__name__)


class JavaGenerator:
    """
    Generates Java code from extracted rules.
    
    Creates standalone Java classes with methods that implement
    the business rules as executable code.
    """

    # Operator mappings to Java operators
    OPERATOR_MAP = {
        ConditionOperator.EQUALS: "==",
        ConditionOperator.NOT_EQUALS: "!=",
        ConditionOperator.GREATER_THAN: ">",
        ConditionOperator.GREATER_THAN_OR_EQUAL: ">=",
        ConditionOperator.LESS_THAN: "<",
        ConditionOperator.LESS_THAN_OR_EQUAL: "<=",
        ConditionOperator.CONTAINS: ".contains",
        ConditionOperator.NOT_CONTAINS: "!.contains",
        ConditionOperator.IN: ".contains",
        ConditionOperator.NOT_IN: "!.contains",
        ConditionOperator.IS_NULL: "== null",
        ConditionOperator.IS_NOT_NULL: "!= null",
    }

    # Data type mappings to Java types
    TYPE_MAP = {
        DataType.STRING: "String",
        DataType.NUMBER: "Double",
        DataType.BOOLEAN: "Boolean",
        DataType.DATE: "LocalDate",
        DataType.DATETIME: "LocalDateTime",
        DataType.LIST: "List",
        DataType.OBJECT: "Object",
    }

    def __init__(self) -> None:
        """Initialize the Java generator."""
        pass

    def generate_class(
        self,
        rules: list[ExtractedRuleBase],
        package_name: str = "com.policy.rules",
        class_name: str = "PolicyRules",
    ) -> JavaClass:
        """
        Generate Java class from extracted rules.

        Args:
            rules: List of extracted rules
            package_name: Java package name
            class_name: Java class name

        Returns:
            JavaClass object
        """
        methods: list[JavaMethod] = []

        for rule in rules:
            method = self._rule_to_method(rule)
            methods.append(method)

        return JavaClass(
            package_name=package_name,
            class_name=class_name,
            methods=methods,
            imports=[
                "import java.util.*;",
                "import java.time.*;",
            ],
            docstring=f"Policy rules implementation class with {len(rules)} rules",
        )

    def _rule_to_method(self, rule: ExtractedRuleBase) -> JavaMethod:
        """Convert a rule to a Java method."""
        # Collect all inputs as parameters
        parameters = []
        for inp in rule.inputs:
            param = {
                "type": self.TYPE_MAP.get(inp.data_type, "Object"),
                "name": self._sanitize_name(inp.name),
<<<<<<< HEAD
                "original_name": inp.name,  # Store original for condition matching
=======
>>>>>>> a0710e1ee26e8181dbe38bd028828579a0f080d5
            }
            parameters.append(param)

        # Generate method body
        body_lines = []
        
        # Add condition checks
        if rule.conditions:
            for cond in rule.conditions:
                cond_expr = self._condition_to_java(cond, parameters)
                body_lines.append(f"        if (!({cond_expr})) {{")
                body_lines.append("            return null;")
                body_lines.append("        }")

        # Add calculations
        if rule.calculations:
            for calc in rule.calculations:
                expr = self._convert_expression(calc.expression)
                output_type = self._get_output_type(rule, calc.output_variable)
                body_lines.append(f"        {output_type} {calc.output_variable} = {expr};")

        # Build return value
        if rule.outputs:
            if len(rule.outputs) == 1:
                output = rule.outputs[0]
                if rule.calculations:
                    calc = next(
                        (c for c in rule.calculations if c.output_variable == output.name),
                        None,
                    )
                    if calc:
                        body_lines.append(f"        return {output.name};")
                    else:
                        body_lines.append(f"        return {output.name};  // Set by calculation")
                else:
                    body_lines.append(f"        return {output.name};")
            else:
                # Multiple outputs - return Map
                body_lines.append("        Map<String, Object> result = new HashMap<>();")
                for out in rule.outputs:
                    body_lines.append(f'        result.put("{out.name}", {out.name});')
                body_lines.append("        return result;")
        else:
            body_lines.append("        return true;")

        # Determine return type
        if rule.outputs:
            if len(rule.outputs) == 1:
                return_type = self.TYPE_MAP.get(rule.outputs[0].data_type, "Object")
            else:
                return_type = "Map<String, Object>"
        else:
            return_type = "Boolean"

        method_name = self._sanitize_name(rule.name, is_method=True)

        return JavaMethod(
            name=method_name,
            return_type=return_type,
            parameters=parameters,
            body=body_lines,
            docstring=f"Rule: {rule.name}\n{rule.description or ''}",
            modifiers=["public", "static"],
            metadata={
                "confidence_score": rule.confidence_score,
                "original_name": rule.name,
            },
        )

    def _condition_to_java(
        self,
        condition: Condition,
        parameters: list[dict[str, Any]],
    ) -> str:
        """Convert a condition to Java expression."""
        var_name = condition.variable
        operator = self.OPERATOR_MAP.get(condition.operator, "==")
        
        # Find parameter name (may be sanitized)
        param_name = next(
            (p["name"] for p in parameters if p.get("original_name") == var_name),
            self._sanitize_name(var_name),
        )
        
        if condition.operator in [ConditionOperator.IS_NULL, ConditionOperator.IS_NOT_NULL]:
            return f"{param_name} {operator}"
        elif condition.operator in [ConditionOperator.CONTAINS, ConditionOperator.NOT_CONTAINS]:
            value_str = self._format_value(condition.value)
            if operator.startswith("."):
                return f"{value_str}{operator}({param_name})"
            else:
                return f"{param_name}{operator} {value_str}"
        elif condition.operator in [ConditionOperator.IN, ConditionOperator.NOT_IN]:
            value_str = self._format_value(condition.value)
            if isinstance(condition.value, list):
                return f"{value_str}.contains({param_name})"
            else:
                return f"{param_name} {operator.replace('.', '')} {value_str}"
        else:
            value_str = self._format_value(condition.value)
            expr = f"{param_name} {operator} {value_str}"
            
            # Handle range
            if condition.value2 is not None:
                value2_str = self._format_value(condition.value2)
                expr = f"{expr} && {param_name} <= {value2_str}"
            
            return expr

    def _get_output_type(self, rule: ExtractedRuleBase, output_name: str) -> str:
        """Get Java type for an output variable."""
        output = next((out for out in rule.outputs if out.name == output_name), None)
        if output:
            return self.TYPE_MAP.get(output.data_type, "Object")
        return "Object"

    def _convert_expression(self, expression: str) -> str:
        """Convert calculation expression to Java syntax."""
        # Basic conversion - assumes expression is Java-like
        # In a full implementation, this would parse and convert operators
        return expression

    def _format_value(self, value: Any) -> str:
        """Format a value for Java code."""
        if value is None:
            return "null"
        elif isinstance(value, str):
            return f'"{value}"'
        elif isinstance(value, bool):
            return str(value).lower()
        elif isinstance(value, (int, float)):
            return str(value)
        elif isinstance(value, list):
            items = [self._format_value(item) for item in value]
            return f"Arrays.asList({', '.join(items)})"
        else:
            return str(value)

    def _sanitize_name(self, name: str, is_method: bool = False) -> str:
        """Sanitize a name for use as Java identifier."""
        import re
        # Replace spaces and special chars
        name = re.sub(r'[^a-zA-Z0-9_]', '_', name)
        # Convert to camelCase for methods/variables
        if is_method:
            parts = name.split('_')
            if len(parts) > 1:
                name = parts[0].lower() + ''.join(p.capitalize() for p in parts[1:])
            else:
                name = name.lower()
        # Ensure it starts with letter
        if not name or name[0].isdigit():
            name = f"rule{name}"
        return name

    def to_java_code(self, java_class: JavaClass) -> str:
        """
        Generate Java code string from class.

        Args:
            java_class: JavaClass to convert

        Returns:
            Java code as string
        """
        lines = []

        # Package declaration
        if java_class.package_name:
            lines.append(f"package {java_class.package_name};")
            lines.append("")

        # Imports
        if java_class.imports:
            for imp in java_class.imports:
                lines.append(imp)
            lines.append("")

        # Class Javadoc
        if java_class.docstring:
            lines.append("/**")
            for line in java_class.docstring.split("\n"):
                lines.append(f" * {line}")
            lines.append(" */")

        # Class declaration
        lines.append(f"public class {java_class.class_name} {{")
        lines.append("")

        # Methods
        for method in java_class.methods:
            lines.extend(self._method_to_code(method))
            lines.append("")

        lines.append("}")

        return "\n".join(lines)

    def _method_to_code(self, method: JavaMethod) -> list[str]:
        """Convert a method to Java code lines."""
        lines = []
        
        # Method Javadoc
        if method.docstring:
            lines.append("    /**")
            for line in method.docstring.split("\n"):
                lines.append(f"     * {line}")
            lines.append("     */")
        
        # Method signature
        modifiers = " ".join(method.modifiers or ["public"])
        param_strs = [
            f"{param['type']} {param['name']}" for param in method.parameters
        ]
        signature = (
            f"    {modifiers} {method.return_type} {method.name}"
            f"({', '.join(param_strs)}) {{"
        )
        lines.append(signature)
        
        # Body
        lines.extend(method.body)
        
        lines.append("    }")
        
        return lines



