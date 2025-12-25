"""
Drools DRL generator from extracted rules.
"""

import re
import uuid
from typing import Any

from config import get_logger
from models.drools import (
    DRLFile,
    DroolsAction,
    DroolsCondition,
    DroolsDialect,
    DroolsGlobal,
    DroolsImport,
    DroolsRule,
    DroolsTypeDeclaration,
    KJARConfig,
    KJARModule,
)
from models.rule import Condition, ConditionOperator, DataType, ExtractedRuleBase

logger = get_logger(__name__)


class DroolsGenerator:
    """
    Generates Drools DRL files from extracted rules.
    
    Features:
    - Rule generation with conditions and actions
    - Type declarations for custom facts
    - KJAR configuration generation
    - Support for multiple DRL files
    """

    # Data type mappings to Java types
    TYPE_MAP = {
        DataType.STRING: "String",
        DataType.NUMBER: "Number",
        DataType.BOOLEAN: "Boolean",
        DataType.DATE: "java.util.Date",
        DataType.DATETIME: "java.time.LocalDateTime",
        DataType.LIST: "java.util.List",
        DataType.OBJECT: "Object",
    }

    # Operator mappings to Drools MVEL operators
    OPERATOR_MAP = {
        ConditionOperator.EQUALS: "==",
        ConditionOperator.NOT_EQUALS: "!=",
        ConditionOperator.GREATER_THAN: ">",
        ConditionOperator.GREATER_THAN_OR_EQUAL: ">=",
        ConditionOperator.LESS_THAN: "<",
        ConditionOperator.LESS_THAN_OR_EQUAL: "<=",
        ConditionOperator.CONTAINS: "contains",
        ConditionOperator.NOT_CONTAINS: "not contains",
        ConditionOperator.IN: "memberOf",
        ConditionOperator.NOT_IN: "not memberOf",
        ConditionOperator.IS_NULL: "== null",
        ConditionOperator.IS_NOT_NULL: "!= null",
    }

    def __init__(
        self,
        default_dialect: DroolsDialect = DroolsDialect.MVEL,
    ) -> None:
        """
        Initialize the Drools generator.

        Args:
            default_dialect: Default rule dialect
        """
        self.default_dialect = default_dialect

    def generate_drl(
        self,
        rules: list[ExtractedRuleBase],
        package_name: str,
        fact_type: str = "Fact",
    ) -> DRLFile:
        """
        Generate a DRL file from extracted rules.

        Args:
            rules: List of extracted rules
            package_name: Package name for the DRL
            fact_type: Name of the fact type to use

        Returns:
            DRLFile object
        """
        # Collect all inputs and outputs for type declaration
        all_fields: dict[str, str] = {}
        for rule in rules:
            for inp in rule.inputs:
                all_fields[inp.name] = self.TYPE_MAP.get(inp.data_type, "Object")
            for out in rule.outputs:
                all_fields[out.name] = self.TYPE_MAP.get(out.data_type, "Object")

        # Create type declaration
        type_decl = DroolsTypeDeclaration(
            name=fact_type,
            fields=all_fields,
        )

        # Generate rules
        drools_rules = []
        for i, rule in enumerate(rules):
            drools_rule = self._generate_rule(rule, fact_type, i)
            drools_rules.append(drools_rule)

        # Create DRL file
        return DRLFile(
            package_name=package_name,
            imports=[
                DroolsImport(class_name="java.util.List"),
                DroolsImport(class_name="java.util.Map"),
            ],
            type_declarations=[type_decl],
            rules=drools_rules,
        )

    def _generate_rule(
        self,
        rule: ExtractedRuleBase,
        fact_type: str,
        index: int,
    ) -> DroolsRule:
        """Generate a Drools rule from an extracted rule."""
        # Generate rule name
        rule_name = self._sanitize_name(rule.name) or f"Rule_{index}"

        # Generate conditions
        constraints = []
        if rule.conditions:
            for cond in rule.conditions:
                constraint = self._generate_constraint(cond)
                if constraint:
                    constraints.append(constraint)

        # If no conditions, match any fact
        if not constraints:
            constraints = ["true"]

        conditions = [
            DroolsCondition(
                pattern_type=fact_type,
                binding="$fact",
                constraints=constraints,
            )
        ]

        # Generate actions
        actions = []
        for out in rule.outputs:
            if out.possible_values:
                value = out.possible_values[0]
            else:
                value = "true" if out.data_type == DataType.BOOLEAN else '""'

            action = DroolsAction(
                action_type="modify",
                target="$fact",
                code=f'{out.name} = {self._format_value(value, out.data_type)}',
            )
            actions.append(action)

        return DroolsRule(
            name=rule_name,
            description=rule.description,
            dialect=self.default_dialect,
            conditions=conditions,
            actions=actions,
            source_rule_ids=[rule.name],
        )

    def _generate_constraint(self, condition: Condition) -> str | None:
        """Generate a Drools constraint from a rule condition."""
        var = condition.variable
        op = condition.operator
        value = condition.value

        if op == ConditionOperator.IS_NULL:
            return f"{var} == null"

        if op == ConditionOperator.IS_NOT_NULL:
            return f"{var} != null"

        if op == ConditionOperator.BETWEEN:
            if condition.value2 is not None:
                return f"{var} >= {value} && {var} <= {condition.value2}"
            return f"{var} >= {value}"

        if op == ConditionOperator.MATCHES:
            return f'{var} matches "{value}"'

        if op == ConditionOperator.IN:
            if isinstance(value, list):
                formatted = ", ".join(self._format_value(v) for v in value)
                return f"{var} in ({formatted})"
            return f"{var} in ({value})"

        if op == ConditionOperator.NOT_IN:
            if isinstance(value, list):
                formatted = ", ".join(self._format_value(v) for v in value)
                return f"{var} not in ({formatted})"
            return f"{var} not in ({value})"

        if op == ConditionOperator.CONTAINS:
            return f'{var} contains {self._format_value(value)}'

        if op == ConditionOperator.NOT_CONTAINS:
            return f'{var} not contains {self._format_value(value)}'

        # Standard comparison
        drools_op = self.OPERATOR_MAP.get(op, "==")
        formatted_value = self._format_value(value)

        return f"{var} {drools_op} {formatted_value}"

    def _format_value(
        self,
        value: Any,
        data_type: DataType | None = None,
    ) -> str:
        """Format a value for Drools."""
        if value is None:
            return "null"

        if isinstance(value, bool):
            return "true" if value else "false"

        if isinstance(value, (int, float)):
            return str(value)

        if isinstance(value, str):
            # Check if it's already a numeric or boolean string
            if value.lower() in ("true", "false"):
                return value.lower()
            try:
                float(value)
                return value
            except ValueError:
                pass
            # Quote strings
            return f'"{value}"'

        return str(value)

    def _sanitize_name(self, name: str) -> str:
        """Sanitize a name for use as a Drools identifier."""
        # Replace spaces and special characters
        sanitized = re.sub(r"[^a-zA-Z0-9_]", "_", name)
        # Ensure it doesn't start with a number
        if sanitized and sanitized[0].isdigit():
            sanitized = "_" + sanitized
        return sanitized

    def to_drl_string(self, drl_file: DRLFile) -> str:
        """
        Convert a DRL file to string format.

        Args:
            drl_file: DRL file object

        Returns:
            DRL file content as string
        """
        lines: list[str] = []

        # Package
        lines.append(f"package {drl_file.package_name};")
        lines.append("")

        # Imports
        for imp in drl_file.imports:
            if imp.is_static:
                lines.append(f"import static {imp.class_name};")
            elif imp.is_function:
                lines.append(f"import function {imp.class_name};")
            else:
                lines.append(f"import {imp.class_name};")

        if drl_file.imports:
            lines.append("")

        # Globals
        for glob in drl_file.globals:
            lines.append(f"global {glob.type_name} {glob.variable_name};")

        if drl_file.globals:
            lines.append("")

        # Type declarations
        for type_decl in drl_file.type_declarations:
            lines.append(f"declare {type_decl.name}")
            for field_name, field_type in type_decl.fields.items():
                lines.append(f"    {field_name} : {field_type}")
            lines.append("end")
            lines.append("")

        # Functions
        for func in drl_file.functions:
            params = ", ".join(
                f"{p['type']} {p['name']}" for p in func.parameters
            )
            lines.append(f"function {func.return_type} {func.name}({params}) {{")
            lines.append(f"    {func.body}")
            lines.append("}")
            lines.append("")

        # Queries
        for query in drl_file.queries:
            params = ", ".join(
                f"{p['type']} {p['name']}" for p in query.parameters
            )
            lines.append(f"query {query.name}({params})")
            for cond in query.conditions:
                lines.append(f"    {self._format_condition(cond)}")
            lines.append("end")
            lines.append("")

        # Rules
        for rule in drl_file.rules:
            lines.extend(self._format_rule(rule))
            lines.append("")

        return "\n".join(lines)

    def _format_condition(self, condition: DroolsCondition) -> str:
        """Format a Drools condition."""
        parts = []

        if condition.binding:
            parts.append(f"{condition.binding} : ")

        parts.append(condition.pattern_type)

        if condition.constraints:
            constraints_str = ", ".join(condition.constraints)
            parts.append(f"({constraints_str})")

        if condition.from_clause:
            parts.append(f" from {condition.from_clause}")

        return "".join(parts)

    def _format_rule(self, rule: DroolsRule) -> list[str]:
        """Format a Drools rule."""
        lines: list[str] = []

        # Rule header
        lines.append(f'rule "{rule.name}"')

        # Attributes
        if rule.salience != 0:
            lines.append(f"    salience {rule.salience}")
        if rule.no_loop:
            lines.append("    no-loop true")
        if rule.lock_on_active:
            lines.append("    lock-on-active true")
        if rule.agenda_group:
            lines.append(f'    agenda-group "{rule.agenda_group}"')
        if rule.activation_group:
            lines.append(f'    activation-group "{rule.activation_group}"')
        if rule.ruleflow_group:
            lines.append(f'    ruleflow-group "{rule.ruleflow_group}"')
        if not rule.enabled:
            lines.append("    enabled false")
        if rule.dialect != DroolsDialect.MVEL:
            lines.append(f'    dialect "{rule.dialect.value}"')
        if rule.timer:
            lines.append(f'    timer ({rule.timer})')

        # When clause
        lines.append("when")
        for cond in rule.conditions:
            lines.append(f"    {self._format_condition(cond)}")

        # Then clause
        lines.append("then")
        for action in rule.actions:
            if action.action_type == "modify":
                lines.append(f"    modify({action.target}) {{ {action.code} }};")
            elif action.action_type == "insert":
                lines.append(f"    insert({action.code});")
            elif action.action_type == "delete" or action.action_type == "retract":
                lines.append(f"    delete({action.target});")
            elif action.action_type == "update":
                lines.append(f"    update({action.target});")
            else:
                lines.append(f"    {action.code}")

        lines.append("end")

        return lines

    def generate_kjar(
        self,
        rules: list[ExtractedRuleBase],
        group_id: str,
        artifact_id: str,
        version: str = "1.0.0",
        package_name: str | None = None,
    ) -> KJARConfig:
        """
        Generate a KJAR configuration with DRL files.

        Args:
            rules: List of extracted rules
            group_id: Maven group ID
            artifact_id: Maven artifact ID
            version: Version string
            package_name: Package name for rules

        Returns:
            KJAR configuration
        """
        pkg = package_name or f"{group_id}.{artifact_id}"

        # Generate main DRL file
        drl_file = self.generate_drl(
            rules=rules,
            package_name=pkg,
            fact_type="PolicyFact",
        )

        # Create KJAR module
        module = KJARModule(
            group_id=group_id,
            artifact_id=artifact_id,
            version=version,
            kie_base_name=f"{artifact_id}KBase",
            kie_session_name=f"{artifact_id}KSession",
            packages=[pkg],
        )

        return KJARConfig(
            module=module,
            drl_files=[drl_file],
        )

    def generate_kmodule_xml(self, kjar: KJARConfig) -> str:
        """
        Generate kmodule.xml content for a KJAR.

        Args:
            kjar: KJAR configuration

        Returns:
            kmodule.xml content
        """
        module = kjar.module
        packages = " ".join(module.packages)

        return f"""<?xml version="1.0" encoding="UTF-8"?>
<kmodule xmlns="http://www.drools.org/xsd/kmodule">
    <kbase name="{module.kie_base_name}" packages="{packages}">
        <ksession name="{module.kie_session_name}" default="true"/>
    </kbase>
</kmodule>
"""

    def generate_pom_xml(self, kjar: KJARConfig) -> str:
        """
        Generate pom.xml content for a KJAR.

        Args:
            kjar: KJAR configuration

        Returns:
            pom.xml content
        """
        module = kjar.module

        return f"""<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 http://maven.apache.org/xsd/maven-4.0.0.xsd">
    <modelVersion>4.0.0</modelVersion>

    <groupId>{module.group_id}</groupId>
    <artifactId>{module.artifact_id}</artifactId>
    <version>{module.version}</version>
    <packaging>kjar</packaging>

    <properties>
        <java.version>17</java.version>
        <drools.version>8.44.0.Final</drools.version>
    </properties>

    <dependencies>
        <dependency>
            <groupId>org.drools</groupId>
            <artifactId>drools-core</artifactId>
            <version>${{drools.version}}</version>
        </dependency>
        <dependency>
            <groupId>org.drools</groupId>
            <artifactId>drools-compiler</artifactId>
            <version>${{drools.version}}</version>
        </dependency>
    </dependencies>

    <build>
        <plugins>
            <plugin>
                <groupId>org.kie</groupId>
                <artifactId>kie-maven-plugin</artifactId>
                <version>${{drools.version}}</version>
                <extensions>true</extensions>
            </plugin>
        </plugins>
    </build>
</project>
"""

