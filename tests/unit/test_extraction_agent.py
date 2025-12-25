"""
Unit tests for the LangGraph extraction agent.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from models.rule import DataType, ExtractedRuleBase, RuleInput, RuleOutput, SourceAnchorSchema
from services.document.chunker import ChunkAnchor, DocumentChunk
from services.extraction.agent import ExtractionAgent
from services.extraction.state import AmbiguityItem, ExtractionState
from services.extraction.tools import (
    extract_input_variable,
    extract_output_variable,
    flag_ambiguity,
    validate_data_type,
)


class TestExtractionState:
    """Tests for ExtractionState."""

    def test_state_initialization(self) -> None:
        """Test state is initialized correctly."""
        state = ExtractionState(document_id="test-doc")
        assert state.document_id == "test-doc"
        assert state.status == "pending"
        assert state.chunks == []
        assert state.extracted_rules == []
        assert state.ambiguities == []

    def test_add_rule(self) -> None:
        """Test adding a rule to state."""
        state = ExtractionState(document_id="test-doc")
        rule = ExtractedRuleBase(
            name="Test Rule",
            description="A test rule",
            inputs=[
                RuleInput(name="input1", description="Test", data_type=DataType.STRING)
            ],
            outputs=[
                RuleOutput(name="output1", description="Test", data_type=DataType.BOOLEAN)
            ],
            condition="input1 is not empty",
            source_anchor=SourceAnchorSchema(document_id="test"),
        )
        state.add_rule(rule)
        assert len(state.extracted_rules) == 1
        assert state.extracted_rules[0].name == "Test Rule"

    def test_add_ambiguity(self) -> None:
        """Test adding an ambiguity to state."""
        state = ExtractionState(document_id="test-doc")
        ambiguity = AmbiguityItem(
            ambiguity_type="missing_threshold",
            title="Test Ambiguity",
            description="A test ambiguity",
            affected_text="some text",
            suggested_question="What is the threshold?",
            input_type="numeric",
        )
        state.add_ambiguity(ambiguity)
        assert len(state.ambiguities) == 1
        assert state.ambiguities[0].title == "Test Ambiguity"

    def test_get_current_chunk(self) -> None:
        """Test getting current chunk."""
        anchor = ChunkAnchor(chunk_id="chunk-1")
        chunk = DocumentChunk(content="Test content", chunk_type="paragraph", anchor=anchor, chunk_index=0)
        state = ExtractionState(document_id="test-doc", chunks=[chunk])

        current = state.get_current_chunk()
        assert current is not None
        assert current.content == "Test content"

    def test_advance_to_next_chunk(self) -> None:
        """Test advancing to next chunk."""
        anchor1 = ChunkAnchor(chunk_id="chunk-1")
        anchor2 = ChunkAnchor(chunk_id="chunk-2")
        chunks = [
            DocumentChunk(content="Chunk 1", chunk_type="paragraph", anchor=anchor1, chunk_index=0),
            DocumentChunk(content="Chunk 2", chunk_type="paragraph", anchor=anchor2, chunk_index=1),
        ]
        state = ExtractionState(document_id="test-doc", chunks=chunks)

        assert state.current_chunk_index == 0
        has_more = state.advance_to_next_chunk()
        assert has_more is True
        assert state.current_chunk_index == 1

        has_more = state.advance_to_next_chunk()
        assert has_more is False

    def test_to_dict(self) -> None:
        """Test state serialization."""
        state = ExtractionState(document_id="test-doc", status="extracting")
        data = state.to_dict()

        assert data["document_id"] == "test-doc"
        assert data["status"] == "extracting"
        assert "chunks_processed" in data
        assert "total_chunks" in data


class TestExtractionTools:
    """Tests for extraction tools."""

    def test_extract_input_variable(self) -> None:
        """Test extracting an input variable."""
        result = extract_input_variable.invoke({
            "name": "customerAge",
            "description": "Customer age in years",
            "data_type": "number",
            "required": True,
            "constraints": {"min": 0, "max": 150},
        })

        assert result["name"] == "customerAge"
        assert result["data_type"] == "number"
        assert result["required"] is True

    def test_extract_output_variable(self) -> None:
        """Test extracting an output variable."""
        result = extract_output_variable.invoke({
            "name": "eligibility",
            "description": "Customer eligibility status",
            "data_type": "string",
            "possible_values": ["eligible", "not_eligible", "pending"],
        })

        assert result["name"] == "eligibility"
        assert result["data_type"] == "string"
        assert len(result["possible_values"]) == 3

    def test_flag_ambiguity(self) -> None:
        """Test flagging an ambiguity."""
        result = flag_ambiguity.invoke({
            "ambiguity_type": "vague_quantifier",
            "title": "Unclear threshold",
            "description": "The policy uses 'approximately' without specific value",
            "affected_text": "approximately 30 days",
            "suggested_question": "What is the exact number of days?",
            "input_type": "numeric",
        })

        assert result["ambiguity_type"] == "vague_quantifier"
        assert result["title"] == "Unclear threshold"

    def test_validate_data_type_number(self) -> None:
        """Test validating a number."""
        result = validate_data_type.invoke({"value": "42", "expected_type": "number"})
        assert result["is_valid"] is True

        result = validate_data_type.invoke({"value": "abc", "expected_type": "number"})
        assert result["is_valid"] is False

    def test_validate_data_type_boolean(self) -> None:
        """Test validating a boolean."""
        result = validate_data_type.invoke({"value": "true", "expected_type": "boolean"})
        assert result["is_valid"] is True

        result = validate_data_type.invoke({"value": "maybe", "expected_type": "boolean"})
        assert result["is_valid"] is False


class TestExtractionAgent:
    """Tests for ExtractionAgent."""

    @pytest.fixture
    def mock_llm_provider(self) -> MagicMock:
        """Create a mock LLM provider."""
        mock = MagicMock()
        mock.complete = AsyncMock(
            return_value=MagicMock(
                content="""[
                    {
                        "name": "Age Eligibility Rule",
                        "description": "Check if customer is eligible based on age",
                        "inputs": [
                            {"name": "customerAge", "description": "Age in years", "data_type": "number", "required": true}
                        ],
                        "outputs": [
                            {"name": "eligible", "description": "Eligibility status", "data_type": "boolean"}
                        ],
                        "condition": "customerAge >= 18",
                        "confidence_score": 0.9
                    }
                ]""",
                usage={"total_tokens": 100},
            )
        )
        return mock

    @pytest.fixture
    def sample_chunks(self) -> list[DocumentChunk]:
        """Create sample document chunks."""
        return [
            DocumentChunk(
                content="Customers must be at least 18 years old to be eligible.",
                chunk_type="paragraph",
                anchor=ChunkAnchor(chunk_id="chunk-1", page_start=1),
                chunk_index=0,
            ),
            DocumentChunk(
                content="Premium customers receive a 10% discount.",
                chunk_type="paragraph",
                anchor=ChunkAnchor(chunk_id="chunk-2", page_start=1),
                chunk_index=1,
            ),
        ]

    @pytest.mark.asyncio
    async def test_agent_initialization(self, mock_llm_provider: MagicMock) -> None:
        """Test agent is initialized correctly."""
        agent = ExtractionAgent(mock_llm_provider)
        assert agent.llm == mock_llm_provider
        assert agent._graph is not None

    @pytest.mark.asyncio
    async def test_agent_extract_empty_chunks(self, mock_llm_provider: MagicMock) -> None:
        """Test agent handles empty chunks."""
        agent = ExtractionAgent(mock_llm_provider)
        state = await agent.extract(
            document_id="test-doc",
            chunks=[],
            confidence_threshold=0.5,
        )

        assert state.status == "completed"
        assert len(state.extracted_rules) == 0

    @pytest.mark.asyncio
    async def test_ambiguity_detection_missing_threshold(self) -> None:
        """Test detection of missing threshold ambiguity."""
        mock_llm = MagicMock()
        agent = ExtractionAgent(mock_llm)

        rule = ExtractedRuleBase(
            name="Test Rule",
            description="Test",
            inputs=[
                RuleInput(
                    name="amount",
                    description="Transaction amount",
                    data_type=DataType.NUMBER,
                    # No constraints - should trigger ambiguity
                )
            ],
            outputs=[
                RuleOutput(name="result", description="Result", data_type=DataType.STRING)
            ],
            condition="amount > 0",
            source_anchor=SourceAnchorSchema(document_id="test"),
        )

        ambiguities = await agent._analyze_rule_for_ambiguities(rule)
        assert len(ambiguities) > 0
        assert any(a.ambiguity_type == "missing_threshold" for a in ambiguities)

    @pytest.mark.asyncio
    async def test_ambiguity_detection_vague_description(self) -> None:
        """Test detection of vague description ambiguity."""
        mock_llm = MagicMock()
        agent = ExtractionAgent(mock_llm)

        rule = ExtractedRuleBase(
            name="Test Rule",
            description="Test",
            inputs=[
                RuleInput(name="input", description="Input", data_type=DataType.STRING)
            ],
            outputs=[
                RuleOutput(
                    name="result",
                    description="Returns various results etc",  # Vague
                    data_type=DataType.STRING,
                )
            ],
            condition="input exists",
            source_anchor=SourceAnchorSchema(document_id="test"),
        )

        ambiguities = await agent._analyze_rule_for_ambiguities(rule)
        assert len(ambiguities) > 0
        assert any(a.ambiguity_type == "vague_quantifier" for a in ambiguities)


class TestAmbiguityItem:
    """Tests for AmbiguityItem model."""

    def test_ambiguity_item_creation(self) -> None:
        """Test creating an ambiguity item."""
        item = AmbiguityItem(
            ambiguity_type="undefined_variable",
            title="Undefined customer type",
            description="Customer type is referenced but not defined",
            affected_text="premium customer",
            suggested_question="What defines a premium customer?",
            input_type="enum",
        )

        assert item.ambiguity_type == "undefined_variable"
        assert item.confidence_score == 0.8  # Default value

    def test_ambiguity_item_with_source_anchor(self) -> None:
        """Test ambiguity with source anchor."""
        anchor = SourceAnchorSchema(
            document_id="doc-1",
            chunk_ids=["chunk-1"],
            pages=[5],
        )
        item = AmbiguityItem(
            ambiguity_type="conflicting_statements",
            title="Conflicting rules",
            description="Two rules contradict each other",
            affected_text="...",
            suggested_question="Which rule takes precedence?",
            input_type="boolean",
            source_anchor=anchor,
        )

        assert item.source_anchor is not None
        assert item.source_anchor.document_id == "doc-1"

