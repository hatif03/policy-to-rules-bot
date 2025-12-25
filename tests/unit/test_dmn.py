"""
Unit tests for DMN generation services.
"""

import pytest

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
from models.rule import (
    Condition,
    ConditionOperator,
    DataType,
    ExtractedRuleBase,
    RuleInput,
    RuleOutput,
    SourceAnchorSchema,
)
from services.generation.dmn.feel import FEELGenerator
from services.generation.dmn.generator import DMNGenerator
from services.generation.dmn.validator import DMNValidator


class TestFEELGenerator:
    """Tests for FEEL expression generation."""

    @pytest.fixture
    def generator(self) -> FEELGenerator:
        """Create a FEEL generator."""
        return FEELGenerator()

    def test_simple_equality_condition(self, generator: FEELGenerator) -> None:
        """Test generating equality condition."""
        condition = Condition(
            variable="status",
            operator=ConditionOperator.EQUALS,
            value="active",
        )

        result = generator.condition_to_feel(condition)

        assert result.expression == 'status = "active"'
        assert "status" in result.variables_used

    def test_numeric_comparison(self, generator: FEELGenerator) -> None:
        """Test generating numeric comparison."""
        condition = Condition(
            variable="age",
            operator=ConditionOperator.GREATER_THAN_OR_EQUAL,
            value=18,
        )

        result = generator.condition_to_feel(condition)

        assert result.expression == "age >= 18"

    def test_between_condition(self, generator: FEELGenerator) -> None:
        """Test generating between condition."""
        condition = Condition(
            variable="score",
            operator=ConditionOperator.BETWEEN,
            value=0,
            value2=100,
        )

        result = generator.condition_to_feel(condition)

        assert "score >=" in result.expression
        assert "score <=" in result.expression

    def test_contains_condition(self, generator: FEELGenerator) -> None:
        """Test generating contains condition."""
        condition = Condition(
            variable="name",
            operator=ConditionOperator.CONTAINS,
            value="test",
        )

        result = generator.condition_to_feel(condition)

        assert "contains(" in result.expression

    def test_null_check(self, generator: FEELGenerator) -> None:
        """Test generating null check."""
        condition = Condition(
            variable="email",
            operator=ConditionOperator.IS_NOT_NULL,
            value=None,
        )

        result = generator.condition_to_feel(condition)

        assert "email != null" in result.expression

    def test_input_entry_any(self, generator: FEELGenerator) -> None:
        """Test generating 'any' input entry."""
        result = generator.generate_input_entry(None)
        assert result == "-"

    def test_input_entry_equality(self, generator: FEELGenerator) -> None:
        """Test generating equality input entry."""
        condition = Condition(
            variable="type",
            operator=ConditionOperator.EQUALS,
            value="premium",
        )

        result = generator.generate_input_entry(condition)

        assert result == '"premium"'

    def test_input_entry_range(self, generator: FEELGenerator) -> None:
        """Test generating range input entry."""
        condition = Condition(
            variable="amount",
            operator=ConditionOperator.BETWEEN,
            value=100,
            value2=500,
        )

        result = generator.generate_input_entry(condition)

        assert "[" in result and ".." in result

    def test_output_entry_string(self, generator: FEELGenerator) -> None:
        """Test generating string output entry."""
        result = generator.generate_output_entry("approved")
        assert result == '"approved"'

    def test_output_entry_number(self, generator: FEELGenerator) -> None:
        """Test generating number output entry."""
        result = generator.generate_output_entry(42)
        assert result == "42"

    def test_output_entry_boolean(self, generator: FEELGenerator) -> None:
        """Test generating boolean output entry."""
        result = generator.generate_output_entry(True)
        assert result == "true"

    def test_generate_context(self, generator: FEELGenerator) -> None:
        """Test generating FEEL context."""
        entries = {"name": "John", "age": 30}

        result = generator.generate_context(entries)

        assert "name:" in result
        assert '"John"' in result
        assert "age:" in result
        assert "30" in result

    def test_generate_list(self, generator: FEELGenerator) -> None:
        """Test generating FEEL list."""
        items = ["a", "b", "c"]

        result = generator.generate_list(items)

        assert result.startswith("[")
        assert result.endswith("]")
        assert '"a"' in result

    def test_validate_expression_valid(self, generator: FEELGenerator) -> None:
        """Test validating a valid FEEL expression."""
        expression = 'age >= 18 and status = "active"'

        is_valid, errors = generator.validate_expression(expression)

        assert is_valid
        assert len(errors) == 0

    def test_validate_expression_unbalanced_brackets(self, generator: FEELGenerator) -> None:
        """Test validating expression with unbalanced brackets."""
        expression = "sum([1, 2, 3"

        is_valid, errors = generator.validate_expression(expression)

        assert not is_valid
        assert len(errors) > 0

    def test_data_type_mapping(self, generator: FEELGenerator) -> None:
        """Test data type to FEEL type mapping."""
        assert generator.data_type_to_feel_type(DataType.STRING) == BuiltinType.STRING
        assert generator.data_type_to_feel_type(DataType.NUMBER) == BuiltinType.NUMBER
        assert generator.data_type_to_feel_type(DataType.BOOLEAN) == BuiltinType.BOOLEAN


