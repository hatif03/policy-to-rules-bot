"""
DMN XML generator from extracted rules.
"""

import uuid
import xml.etree.ElementTree as ET
from typing import Any
from xml.dom import minidom

from config import get_logger
from models.dmn import (
    BuiltinType,
    DMNDecision,
    DMNDecisionTable,
    DMNInputClause,
    DMNInputData,
    DMNModel,
    DMNOutputClause,
    DMNRule,
    HitPolicy,
)
from models.rule import ConditionOperator, DataType, ExtractedRuleBase
from services.generation.dmn.feel import FEELGenerator

logger = get_logger(__name__)

# XML namespaces for DMN 1.3
DMN_NS = "https://www.omg.org/spec/DMN/20191111/MODEL/"
DMNDI_NS = "https://www.omg.org/spec/DMN/20191111/DMNDI/"
DC_NS = "http://www.omg.org/spec/DMN/20180521/DC/"
DI_NS = "http://www.omg.org/spec/DMN/20180521/DI/"


class DMNGenerator:
    """
    Generates DMN 1.3 compliant XML from extracted rules.
    
    Features:
    - Decision Requirements Diagram (DRD) elements
    - Decision Tables with configurable hit policies
    - FEEL expressions for conditions and outputs
    - ItemDefinitions for type definitions
    - Business Knowledge Models for reusable logic
    """

    def __init__(self) -> None:
        """Initialize the DMN generator."""
        self._feel = FEELGenerator()
        self._ns_prefix = "dmn"

    def generate_model(
        self,
        rules: list[ExtractedRuleBase],
        model_name: str,
        model_id: str | None = None,
        namespace: str | None = None,
    ) -> DMNModel:
        """
        Generate a DMN model from extracted rules.

        Args:
            rules: List of extracted rules
            model_name: Name for the DMN model
            model_id: Optional model ID
            namespace: Optional namespace

        Returns:
            DMNModel object
        """
        model_id = model_id or f"_dmn_{uuid.uuid4().hex[:8]}"
        namespace = namespace or f"https://generated.dmn/{model_name.lower().replace(' ', '-')}"

        # Collect all unique inputs and outputs
        all_inputs: dict[str, DataType] = {}
        all_outputs: dict[str, DataType] = {}

        for rule in rules:
            for inp in rule.inputs:
                all_inputs[inp.name] = inp.data_type
            for out in rule.outputs:
                all_outputs[out.name] = out.data_type

        # Create input data elements
        input_data = [
            DMNInputData(
                id=f"_input_{name}",
                name=name,
                type_ref=self._feel.data_type_to_feel_type(dtype),
            )
            for name, dtype in all_inputs.items()
        ]

        # Group rules by output for separate decisions
        output_groups = self._group_rules_by_output(rules)

        # Create decisions
        decisions = []
        for output_name, group_rules in output_groups.items():
            decision = self._create_decision(
                output_name,
                group_rules,
                all_inputs,
            )
            decisions.append(decision)

        return DMNModel(
            id=model_id,
            name=model_name,
            namespace=namespace,
            input_data=input_data,
            decisions=decisions,
        )

    def _group_rules_by_output(
        self,
        rules: list[ExtractedRuleBase],
    ) -> dict[str, list[ExtractedRuleBase]]:
        """Group rules by their primary output."""
        groups: dict[str, list[ExtractedRuleBase]] = {}

        for rule in rules:
            if rule.outputs:
                output_name = rule.outputs[0].name
                if output_name not in groups:
                    groups[output_name] = []
                groups[output_name].append(rule)

        return groups

    def _create_decision(
        self,
        output_name: str,
        rules: list[ExtractedRuleBase],
        all_inputs: dict[str, DataType],
    ) -> DMNDecision:
        """Create a DMN decision with decision table."""
        decision_id = f"_decision_{output_name}"

        # Collect inputs used by these rules
        used_inputs = set()
        for rule in rules:
            for inp in rule.inputs:
                used_inputs.add(inp.name)

        # Create input clauses
        input_clauses = [
            DMNInputClause(
                id=f"_ic_{name}",
                label=name,
                name=name,
                type_ref=self._feel.data_type_to_feel_type(all_inputs.get(name, DataType.STRING)),
                input_expression=name,
            )
            for name in sorted(used_inputs)
        ]

        # Create output clauses
        output_clauses = []
        if rules and rules[0].outputs:
            out = rules[0].outputs[0]
            output_clauses.append(
                DMNOutputClause(
                    id=f"_oc_{out.name}",
                    label=out.name,
                    name=out.name,
                    type_ref=self._feel.data_type_to_feel_type(out.data_type),
                    output_values=out.possible_values,
                )
            )

        # Create decision table rules
        dt_rules = []
        for i, rule in enumerate(rules):
            dt_rule = self._create_dt_rule(rule, list(sorted(used_inputs)), i)
            dt_rules.append(dt_rule)

        # Determine hit policy
        hit_policy = self._determine_hit_policy(rules)

        decision_table = DMNDecisionTable(
            id=f"_dt_{output_name}",
            name=f"{output_name}Table",
            hit_policy=hit_policy,
            input_clauses=input_clauses,
            output_clauses=output_clauses,
            rules=dt_rules,
        )

        return DMNDecision(
            id=decision_id,
            name=output_name,
            decision_logic=decision_table,
            information_requirements=[f"_input_{name}" for name in used_inputs],
            output_type=output_clauses[0].type_ref if output_clauses else BuiltinType.STRING,
        )

    def _create_dt_rule(
        self,
        rule: ExtractedRuleBase,
        input_names: list[str],
        index: int,
    ) -> DMNRule:
        """Create a decision table rule from an extracted rule."""
        # Build input entries
        input_entries = []
        input_conditions = {
            cond.variable: cond
            for cond in (rule.conditions or [])
        }

        for name in input_names:
            if name in input_conditions:
                entry = self._feel.generate_input_entry(input_conditions[name])
            else:
                entry = "-"  # Any value
            input_entries.append(entry)

        # Build output entries
        output_entries = []
        for out in rule.outputs:
            if out.possible_values:
                output_entries.append(self._feel.generate_output_entry(out.possible_values[0]))
            else:
                # Use a default or the output description as a placeholder
                output_entries.append(self._feel.generate_output_entry(True))

        return DMNRule(
            id=f"_rule_{index}",
            description=rule.description,
            input_entries=input_entries,
            output_entries=output_entries,
        )

    def _determine_hit_policy(
        self,
        rules: list[ExtractedRuleBase],
    ) -> HitPolicy:
        """Determine appropriate hit policy for rules."""
        # Simple heuristic: if rules might overlap, use FIRST
        # Otherwise, use UNIQUE
        if len(rules) > 1:
            return HitPolicy.FIRST
        return HitPolicy.UNIQUE

    def to_xml(
        self,
        model: DMNModel,
        pretty_print: bool = True,
    ) -> str:
        """
        Convert DMN model to XML string.

        Args:
            model: DMN model to convert
            pretty_print: Whether to format the XML

        Returns:
            DMN XML string
        """
        # Register namespaces
        ET.register_namespace("", DMN_NS)
        ET.register_namespace("dmndi", DMNDI_NS)
        ET.register_namespace("dc", DC_NS)
        ET.register_namespace("di", DI_NS)

        # Create root element
        root = ET.Element(
            "definitions",
            {
                "xmlns": DMN_NS,
                "xmlns:dmndi": DMNDI_NS,
                "xmlns:dc": DC_NS,
                "xmlns:di": DI_NS,
                "id": model.id,
                "name": model.name,
                "namespace": model.namespace,
                "expressionLanguage": model.expression_language,
            },
        )

        # Add input data elements
        for input_data in model.input_data:
            self._add_input_data_element(root, input_data)

        # Add decisions
        for decision in model.decisions:
            self._add_decision_element(root, decision)

        # Convert to string
        xml_str = ET.tostring(root, encoding="unicode")

        if pretty_print:
            xml_str = minidom.parseString(xml_str).toprettyxml(indent="  ")
            # Remove extra blank lines
            lines = [line for line in xml_str.split("\n") if line.strip()]
            xml_str = "\n".join(lines)

        return xml_str

    def _add_input_data_element(
        self,
        parent: ET.Element,
        input_data: DMNInputData,
    ) -> None:
        """Add an inputData element to the XML."""
        elem = ET.SubElement(
            parent,
            "inputData",
            {
                "id": input_data.id,
                "name": input_data.name,
            },
        )

        # Add variable element
        var = ET.SubElement(
            elem,
            "variable",
            {
                "id": f"{input_data.id}_var",
                "name": input_data.name,
                "typeRef": input_data.type_ref.value if isinstance(input_data.type_ref, BuiltinType) else str(input_data.type_ref),
            },
        )

    def _add_decision_element(
        self,
        parent: ET.Element,
        decision: DMNDecision,
    ) -> None:
        """Add a decision element to the XML."""
        elem = ET.SubElement(
            parent,
            "decision",
            {
                "id": decision.id,
                "name": decision.name,
            },
        )

        # Add variable
        output_type = decision.output_type.value if isinstance(decision.output_type, BuiltinType) else str(decision.output_type)
        var = ET.SubElement(
            elem,
            "variable",
            {
                "id": f"{decision.id}_var",
                "name": decision.name,
                "typeRef": output_type,
            },
        )

        # Add information requirements
        for req_id in decision.information_requirements:
            req = ET.SubElement(elem, "informationRequirement", {"id": f"_ir_{uuid.uuid4().hex[:8]}"})
            required_input = ET.SubElement(req, "requiredInput", {"href": f"#{req_id}"})

        # Add decision table
        if decision.decision_logic:
            self._add_decision_table(elem, decision.decision_logic)

    def _add_decision_table(
        self,
        parent: ET.Element,
        dt: DMNDecisionTable,
    ) -> None:
        """Add a decision table element to the XML."""
        table = ET.SubElement(
            parent,
            "decisionTable",
            {
                "id": dt.id,
                "hitPolicy": dt.hit_policy.value,
            },
        )

        # Add input clauses
        for ic in dt.input_clauses:
            input_elem = ET.SubElement(table, "input", {"id": ic.id, "label": ic.label})
            expr = ET.SubElement(
                input_elem,
                "inputExpression",
                {
                    "id": f"{ic.id}_expr",
                    "typeRef": ic.type_ref.value if isinstance(ic.type_ref, BuiltinType) else str(ic.type_ref),
                },
            )
            text = ET.SubElement(expr, "text")
            text.text = ic.input_expression

        # Add output clauses
        for oc in dt.output_clauses:
            output_elem = ET.SubElement(
                table,
                "output",
                {
                    "id": oc.id,
                    "label": oc.label,
                    "name": oc.name,
                    "typeRef": oc.type_ref.value if isinstance(oc.type_ref, BuiltinType) else str(oc.type_ref),
                },
            )

        # Add rules
        for rule in dt.rules:
            self._add_rule(table, rule)

    def _add_rule(
        self,
        parent: ET.Element,
        rule: DMNRule,
    ) -> None:
        """Add a rule element to the decision table."""
        rule_elem = ET.SubElement(parent, "rule", {"id": rule.id})

        if rule.description:
            desc = ET.SubElement(rule_elem, "description")
            desc.text = rule.description

        # Add input entries
        for i, entry in enumerate(rule.input_entries):
            ie = ET.SubElement(rule_elem, "inputEntry", {"id": f"{rule.id}_ie_{i}"})
            text = ET.SubElement(ie, "text")
            text.text = entry

        # Add output entries
        for i, entry in enumerate(rule.output_entries):
            oe = ET.SubElement(rule_elem, "outputEntry", {"id": f"{rule.id}_oe_{i}"})
            text = ET.SubElement(oe, "text")
            text.text = entry

