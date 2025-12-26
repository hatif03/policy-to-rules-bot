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
    DMNBusinessKnowledgeModel,
    DMNDecision,
    DMNDecisionTable,
    DMNInputClause,
    DMNInputData,
    DMNItemDefinition,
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

        # Create ItemDefinitions for all types
        item_definitions = self._create_item_definitions(all_inputs, all_outputs)

        # Create decisions
        decisions = []
        for output_name, group_rules in output_groups.items():
            decision = self._create_decision(
                output_name,
                group_rules,
                all_inputs,
            )
            decisions.append(decision)

        # Create BKMs for reusable calculations
        bkms = self._create_bkms(rules)

        return DMNModel(
            id=model_id,
            name=model_name,
            namespace=namespace,
            expression_language="https://www.omg.org/spec/DMN/20191111/FEEL/",
            item_definitions=item_definitions,
            input_data=input_data,
            decisions=decisions,
            bkms=bkms,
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
            # Convert possible_values to strings if they exist
            output_values = None
            if out.possible_values:
                output_values = [str(v) for v in out.possible_values]
            
            output_clauses.append(
                DMNOutputClause(
                    id=f"_oc_{out.name}",
                    label=out.name,
                    name=out.name,
                    type_ref=self._feel.data_type_to_feel_type(out.data_type),
                    output_values=output_values,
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
        # Create root element with namespaces
        # Don't register namespaces separately to avoid conflicts with explicit xmlns attributes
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

        # Add ItemDefinitions
        for item_def in model.item_definitions or []:
            self._add_item_definition_element(root, item_def)

        # Add input data elements
        for input_data in model.input_data:
            self._add_input_data_element(root, input_data)

        # Add Business Knowledge Models
        for bkm in model.bkms or []:
            self._add_bkm_element(root, bkm)

        # Add decisions
        for decision in model.decisions:
            self._add_decision_element(root, decision)

        # Add Decision Requirements Diagram (DRD)
        self._add_drd_element(root, model)

        # Convert to string
        # Use method='xml' to ensure proper namespace handling
        xml_str = ET.tostring(root, encoding="unicode", method="xml")
        
        # Remove any potential duplicate attributes by re-parsing with ElementTree first
        # This ensures the XML is valid before pretty printing
        try:
            # Re-parse to validate and clean up the XML
            validated_root = ET.fromstring(xml_str)
            xml_str = ET.tostring(validated_root, encoding="unicode", method="xml")
        except ET.ParseError as e:
            logger.warning(f"XML validation failed: {str(e)}, using original XML")

        if pretty_print:
            try:
                # Parse and pretty print
                parsed = minidom.parseString(xml_str)
                xml_str = parsed.toprettyxml(indent="  ")
                # Remove extra blank lines
                lines = [line for line in xml_str.split("\n") if line.strip()]
                xml_str = "\n".join(lines)
            except Exception as e:
                # If pretty printing fails, log and return unformatted but valid XML
                logger.warning(f"Pretty printing failed: {str(e)}, returning unformatted XML")
                # Return the validated XML without pretty printing
                pass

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

    def _create_item_definitions(
        self,
        all_inputs: dict[str, DataType],
        all_outputs: dict[str, DataType],
    ) -> list[DMNItemDefinition]:
        """Create ItemDefinitions for all input and output types."""
        item_defs = []
        seen_types: set[str] = set()

        # Create ItemDefinitions for inputs
        for name, dtype in all_inputs.items():
            type_ref = self._feel.data_type_to_feel_type(dtype)
            if type_ref not in seen_types:
                item_defs.append(
                    DMNItemDefinition(
                        id=f"_item_{name}",
                        name=f"{name}Type",
                        type_ref=type_ref,
                        type_language="https://www.omg.org/spec/DMN/20191111/FEEL/",
                    )
                )
                seen_types.add(type_ref)

        # Create ItemDefinitions for outputs
        for name, dtype in all_outputs.items():
            type_ref = self._feel.data_type_to_feel_type(dtype)
            if type_ref not in seen_types:
                item_defs.append(
                    DMNItemDefinition(
                        id=f"_item_{name}",
                        name=f"{name}Type",
                        type_ref=type_ref,
                        type_language="https://www.omg.org/spec/DMN/20191111/FEEL/",
                    )
                )
                seen_types.add(type_ref)

        return item_defs

    def _create_bkms(
        self,
        rules: list[ExtractedRuleBase],
    ) -> list[DMNBusinessKnowledgeModel]:
        """Create Business Knowledge Models for reusable calculations."""
        bkms = []
        
        # Group rules with calculations that could be reusable
        calculation_groups: dict[str, list[ExtractedRuleBase]] = {}
        
        for rule in rules:
            if rule.calculations:
                for calc in rule.calculations:
                    # Use calculation expression as key
                    calc_key = calc.expression
                    if calc_key not in calculation_groups:
                        calculation_groups[calc_key] = []
                    calculation_groups[calc_key].append(rule)
        
        # Create BKMs for common calculations
        for i, (calc_expr, group_rules) in enumerate(calculation_groups.items()):
            if len(group_rules) > 1:  # Only create BKM if used by multiple rules
                # Extract parameters from calculations
                parameters = []
                if group_rules[0].inputs:
                    for inp in group_rules[0].inputs:
                        parameters.append({
                            "name": inp.name,
                            "type": self._feel.data_type_to_feel_type(inp.data_type),
                        })
                
                # Create FEEL function
                feel_function = f"function({', '.join(p['name'] for p in parameters)}) {calc_expr}"
                
                bkms.append(
                    DMNBusinessKnowledgeModel(
                        id=f"_bkm_{i}",
                        name=f"Calculate_{i}",
                        encapsulated_logic=feel_function,
                        parameters=parameters,
                    )
                )
        
        return bkms

    def _add_item_definition_element(
        self,
        parent: ET.Element,
        item_def: DMNItemDefinition,
    ) -> None:
        """Add an ItemDefinition element to the XML."""
        elem = ET.SubElement(
            parent,
            "itemDefinition",
            {
                "id": item_def.id,
                "name": item_def.name,
            },
        )

        if item_def.type_ref:
            type_ref_str = item_def.type_ref.value if isinstance(item_def.type_ref, BuiltinType) else str(item_def.type_ref)
            elem.set("typeRef", type_ref_str)

        if item_def.type_language:
            elem.set("typeLanguage", item_def.type_language)

        # Add allowed values
        if item_def.allowed_values:
            allowed_values_elem = ET.SubElement(elem, "allowedValues")
            for value in item_def.allowed_values:
                text_elem = ET.SubElement(allowed_values_elem, "text")
                text_elem.text = value

        # Add components (for complex types)
        if item_def.components:
            for component in item_def.components:
                self._add_item_definition_element(elem, component)

    def _add_bkm_element(
        self,
        parent: ET.Element,
        bkm: DMNBusinessKnowledgeModel,
    ) -> None:
        """Add a BusinessKnowledgeModel element to the XML."""
        elem = ET.SubElement(
            parent,
            "businessKnowledgeModel",
            {
                "id": bkm.id,
                "name": bkm.name,
            },
        )

        # Add variable
        var = ET.SubElement(
            elem,
            "variable",
            {
                "id": f"{bkm.id}_var",
                "name": bkm.name,
                "typeRef": "FEEL:function",
            },
        )

        # Add encapsulated logic (function definition)
        if bkm.encapsulated_logic:
            function_def = ET.SubElement(elem, "functionDefinition")
            function_def.set("kind", "FEEL")
            
            # Parse parameters
            for param in bkm.parameters:
                formal_param = ET.SubElement(function_def, "formalParameter")
                formal_param.set("name", param.get("name", ""))
                formal_param.set("typeRef", param.get("type", "Any"))
            
            # Add expression
            expression = ET.SubElement(function_def, "expression")
            expression.set("type", "FEEL")
            text_elem = ET.SubElement(expression, "text")
            text_elem.text = bkm.encapsulated_logic

    def _add_drd_element(
        self,
        parent: ET.Element,
        model: DMNModel,
    ) -> None:
        """Add Decision Requirements Diagram (DRD) to the XML."""
        # Create DMNDI element
        dmndi = ET.SubElement(parent, f"{{{DMNDI_NS}}}DMNDI")
        diagram = ET.SubElement(dmndi, f"{{{DMNDI_NS}}}DMNDiagram")
        diagram.set("id", f"DRD_{model.id}")
        diagram.set("name", f"{model.name} DRD")

        # Add shapes for input data
        x_pos = 60
        y_pos = 40
        for input_data in model.input_data:
            shape = ET.SubElement(diagram, f"{{{DMNDI_NS}}}DMNShape")
            shape.set("id", f"{input_data.id}_shape")
            shape.set("dmnElementRef", input_data.id)
            
            bounds = ET.SubElement(shape, f"{{{DC_NS}}}Bounds")
            bounds.set("x", str(x_pos))
            bounds.set("y", str(y_pos))
            bounds.set("width", "200")
            bounds.set("height", "50")
            
            label = ET.SubElement(shape, f"{{{DMNDI_NS}}}DMNLabel")
            label_bounds = ET.SubElement(label, f"{{{DC_NS}}}Bounds")
            label_bounds.set("x", str(x_pos))
            label_bounds.set("y", str(y_pos + 54))
            label_bounds.set("width", "200")
            label_bounds.set("height", "16")
            
            x_pos += 260
            if x_pos > 800:
                x_pos = 60
                y_pos += 100

        # Add shapes for BKMs
        bkm_y = y_pos + 100
        bkm_x = 620
        for bkm in model.bkms or []:
            shape = ET.SubElement(diagram, f"{{{DMNDI_NS}}}DMNShape")
            shape.set("id", f"{bkm.id}_shape")
            shape.set("dmnElementRef", bkm.id)
            
            bounds = ET.SubElement(shape, f"{{{DC_NS}}}Bounds")
            bounds.set("x", str(bkm_x))
            bounds.set("y", str(bkm_y))
            bounds.set("width", "240")
            bounds.set("height", "60")
            
            label = ET.SubElement(shape, f"{{{DMNDI_NS}}}DMNLabel")
            label_bounds = ET.SubElement(label, f"{{{DC_NS}}}Bounds")
            label_bounds.set("x", str(bkm_x))
            label_bounds.set("y", str(bkm_y + 64))
            label_bounds.set("width", "240")
            label_bounds.set("height", "16")
            
            bkm_y += 100

        # Add shapes for decisions
        decision_y = bkm_y + 100
        decision_x = 60
        for decision in model.decisions:
            shape = ET.SubElement(diagram, f"{{{DMNDI_NS}}}DMNShape")
            shape.set("id", f"{decision.id}_shape")
            shape.set("dmnElementRef", decision.id)
            
            bounds = ET.SubElement(shape, f"{{{DC_NS}}}Bounds")
            bounds.set("x", str(decision_x))
            bounds.set("y", str(decision_y))
            bounds.set("width", "200")
            bounds.set("height", "50")
            
            label = ET.SubElement(shape, f"{{{DMNDI_NS}}}DMNLabel")
            label_bounds = ET.SubElement(label, f"{{{DC_NS}}}Bounds")
            label_bounds.set("x", str(decision_x))
            label_bounds.set("y", str(decision_y + 54))
            label_bounds.set("width", "200")
            label_bounds.set("height", "16")
            
            decision_x += 260
            if decision_x > 800:
                decision_x = 60
                decision_y += 100

        # Add edges for information requirements
        edge_id = 0
        for decision in model.decisions:
            for req_id in decision.information_requirements:
                edge = ET.SubElement(diagram, f"{{{DMNDI_NS}}}DMNEdge")
                edge.set("id", f"_edge_{edge_id}")
                edge.set("dmnElementRef", f"_ir_{edge_id}")
                
                waypoint1 = ET.SubElement(edge, f"{{{DI_NS}}}waypoint")
                waypoint1.set("x", "160")
                waypoint1.set("y", str(decision_y + 25))
                
                waypoint2 = ET.SubElement(edge, f"{{{DI_NS}}}waypoint")
                waypoint2.set("x", "160")
                waypoint2.set("y", str(decision_y + 25))
                
                edge_id += 1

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