class TestDMNGenerator:
    """Tests for DMN model generation."""

    @pytest.fixture
    def generator(self) -> DMNGenerator:
        """Create a DMN generator."""
        return DMNGenerator()

    @pytest.fixture
    def sample_rules(self) -> list[ExtractedRuleBase]:
        """Create sample rules."""
        return [
            ExtractedRuleBase(
                name="Age Eligibility",
                description="Check age for eligibility",
                inputs=[
                    RuleInput(name="age", description="Customer age", data_type=DataType.NUMBER),
                ],
                outputs=[
                    RuleOutput(
                        name="eligible",
                        description="Eligibility status",
                        data_type=DataType.BOOLEAN,
                        possible_values=["true", "false"],
                    ),
                ],
                conditions=[
                    Condition(
                        variable="age",
                        operator=ConditionOperator.GREATER_THAN_OR_EQUAL,
                        value=18,
                    ),
                ],
                source_anchor=SourceAnchorSchema(document_id="test"),
            ),
            ExtractedRuleBase(
                name="Premium Discount",
                description="Apply premium discount",
                inputs=[
                    RuleInput(name="customerType", description="Type", data_type=DataType.STRING),
                    RuleInput(name="amount", description="Amount", data_type=DataType.NUMBER),
                ],
                outputs=[
                    RuleOutput(
                        name="discount",
                        description="Discount percentage",
                        data_type=DataType.NUMBER,
                        possible_values=["0", "10", "20"],
                    ),
                ],
                conditions=[
                    Condition(
                        variable="customerType",
                        operator=ConditionOperator.EQUALS,
                        value="premium",
                    ),
                ],
                source_anchor=SourceAnchorSchema(document_id="test"),
            ),
        ]

    def test_generate_model(
        self,
        generator: DMNGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test generating a DMN model."""
        model = generator.generate_model(
            rules=sample_rules,
            model_name="Test Model",
        )

        assert model.name == "Test Model"
        assert len(model.input_data) > 0
        assert len(model.decisions) > 0

    def test_generate_model_with_custom_id(
        self,
        generator: DMNGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test generating model with custom ID."""
        model = generator.generate_model(
            rules=sample_rules,
            model_name="Test",
            model_id="_custom_id",
        )

        assert model.id == "_custom_id"

    def test_generate_model_groups_by_output(
        self,
        generator: DMNGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test that rules are grouped by output."""
        model = generator.generate_model(
            rules=sample_rules,
            model_name="Test",
        )

        # Should have separate decisions for 'eligible' and 'discount'
        decision_names = {d.name for d in model.decisions}
        assert "eligible" in decision_names or "discount" in decision_names

    def test_to_xml(
        self,
        generator: DMNGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test generating XML from model."""
        model = generator.generate_model(
            rules=sample_rules,
            model_name="Test Model",
        )

        xml = generator.to_xml(model)

        assert "<?xml" in xml
        assert "definitions" in xml
        assert "decision" in xml
        assert "decisionTable" in xml

    def test_to_xml_pretty_print(
        self,
        generator: DMNGenerator,
        sample_rules: list[ExtractedRuleBase],
    ) -> None:
        """Test pretty printing XML."""
        model = generator.generate_model(
            rules=sample_rules,
            model_name="Test",
        )

        xml = generator.to_xml(model, pretty_print=True)

        # Pretty printed XML should have indentation
        assert "  " in xml

    def test_empty_rules(self, generator: DMNGenerator) -> None:
        """Test handling empty rules."""
        model = generator.generate_model(
            rules=[],
            model_name="Empty Model",
        )

        assert model.name == "Empty Model"
        assert len(model.decisions) == 0


class TestDMNValidator:
    """Tests for DMN validation."""

    @pytest.fixture
    def validator(self) -> DMNValidator:
        """Create a DMN validator."""
        return DMNValidator()

    @pytest.fixture
    def valid_model(self) -> DMNModel:
        """Create a valid DMN model."""
        return DMNModel(
            id="_model_1",
            name="Test Model",
            input_data=[
                DMNInputData(
                    id="_input_age",
                    name="age",
                    type_ref=BuiltinType.NUMBER,
                ),
            ],
            decisions=[
                DMNDecision(
                    id="_decision_1",
                    name="Eligibility",
                    decision_logic=DMNDecisionTable(
                        id="_dt_1",
                        name="EligibilityTable",
                        hit_policy=HitPolicy.UNIQUE,
                        input_clauses=[
                            DMNInputClause(
                                id="_ic_1",
                                label="Age",
                                name="age",
                                type_ref=BuiltinType.NUMBER,
                                input_expression="age",
                            ),
                        ],
                        output_clauses=[
                            DMNOutputClause(
                                id="_oc_1",
                                label="Eligible",
                                name="eligible",
                                type_ref=BuiltinType.BOOLEAN,
                            ),
                        ],
                        rules=[
                            DMNRule(
                                id="_rule_1",
                                input_entries=[">= 18"],
                                output_entries=["true"],
                            ),
                        ],
                    ),
                    information_requirements=["_input_age"],
                ),
            ],
        )

    def test_validate_valid_model(
        self,
        validator: DMNValidator,
        valid_model: DMNModel,
    ) -> None:
        """Test validating a valid model."""
        result = validator.validate(valid_model)

        assert result.is_valid
        assert len(result.errors) == 0

    def test_validate_missing_id(self, validator: DMNValidator) -> None:
        """Test validating model without ID."""
        model = DMNModel(
            id="",
            name="Test",
        )

        result = validator.validate(model)

        assert not result.is_valid
        assert any(e.error_type == "missing_id" for e in result.errors)

    def test_validate_empty_model(self, validator: DMNValidator) -> None:
        """Test validating empty model."""
        model = DMNModel(
            id="_model",
            name="Empty",
        )

        result = validator.validate(model)

        assert not result.is_valid
        assert any(e.error_type == "empty_model" for e in result.errors)

    def test_validate_decision_table_no_outputs(
        self,
        validator: DMNValidator,
    ) -> None:
        """Test validating decision table without outputs."""
        model = DMNModel(
            id="_model",
            name="Test",
            decisions=[
                DMNDecision(
                    id="_dec_1",
                    name="Test Decision",
                    decision_logic=DMNDecisionTable(
                        id="_dt_1",
                        name="Table",
                        hit_policy=HitPolicy.UNIQUE,
                        input_clauses=[
                            DMNInputClause(
                                id="_ic_1",
                                label="Input",
                                name="input",
                                input_expression="input",
                            ),
                        ],
                        output_clauses=[],  # No outputs
                        rules=[],
                    ),
                ),
            ],
        )

        result = validator.validate(model)

        assert not result.is_valid
        assert any(e.error_type == "no_outputs" for e in result.errors)

    def test_validate_rule_entry_count_mismatch(
        self,
        validator: DMNValidator,
    ) -> None:
        """Test validating rule with wrong entry count."""
        model = DMNModel(
            id="_model",
            name="Test",
            decisions=[
                DMNDecision(
                    id="_dec_1",
                    name="Test",
                    decision_logic=DMNDecisionTable(
                        id="_dt_1",
                        name="Table",
                        hit_policy=HitPolicy.UNIQUE,
                        input_clauses=[
                            DMNInputClause(
                                id="_ic_1", label="A", name="a", input_expression="a"
                            ),
                            DMNInputClause(
                                id="_ic_2", label="B", name="b", input_expression="b"
                            ),
                        ],
                        output_clauses=[
                            DMNOutputClause(id="_oc_1", label="Out", name="out"),
                        ],
                        rules=[
                            DMNRule(
                                id="_rule_1",
                                input_entries=["1"],  # Only 1, should be 2
                                output_entries=["result"],
                            ),
                        ],
                    ),
                ),
            ],
        )

        result = validator.validate(model)

        assert not result.is_valid
        assert any(e.error_type == "input_count_mismatch" for e in result.errors)

    def test_validate_xml_valid(self, validator: DMNValidator) -> None:
        """Test validating valid DMN XML."""
        xml = """<?xml version="1.0"?>
        <definitions xmlns="https://www.omg.org/spec/DMN/20191111/MODEL/"
                     id="_model" name="Test">
            <decision id="_dec" name="Test Decision">
            </decision>
        </definitions>
        """

        result = validator.validate_xml(xml)

        assert result.is_valid

    def test_validate_xml_invalid(self, validator: DMNValidator) -> None:
        """Test validating invalid XML."""
        xml = "<not-closed"

        result = validator.validate_xml(xml)

        assert not result.is_valid
        assert any(e.error_type == "xml_parse_error" for e in result.errors)

