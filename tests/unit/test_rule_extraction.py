"""
Unit tests for rule extraction.
"""

import pytest


class TestRuleSchemas:
    """Tests for rule Pydantic schemas."""

    def test_data_type_enum(self) -> None:
        """Test DataType enum values."""
        from models.rule import DataType

        assert DataType.STRING.value == "string"
        assert DataType.NUMBER.value == "number"
        assert DataType.BOOLEAN.value == "boolean"
        assert DataType.DATE.value == "date"

    def test_condition_operator_enum(self) -> None:
        """Test ConditionOperator enum values."""
        from models.rule import ConditionOperator

        assert ConditionOperator.EQUALS.value == "equals"
        assert ConditionOperator.GREATER_THAN.value == "greater_than"
        assert ConditionOperator.CONTAINS.value == "contains"
        assert ConditionOperator.BETWEEN.value == "between"

    def test_rule_input_creation(self) -> None:
        """Test creating a RuleInput."""
        from models.rule import RuleInput, DataType

        inp = RuleInput(
            name="customerAge",
            description="Age of the customer",
            data_type=DataType.NUMBER,
            required=True,
            constraints={"min": 0, "max": 150},
        )
        assert inp.name == "customerAge"
        assert inp.data_type == DataType.NUMBER
        assert inp.constraints["min"] == 0

    def test_rule_output_creation(self) -> None:
        """Test creating a RuleOutput."""
        from models.rule import RuleOutput, DataType

        out = RuleOutput(
            name="eligibility",
            description="Customer eligibility status",
            data_type=DataType.BOOLEAN,
            possible_values=[True, False],
        )
        assert out.name == "eligibility"
        assert out.data_type == DataType.BOOLEAN
        assert len(out.possible_values) == 2

    def test_condition_creation(self) -> None:
        """Test creating a Condition."""
        from models.rule import Condition, ConditionOperator

        cond = Condition(
            variable="age",
            operator=ConditionOperator.GREATER_THAN_OR_EQUAL,
            value=18,
        )
        assert cond.variable == "age"
        assert cond.operator == ConditionOperator.GREATER_THAN_OR_EQUAL
        assert cond.value == 18

    def test_calculation_creation(self) -> None:
        """Test creating a Calculation."""
        from models.rule import Calculation

        calc = Calculation(
            output_variable="discount",
            expression="basePrice * discountRate",
            description="Calculate final discount",
        )
        assert calc.output_variable == "discount"
        assert "basePrice" in calc.expression

    def test_extracted_rule_base(self) -> None:
        """Test creating an ExtractedRuleBase."""
        from models.rule import (
            ExtractedRuleBase,
            RuleInput,
            RuleOutput,
            DataType,
        )

        rule = ExtractedRuleBase(
            name="Age Eligibility Rule",
            description="Determines if customer is eligible based on age",
            inputs=[
                RuleInput(
                    name="age",
                    data_type=DataType.NUMBER,
                )
            ],
            outputs=[
                RuleOutput(
                    name="isEligible",
                    data_type=DataType.BOOLEAN,
                )
            ],
            confidence_score=0.95,
        )
        assert rule.name == "Age Eligibility Rule"
        assert len(rule.inputs) == 1
        assert len(rule.outputs) == 1
        assert rule.confidence_score == 0.95


class TestSourceAnchorSchema:
    """Tests for SourceAnchorSchema."""

    def test_anchor_creation(self) -> None:
        """Test creating a source anchor."""
        from models.rule import SourceAnchorSchema

        anchor = SourceAnchorSchema(
            document_id="doc-123",
            chunk_ids=["chunk-1", "chunk-2"],
            pages=[1, 2],
            confidence=0.9,
        )
        assert anchor.document_id == "doc-123"
        assert len(anchor.chunk_ids) == 2
        assert len(anchor.pages) == 2

    def test_anchor_defaults(self) -> None:
        """Test source anchor default values."""
        from models.rule import SourceAnchorSchema

        anchor = SourceAnchorSchema()
        assert anchor.document_id is None
        assert anchor.chunk_ids == []
        assert anchor.pages == []
        assert anchor.confidence == 1.0


