"""
DMN XML importer for round-trip editing.
Parses existing DMN XML files into DMNModel objects.
"""

import xml.etree.ElementTree as ET
from typing import Any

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

logger = get_logger(__name__)

# DMN namespaces
DMN_NS = "https://www.omg.org/spec/DMN/20191111/MODEL/"
DMNDI_NS = "https://www.omg.org/spec/DMN/20191111/DMNDI/"
DC_NS = "http://www.omg.org/spec/DMN/20180521/DC/"
DI_NS = "http://www.omg.org/spec/DMN/20180521/DI/"


class DMNImporter:
    """
    Imports DMN XML files into DMNModel objects.
    Supports round-trip editing by parsing existing DMN files.
    """

    def __init__(self) -> None:
        """Initialize the DMN importer."""
        pass

    def parse_xml(self, xml_content: str) -> DMNModel:
        """
        Parse DMN XML content into a DMNModel object.

        Args:
            xml_content: DMN XML string

        Returns:
            DMNModel object

        Raises:
            ValueError: If XML is invalid or cannot be parsed
        """
        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError as e:
            raise ValueError(f"Invalid XML: {str(e)}")

        # Extract namespace
        ns = self._extract_namespace(root)

        # Parse model metadata
        model_id = root.get("id", "")
        model_name = root.get("name", "Untitled")
        namespace = root.get("namespace", "https://example.com/dmn")
        expression_language = root.get("expressionLanguage", "https://www.omg.org/spec/DMN/20191111/FEEL/")

        # Parse ItemDefinitions
        item_definitions = self._parse_item_definitions(root, ns)

        # Parse InputData
        input_data = self._parse_input_data(root, ns)

        # Parse Business Knowledge Models
        bkms = self._parse_bkms(root, ns)

        # Parse Decisions
        decisions = self._parse_decisions(root, ns)

        return DMNModel(
            id=model_id,
            name=model_name,
            namespace=namespace,
            expression_language=expression_language,
            item_definitions=item_definitions,
            input_data=input_data,
            decisions=decisions,
            bkms=bkms,
        )

    def _extract_namespace(self, root: ET.Element) -> dict[str, str]:
        """Extract namespace mappings from root element."""
        ns = {}
        for prefix, uri in root.attrib.items():
            if prefix.startswith("xmlns"):
                if prefix == "xmlns":
                    ns[""] = uri
                else:
                    ns[prefix[6:]] = uri  # Remove "xmlns:" prefix
        return ns

    def _get_ns_tag(self, tag: str, ns: dict[str, str]) -> str:
        """Get fully qualified tag name with namespace."""
        if "{" in tag:
            return tag
        default_ns = ns.get("", DMN_NS)
        return f"{{{default_ns}}}{tag}"

    def _parse_item_definitions(
        self,
        root: ET.Element,
        ns: dict[str, str],
    ) -> list[DMNItemDefinition]:
        """Parse ItemDefinition elements."""
        item_defs = []
        item_def_tag = self._get_ns_tag("itemDefinition", ns)

        for elem in root.findall(f".//{item_def_tag}"):
            item_id = elem.get("id", "")
            item_name = elem.get("name", "")
            type_ref = elem.get("typeRef")
            type_language = elem.get("typeLanguage", "http://www.omg.org/spec/DMN/20191111/FEEL/")

            # Parse allowed values
            allowed_values = None
            allowed_values_elem = elem.find(f".//{self._get_ns_tag('allowedValues', ns)}")
            if allowed_values_elem is not None:
                allowed_values = [v.text for v in allowed_values_elem.findall(f".//{self._get_ns_tag('text', ns)}") if v.text]

            # Parse components (for complex types)
            components = []
            component_tag = self._get_ns_tag("itemComponent", ns)
            for comp_elem in elem.findall(f".//{component_tag}"):
                comp_id = comp_elem.get("id", "")
                comp_name = comp_elem.get("name", "")
                comp_type_ref = comp_elem.get("typeRef")
                components.append(
                    DMNItemDefinition(
                        id=comp_id,
                        name=comp_name,
                        type_ref=comp_type_ref,
                        type_language=type_language,
                    )
                )

            item_defs.append(
                DMNItemDefinition(
                    id=item_id,
                    name=item_name,
                    type_ref=type_ref,
                    type_language=type_language,
                    allowed_values=allowed_values,
                    components=components if components else None,
                )
            )

        return item_defs

    def _parse_input_data(
        self,
        root: ET.Element,
        ns: dict[str, str],
    ) -> list[DMNInputData]:
        """Parse InputData elements."""
        input_data_list = []
        input_data_tag = self._get_ns_tag("inputData", ns)

        for elem in root.findall(f".//{input_data_tag}"):
            input_id = elem.get("id", "")
            input_name = elem.get("name", "")

            # Get type from variable element
            type_ref = BuiltinType.STRING
            variable_tag = self._get_ns_tag("variable", ns)
            variable_elem = elem.find(f".//{variable_tag}")
            if variable_elem is not None:
                type_ref_str = variable_elem.get("typeRef", "string")
                try:
                    type_ref = BuiltinType(type_ref_str)
                except ValueError:
                    type_ref = type_ref_str  # Custom type

            input_data_list.append(
                DMNInputData(
                    id=input_id,
                    name=input_name,
                    type_ref=type_ref,
                )
            )

        return input_data_list

    def _parse_bkms(
        self,
        root: ET.Element,
        ns: dict[str, str],
    ) -> list[DMNBusinessKnowledgeModel]:
        """Parse BusinessKnowledgeModel elements."""
        bkms = []
        bkm_tag = self._get_ns_tag("businessKnowledgeModel", ns)

        for elem in root.findall(f".//{bkm_tag}"):
            bkm_id = elem.get("id", "")
            bkm_name = elem.get("name", "")

            # Parse encapsulated logic (function definition)
            encapsulated_logic = ""
            function_tag = self._get_ns_tag("functionDefinition", ns)
            function_elem = elem.find(f".//{function_tag}")
            if function_elem is not None:
                expression_tag = self._get_ns_tag("expression", ns)
                expression_elem = function_elem.find(f".//{expression_tag}")
                if expression_elem is not None and expression_elem.text:
                    encapsulated_logic = expression_elem.text.strip()

            # Parse parameters
            parameters = []
            formal_parameter_tag = self._get_ns_tag("formalParameter", ns)
            for param_elem in function_elem.findall(f".//{formal_parameter_tag}") if function_elem is not None else []:
                param_name = param_elem.get("name", "")
                param_type = param_elem.get("typeRef", "Any")
                parameters.append({"name": param_name, "type": param_type})

            bkms.append(
                DMNBusinessKnowledgeModel(
                    id=bkm_id,
                    name=bkm_name,
                    encapsulated_logic=encapsulated_logic,
                    parameters=parameters,
                )
            )

        return bkms

    def _parse_decisions(
        self,
        root: ET.Element,
        ns: dict[str, str],
    ) -> list[DMNDecision]:
        """Parse Decision elements."""
        decisions = []
        decision_tag = self._get_ns_tag("decision", ns)

        for elem in root.findall(f".//{decision_tag}"):
            decision_id = elem.get("id", "")
            decision_name = elem.get("name", "")

            # Parse question and allowed answers
            question = elem.get("question")
            allowed_answers = None

            # Parse output type
            output_type = BuiltinType.STRING
            variable_tag = self._get_ns_tag("variable", ns)
            variable_elem = elem.find(f".//{variable_tag}")
            if variable_elem is not None:
                type_ref_str = variable_elem.get("typeRef", "string")
                try:
                    output_type = BuiltinType(type_ref_str)
                except ValueError:
                    output_type = type_ref_str

            # Parse information requirements
            information_requirements = []
            ir_tag = self._get_ns_tag("informationRequirement", ns)
            for ir_elem in elem.findall(f".//{ir_tag}"):
                required_input_tag = self._get_ns_tag("requiredInput", ns)
                required_input_elem = ir_elem.find(f".//{required_input_tag}")
                if required_input_elem is not None:
                    href = required_input_elem.get("href", "")
                    if href.startswith("#"):
                        information_requirements.append(href[1:])  # Remove # prefix

            # Parse knowledge requirements
            knowledge_requirements = []
            kr_tag = self._get_ns_tag("knowledgeRequirement", ns)
            for kr_elem in elem.findall(f".//{kr_tag}"):
                required_knowledge_tag = self._get_ns_tag("requiredKnowledge", ns)
                required_knowledge_elem = kr_elem.find(f".//{required_knowledge_tag}")
                if required_knowledge_elem is not None:
                    href = required_knowledge_elem.get("href", "")
                    if href.startswith("#"):
                        knowledge_requirements.append(href[1:])

            # Parse decision logic (decision table)
            decision_logic = None
            decision_table_tag = self._get_ns_tag("decisionTable", ns)
            dt_elem = elem.find(f".//{decision_table_tag}")
            if dt_elem is not None:
                decision_logic = self._parse_decision_table(dt_elem, ns)

            decisions.append(
                DMNDecision(
                    id=decision_id,
                    name=decision_name,
                    question=question,
                    allowed_answers=allowed_answers,
                    decision_logic=decision_logic,
                    information_requirements=information_requirements,
                    knowledge_requirements=knowledge_requirements,
                    output_type=output_type,
                )
            )

        return decisions

    def _parse_decision_table(
        self,
        dt_elem: ET.Element,
        ns: dict[str, str],
    ) -> DMNDecisionTable:
        """Parse a DecisionTable element."""
        dt_id = dt_elem.get("id", "")
        dt_name = dt_elem.get("label") or dt_elem.get("name", "")
        hit_policy_str = dt_elem.get("hitPolicy", "U")
        aggregation = dt_elem.get("aggregation")

        try:
            hit_policy = HitPolicy(hit_policy_str)
        except ValueError:
            hit_policy = HitPolicy.UNIQUE
            logger.warning(f"Unknown hit policy: {hit_policy_str}, defaulting to UNIQUE")

        # Parse input clauses
        input_clauses = []
        input_tag = self._get_ns_tag("input", ns)
        for input_elem in dt_elem.findall(f".//{input_tag}"):
            input_id = input_elem.get("id", "")
            input_label = input_elem.get("label", "")

            # Get input expression
            input_expression_tag = self._get_ns_tag("inputExpression", ns)
            input_expr_elem = input_elem.find(f".//{input_expression_tag}")
            input_expression = ""
            input_name = input_label
            input_type = BuiltinType.STRING

            if input_expr_elem is not None:
                type_ref = input_expr_elem.get("typeRef", "string")
                try:
                    input_type = BuiltinType(type_ref)
                except ValueError:
                    input_type = type_ref

                text_elem = input_expr_elem.find(f".//{self._get_ns_tag('text', ns)}")
                if text_elem is not None and text_elem.text:
                    input_expression = text_elem.text.strip()
                    input_name = input_expression

            # Parse input values
            input_values = None
            input_values_tag = self._get_ns_tag("inputValues", ns)
            input_values_elem = input_elem.find(f".//{input_values_tag}")
            if input_values_elem is not None:
                input_values = [v.text for v in input_values_elem.findall(f".//{self._get_ns_tag('text', ns)}") if v.text]

            input_clauses.append(
                DMNInputClause(
                    id=input_id,
                    label=input_label,
                    name=input_name,
                    type_ref=input_type,
                    input_expression=input_expression,
                    input_values=input_values,
                )
            )

        # Parse output clauses
        output_clauses = []
        output_tag = self._get_ns_tag("output", ns)
        for output_elem in dt_elem.findall(f".//{output_tag}"):
            output_id = output_elem.get("id", "")
            output_label = output_elem.get("label", "")
            output_name = output_elem.get("name", output_label)

            output_type = BuiltinType.STRING
            type_ref = output_elem.get("typeRef", "string")
            try:
                output_type = BuiltinType(type_ref)
            except ValueError:
                output_type = type_ref

            # Parse output values
            output_values = None
            output_values_tag = self._get_ns_tag("outputValues", ns)
            output_values_elem = output_elem.find(f".//{output_values_tag}")
            if output_values_elem is not None:
                output_values = [v.text for v in output_values_elem.findall(f".//{self._get_ns_tag('text', ns)}") if v.text]

            default_output = output_elem.get("defaultOutput")

            output_clauses.append(
                DMNOutputClause(
                    id=output_id,
                    label=output_label,
                    name=output_name,
                    type_ref=output_type,
                    output_values=output_values,
                    default_output=default_output,
                )
            )

        # Parse rules
        rules = []
        rule_tag = self._get_ns_tag("rule", ns)
        for rule_elem in dt_elem.findall(f".//{rule_tag}"):
            rule_id = rule_elem.get("id", "")

            # Parse input entries
            input_entries = []
            input_entry_tag = self._get_ns_tag("inputEntry", ns)
            for entry_elem in rule_elem.findall(f".//{input_entry_tag}"):
                text_elem = entry_elem.find(f".//{self._get_ns_tag('text', ns)}")
                entry_text = text_elem.text.strip() if text_elem is not None and text_elem.text else "-"
                input_entries.append(entry_text)

            # Parse output entries
            output_entries = []
            output_entry_tag = self._get_ns_tag("outputEntry", ns)
            for entry_elem in rule_elem.findall(f".//{output_entry_tag}"):
                text_elem = entry_elem.find(f".//{self._get_ns_tag('text', ns)}")
                entry_text = text_elem.text.strip() if text_elem is not None and text_elem.text else ""
                output_entries.append(entry_text)

            # Parse description
            description = None
            description_elem = rule_elem.find(f".//{self._get_ns_tag('description', ns)}")
            if description_elem is not None and description_elem.text:
                description = description_elem.text.strip()

            rules.append(
                DMNRule(
                    id=rule_id,
                    description=description,
                    input_entries=input_entries,
                    output_entries=output_entries,
                )
            )

        return DMNDecisionTable(
            id=dt_id,
            name=dt_name,
            hit_policy=hit_policy,
            aggregation=aggregation,
            input_clauses=input_clauses,
            output_clauses=output_clauses,
            rules=rules,
        )