class TestExtractionPrompts:
    """Tests for extraction prompts."""

    def test_format_extraction_prompt(self) -> None:
        """Test formatting extraction prompt."""
        from services.extraction.prompts import ExtractionPrompts

        prompt = ExtractionPrompts.format_extraction_prompt("Sample policy text")
        assert "Sample policy text" in prompt
        assert "rules" in prompt.lower()

    def test_format_table_prompt(self) -> None:
        """Test formatting table extraction prompt."""
        from services.extraction.prompts import ExtractionPrompts

        prompt = ExtractionPrompts.format_table_prompt(
            "Header1 | Header2\nVal1 | Val2",
            context="Rate table",
        )
        assert "Header1" in prompt
        assert "Rate table" in prompt

    def test_format_validation_prompt(self) -> None:
        """Test formatting validation prompt."""
        from services.extraction.prompts import ExtractionPrompts

        prompt = ExtractionPrompts.format_validation_prompt(
            rule_json='{"name": "Test"}',
            source_text="Original text",
        )
        assert '{"name": "Test"}' in prompt
        assert "Original text" in prompt


class TestSimpleRuleExtractor:
    """Tests for SimpleRuleExtractor."""

    def test_extractor_initialization(self) -> None:
        """Test extractor initialization."""
        from services.extraction.simple_extractor import SimpleRuleExtractor
        from services.llm.vllm_client import VLLMProvider

        provider = VLLMProvider()
        extractor = SimpleRuleExtractor(
            llm_provider=provider,
            max_tokens=2048,
            temperature=0.2,
        )
        assert extractor.max_tokens == 2048
        assert extractor.temperature == 0.2

    def test_token_counter(self) -> None:
        """Test token counting functionality."""
        from services.extraction.simple_extractor import SimpleRuleExtractor
        from services.llm.vllm_client import VLLMProvider

        provider = VLLMProvider()
        extractor = SimpleRuleExtractor(provider)
        
        assert extractor.total_tokens_used == 0
        extractor.reset_token_count()
        assert extractor.total_tokens_used == 0

    def test_parse_empty_response(self) -> None:
        """Test parsing empty LLM response."""
        from services.extraction.simple_extractor import SimpleRuleExtractor
        from services.llm.vllm_client import VLLMProvider

        provider = VLLMProvider()
        extractor = SimpleRuleExtractor(provider)
        
        # Empty response should return empty list
        rules = extractor._parse_extraction_response("{}")
        assert rules == []

    def test_parse_valid_response(self) -> None:
        """Test parsing valid LLM response."""
        from services.extraction.simple_extractor import SimpleRuleExtractor
        from services.llm.vllm_client import VLLMProvider

        provider = VLLMProvider()
        extractor = SimpleRuleExtractor(provider)
        
        response = '''
        {
            "rules": [
                {
                    "name": "Test Rule",
                    "description": "A test rule",
                    "inputs": [
                        {
                            "name": "testInput",
                            "data_type": "string",
                            "required": true
                        }
                    ],
                    "outputs": [
                        {
                            "name": "testOutput",
                            "data_type": "boolean"
                        }
                    ],
                    "confidence_score": 0.9
                }
            ]
        }
        '''
        
        rules = extractor._parse_extraction_response(response)
        assert len(rules) == 1
        assert rules[0].name == "Test Rule"
        assert len(rules[0].inputs) == 1
        assert len(rules[0].outputs) == 1

    def test_parse_response_with_markdown(self) -> None:
        """Test parsing response wrapped in markdown."""
        from services.extraction.simple_extractor import SimpleRuleExtractor
        from services.llm.vllm_client import VLLMProvider

        provider = VLLMProvider()
        extractor = SimpleRuleExtractor(provider)
        
        response = '''```json
        {
            "rules": [
                {
                    "name": "Markdown Rule",
                    "inputs": [],
                    "outputs": []
                }
            ]
        }
        ```'''
        
        rules = extractor._parse_extraction_response(response)
        assert len(rules) == 1
        assert rules[0].name == "Markdown Rule"


class TestExtractionSchemas:
    """Tests for extraction request/response schemas."""

    def test_extraction_request(self) -> None:
        """Test ExtractionRequest schema."""
        import uuid
        from models.rule import ExtractionRequest

        request = ExtractionRequest(
            document_id=uuid.uuid4(),
            chunk_ids=["chunk-1"],
        )
        assert request.document_id is not None
        assert len(request.chunk_ids) == 1

    def test_extraction_response(self) -> None:
        """Test ExtractionResponse schema."""
        import uuid
        from models.rule import ExtractionResponse

        response = ExtractionResponse(
            document_id=uuid.uuid4(),
            rules=[],
            total_rules=0,
            extraction_time_ms=100.5,
            llm_tokens_used=500,
        )
        assert response.total_rules == 0
        assert response.extraction_time_ms == 100.5
        assert response.llm_tokens_used == 500

