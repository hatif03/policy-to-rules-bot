"""
Comprehensive tests for each individual component of the extraction pipeline.

This test suite systematically tests each part of the processing pipeline
to identify where problems occur.
"""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from typing import Any

from models.rule import (
    Condition,
    ConditionOperator,
    DataType,
    ExtractedRuleBase,
    RuleInput,
    RuleOutput,
    SourceAnchorSchema,
)
from services.document.chunker import ChunkAnchor, DocumentChunk
from services.extraction.agent import ExtractionAgent
from services.extraction.simple_extractor import SimpleRuleExtractor
from services.extraction.state import AgentState, AmbiguityItem, ExtractionState
from services.llm.provider import LLMMessage, LLMProvider, LLMResponse


class MockLLMProvider(LLMProvider):
    """Mock LLM provider for testing."""

    def __init__(self, response_content: str = "", total_tokens: int = 100) -> None:
        self._response_content = response_content
        self._total_tokens = total_tokens
        self._model_name = "test-model"
        self._call_count = 0
        self._last_messages: list[LLMMessage] = []

    @property
    def model_name(self) -> str:
        return self._model_name

    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """Mock LLM completion."""
        self._call_count += 1
        self._last_messages = messages
        return LLMResponse(
            content=self._response_content,
            model=self._model_name,
            usage={
                "prompt_tokens": self._total_tokens // 2,
                "completion_tokens": self._total_tokens // 2,
                "total_tokens": self._total_tokens,
            },
        )

    async def stream(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> Any:
        """Mock streaming (not used in extraction)."""
        async def _stream():
            yield self._response_content
        return _stream()

    async def is_available(self) -> bool:
        return True


def create_sample_rule_json() -> str:
    """Create a sample rule JSON response."""
    return json.dumps({
        "rules": [
            {
                "name": "Age Eligibility Rule",
                "description": "Check if customer is eligible based on age",
                "inputs": [
                    {
                        "name": "customerAge",
                        "description": "Customer age in years",
                        "data_type": "number",
                        "required": True,
                        "constraints": {"min": 0, "max": 150},
                        "source_text": "Customer age must be between 0 and 150 years",
                    }
                ],
                "outputs": [
                    {
                        "name": "eligible",
                        "description": "Eligibility status",
                        "data_type": "boolean",
                        "source_text": "Customer is eligible",
                    }
                ],
                "conditions": [
                    {
                        "variable": "customerAge",
                        "operator": "greater_than_or_equal",
                        "value": 18,
                    }
                ],
                "confidence_score": 0.9,
            }
        ]
    })


def create_sample_chunk(content: str = "Test content", chunk_id: str = "chunk-1") -> DocumentChunk:
    """Create a sample document chunk."""
    anchor = ChunkAnchor(
        chunk_id=chunk_id,
        document_id="test-doc",
        page_start=1,
        page_end=1,
    )
    return DocumentChunk(
        content=content,
        anchor=anchor,
        chunk_index=0,
        chunk_type="paragraph",
    )


class TestParseNode:
    """Test the parse node component."""

    @pytest.mark.asyncio
    async def test_parse_node_basic(self) -> None:
        """Test parse node with basic chunks."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        chunks = [
            create_sample_chunk("First chunk content", "chunk-1"),
            create_sample_chunk("Second chunk content", "chunk-2"),
            create_sample_chunk("Third chunk content", "chunk-3"),
        ]

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": chunks,
            "current_chunk_index": 0,
            "extracted_rules": [],
            "ambiguities": [],
            "status": "pending",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
        }

        result = await agent._parse_node(state)

        assert result["status"] == "parsing"
        assert "context_summary" in result
        assert "parsed_content" in result
        assert result["parsed_content"]["total_chunks"] == 3
        assert len(result["context_summary"]) > 0

    @pytest.mark.asyncio
    async def test_parse_node_empty_chunks(self) -> None:
        """Test parse node with no chunks."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [],
            "current_chunk_index": 0,
            "extracted_rules": [],
            "ambiguities": [],
            "status": "pending",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
        }

        result = await agent._parse_node(state)

        assert result["status"] == "parsing"
        assert result["parsed_content"]["total_chunks"] == 0
        assert result["context_summary"] == ""

    @pytest.mark.asyncio
    async def test_parse_node_many_chunks(self) -> None:
        """Test parse node with many chunks (only first 5 used for summary)."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        chunks = [create_sample_chunk(f"Chunk {i} content", f"chunk-{i}") for i in range(10)]

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": chunks,
            "current_chunk_index": 0,
            "extracted_rules": [],
            "ambiguities": [],
            "status": "pending",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
        }

        result = await agent._parse_node(state)

        assert result["parsed_content"]["total_chunks"] == 10
        # Should only include first 5 chunks in summary
        assert result["context_summary"].count("Section") == 5


class TestSimpleRuleExtractor:
    """Test the SimpleRuleExtractor component."""

    @pytest.mark.asyncio
    async def test_extract_from_text_success(self) -> None:
        """Test successful rule extraction from text."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        extractor = SimpleRuleExtractor(mock_llm)

        source_anchor = SourceAnchorSchema(
            document_id="test-doc",
            chunk_ids=["chunk-1"],
            pages=[1],
        )

        rules = await extractor.extract_from_text(
            "Customers must be at least 18 years old to be eligible.",
            source_anchor,
        )

        assert len(rules) == 1
        assert rules[0].name == "Age Eligibility Rule"
        assert len(rules[0].inputs) == 1
        assert rules[0].inputs[0].name == "customerAge"
        assert rules[0].inputs[0].data_type == DataType.NUMBER
        assert len(rules[0].outputs) == 1
        assert rules[0].outputs[0].name == "eligible"
        assert rules[0].confidence_score == 0.9

    @pytest.mark.asyncio
    async def test_extract_from_text_empty_response(self) -> None:
        """Test extraction with empty LLM response."""
        mock_llm = MockLLMProvider(response_content="")
        extractor = SimpleRuleExtractor(mock_llm)

        rules = await extractor.extract_from_text("Some text")

        assert len(rules) == 0

    @pytest.mark.asyncio
    async def test_extract_from_text_invalid_json(self) -> None:
        """Test extraction with invalid JSON response."""
        mock_llm = MockLLMProvider(response_content="This is not JSON")
        extractor = SimpleRuleExtractor(mock_llm)

        rules = await extractor.extract_from_text("Some text")

        assert len(rules) == 0

    @pytest.mark.asyncio
    async def test_extract_from_text_markdown_wrapped(self) -> None:
        """Test extraction with markdown code block wrapper."""
        rule_json = create_sample_rule_json()
        wrapped_response = f"```json\n{rule_json}\n```"
        mock_llm = MockLLMProvider(response_content=wrapped_response)
        extractor = SimpleRuleExtractor(mock_llm)

        rules = await extractor.extract_from_text("Some text")

        assert len(rules) == 1
        assert rules[0].name == "Age Eligibility Rule"

    @pytest.mark.asyncio
    async def test_extract_from_text_empty_text(self) -> None:
        """Test extraction with empty input text."""
        mock_llm = MockLLMProvider()
        extractor = SimpleRuleExtractor(mock_llm)

        rules = await extractor.extract_from_text("")

        assert len(rules) == 0
        assert mock_llm._call_count == 0  # Should not call LLM

    @pytest.mark.asyncio
    async def test_extract_from_text_multiple_rules(self) -> None:
        """Test extraction with multiple rules in response."""
        multi_rule_json = json.dumps({
            "rules": [
                {
                    "name": "Rule 1",
                    "description": "First rule",
                    "inputs": [],
                    "outputs": [],
                    "confidence_score": 0.8,
                },
                {
                    "name": "Rule 2",
                    "description": "Second rule",
                    "inputs": [],
                    "outputs": [],
                    "confidence_score": 0.9,
                },
            ]
        })
        mock_llm = MockLLMProvider(response_content=multi_rule_json)
        extractor = SimpleRuleExtractor(mock_llm)

        rules = await extractor.extract_from_text("Some text with multiple rules")

        assert len(rules) == 2
        assert rules[0].name == "Rule 1"
        assert rules[1].name == "Rule 2"

    @pytest.mark.asyncio
    async def test_extract_from_text_confidence_filtering(self) -> None:
        """Test that confidence filtering works correctly."""
        rule_json = json.dumps({
            "rules": [
                {
                    "name": "High Confidence Rule",
                    "description": "High confidence",
                    "inputs": [],
                    "outputs": [],
                    "confidence_score": 0.9,
                },
                {
                    "name": "Low Confidence Rule",
                    "description": "Low confidence",
                    "inputs": [],
                    "outputs": [],
                    "confidence_score": 0.3,
                },
            ]
        })
        mock_llm = MockLLMProvider(response_content=rule_json)
        extractor = SimpleRuleExtractor(mock_llm)

        # Extract with high threshold
        rules = await extractor.extract_from_text("Some text")
        # Note: confidence filtering happens in agent, not extractor
        # So both should be returned
        assert len(rules) == 2

    @pytest.mark.asyncio
    async def test_extract_from_chunk(self) -> None:
        """Test extraction from a document chunk."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        extractor = SimpleRuleExtractor(mock_llm)

        chunk = create_sample_chunk("Customers must be at least 18 years old.")
        rules = await extractor.extract_from_chunk(chunk)

        assert len(rules) == 1
        assert rules[0].source_anchors is not None
        assert len(rules[0].source_anchors) == 1
        assert rules[0].source_anchors[0].document_id == "test-doc"
        assert rules[0].source_anchors[0].chunk_ids == ["chunk-1"]


class TestExtractNode:
    """Test the extract node component."""

    @pytest.mark.asyncio
    async def test_extract_node_single_chunk(self) -> None:
        """Test extract node with a single chunk."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunk = create_sample_chunk("Customers must be at least 18 years old.")
        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [chunk],
            "current_chunk_index": 0,
            "extracted_rules": [],
            "ambiguities": [],
            "status": "pending",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
            "_extraction_start_time": 0.0,
        }

        result = await agent._extract_node(state)

        assert result["status"] == "extracting"
        assert len(result["extracted_rules"]) == 1
        assert result["current_chunk_index"] == 1
        assert result["total_tokens"] > 0

    @pytest.mark.asyncio
    async def test_extract_node_multiple_chunks(self) -> None:
        """Test extract node with multiple chunks."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=2)

        chunks = [
            create_sample_chunk("First rule: age >= 18", "chunk-1"),
            create_sample_chunk("Second rule: premium discount", "chunk-2"),
        ]

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": chunks,
            "current_chunk_index": 0,
            "extracted_rules": [],
            "ambiguities": [],
            "status": "pending",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
            "_extraction_start_time": 0.0,
        }

        result = await agent._extract_node(state)

        assert result["status"] == "extracting"
        assert len(result["extracted_rules"]) == 2  # One rule per chunk
        assert result["current_chunk_index"] == 2

    @pytest.mark.asyncio
    async def test_extract_node_empty_chunks(self) -> None:
        """Test extract node with no chunks."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [],
            "current_chunk_index": 0,
            "extracted_rules": [],
            "ambiguities": [],
            "status": "pending",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
            "_extraction_start_time": 0.0,
        }

        result = await agent._extract_node(state)

        assert result["status"] == "extracting"
        assert len(result["extracted_rules"]) == 0
        assert result["current_chunk_index"] == 0

    @pytest.mark.asyncio
    async def test_extract_node_confidence_filtering(self) -> None:
        """Test that confidence threshold filtering works."""
        # Create response with rules of different confidence scores
        rule_json = json.dumps({
            "rules": [
                {
                    "name": "High Confidence",
                    "description": "High",
                    "inputs": [],
                    "outputs": [],
                    "confidence_score": 0.9,
                },
                {
                    "name": "Low Confidence",
                    "description": "Low",
                    "inputs": [],
                    "outputs": [],
                    "confidence_score": 0.3,
                },
            ]
        })
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunk = create_sample_chunk("Some text")
        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [chunk],
            "current_chunk_index": 0,
            "extracted_rules": [],
            "ambiguities": [],
            "status": "pending",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,  # Should filter out low confidence
            "_extraction_start_time": 0.0,
        }

        result = await agent._extract_node(state)

        # Should only have high confidence rule
        assert len(result["extracted_rules"]) == 1
        assert result["extracted_rules"][0].name == "High Confidence"

    @pytest.mark.asyncio
    async def test_extract_node_chunk_timeout(self) -> None:
        """Test that chunk timeout is handled."""
        # Create a mock that hangs
        async def slow_complete(*args, **kwargs):
            import asyncio
            await asyncio.sleep(10)  # Longer than timeout
            return LLMResponse(content="{}", model="test", usage={})

        mock_llm = MockLLMProvider()
        mock_llm.complete = slow_complete
        agent = ExtractionAgent(mock_llm, chunk_timeout=0.1, max_concurrent_chunks=1)

        chunk = create_sample_chunk("Some text")
        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [chunk],
            "current_chunk_index": 0,
            "extracted_rules": [],
            "ambiguities": [],
            "status": "pending",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
            "_extraction_start_time": 0.0,
        }

        result = await agent._extract_node(state)

        # Should handle timeout gracefully
        assert result["status"] == "extracting"
        # No rules extracted due to timeout
        assert len(result["extracted_rules"]) == 0


class TestDetectAmbiguitiesNode:
    """Test the detect ambiguities node component."""

    @pytest.mark.asyncio
    async def test_detect_ambiguities_missing_threshold(self) -> None:
        """Test ambiguity detection for missing thresholds."""
        mock_llm = MockLLMProvider()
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
            source_anchors=[SourceAnchorSchema(document_id="test")],
        )

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [],
            "current_chunk_index": 0,
            "extracted_rules": [rule],
            "ambiguities": [],
            "status": "extracting",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
        }

        result = await agent._detect_ambiguities_node(state)

        assert result["status"] == "detecting_ambiguities"
        assert len(result["ambiguities"]) > 0
        assert any(a.ambiguity_type == "missing_threshold" for a in result["ambiguities"])

    @pytest.mark.asyncio
    async def test_detect_ambiguities_vague_description(self) -> None:
        """Test ambiguity detection for vague descriptions."""
        mock_llm = MockLLMProvider()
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
            source_anchors=[SourceAnchorSchema(document_id="test")],
        )

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [],
            "current_chunk_index": 0,
            "extracted_rules": [rule],
            "ambiguities": [],
            "status": "extracting",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
        }

        result = await agent._detect_ambiguities_node(state)

        assert len(result["ambiguities"]) > 0
        assert any(a.ambiguity_type == "vague_quantifier" for a in result["ambiguities"])

    @pytest.mark.asyncio
    async def test_detect_ambiguities_no_issues(self) -> None:
        """Test ambiguity detection with no issues."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        rule = ExtractedRuleBase(
            name="Test Rule",
            description="Test",
            inputs=[
                RuleInput(
                    name="amount",
                    description="Amount",
                    data_type=DataType.NUMBER,
                    constraints={"min": 0, "max": 1000},  # Has constraints
                )
            ],
            outputs=[
                RuleOutput(
                    name="result",
                    description="Clear result",  # Not vague
                    data_type=DataType.STRING,
                )
            ],
            source_anchors=[SourceAnchorSchema(document_id="test")],
        )

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [],
            "current_chunk_index": 0,
            "extracted_rules": [rule],
            "ambiguities": [],
            "status": "extracting",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
        }

        result = await agent._detect_ambiguities_node(state)

        assert len(result["ambiguities"]) == 0

    @pytest.mark.asyncio
    async def test_detect_ambiguities_empty_rules(self) -> None:
        """Test ambiguity detection with no rules."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [],
            "current_chunk_index": 0,
            "extracted_rules": [],
            "ambiguities": [],
            "status": "extracting",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
        }

        result = await agent._detect_ambiguities_node(state)

        assert len(result["ambiguities"]) == 0


class TestSynthesizeNode:
    """Test the synthesize node component."""

    @pytest.mark.asyncio
    async def test_synthesize_deduplication(self) -> None:
        """Test that duplicate rules are removed."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        rule1 = ExtractedRuleBase(
            name="Test Rule",
            description="Test",
            inputs=[],
            outputs=[],
            source_anchors=[SourceAnchorSchema(document_id="test")],
        )
        rule2 = ExtractedRuleBase(
            name="Test Rule",  # Same name - should be deduplicated
            description="Test",
            inputs=[],
            outputs=[],
            source_anchors=[SourceAnchorSchema(document_id="test")],
        )
        rule3 = ExtractedRuleBase(
            name="Different Rule",
            description="Test",
            inputs=[],
            outputs=[],
            source_anchors=[SourceAnchorSchema(document_id="test")],
        )

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [],
            "current_chunk_index": 0,
            "extracted_rules": [rule1, rule2, rule3],
            "ambiguities": [],
            "status": "detecting_ambiguities",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
        }

        result = await agent._synthesize_node(state)

        assert result["status"] == "completed"
        assert len(result["extracted_rules"]) == 2  # Duplicate removed
        rule_names = [r.name.lower().strip() for r in result["extracted_rules"]]
        assert "test rule" in rule_names
        assert "different rule" in rule_names

    @pytest.mark.asyncio
    async def test_synthesize_case_insensitive(self) -> None:
        """Test that deduplication is case-insensitive."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        rule1 = ExtractedRuleBase(
            name="Test Rule",
            description="Test",
            inputs=[],
            outputs=[],
            source_anchors=[SourceAnchorSchema(document_id="test")],
        )
        rule2 = ExtractedRuleBase(
            name="TEST RULE",  # Different case
            description="Test",
            inputs=[],
            outputs=[],
            source_anchors=[SourceAnchorSchema(document_id="test")],
        )

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [],
            "current_chunk_index": 0,
            "extracted_rules": [rule1, rule2],
            "ambiguities": [],
            "status": "detecting_ambiguities",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
        }

        result = await agent._synthesize_node(state)

        assert len(result["extracted_rules"]) == 1  # Should be deduplicated

    @pytest.mark.asyncio
    async def test_synthesize_empty_rules(self) -> None:
        """Test synthesis with no rules."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [],
            "current_chunk_index": 0,
            "extracted_rules": [],
            "ambiguities": [],
            "status": "detecting_ambiguities",
            "error_message": None,
            "total_tokens": 0,
            "processing_time_ms": 0.0,
            "parsed_content": {},
            "context_summary": "",
            "max_rules_per_chunk": 10,
            "confidence_threshold": 0.5,
        }

        result = await agent._synthesize_node(state)

        assert result["status"] == "completed"
        assert len(result["extracted_rules"]) == 0


class TestFullPipeline:
    """Test the full pipeline integration."""

    @pytest.mark.asyncio
    async def test_full_pipeline_single_chunk(self) -> None:
        """Test full pipeline with a single chunk."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunk = create_sample_chunk("Customers must be at least 18 years old.")
        state = await agent.extract(
            document_id="test-doc",
            chunks=[chunk],
            confidence_threshold=0.5,
        )

        assert state.status == "completed"
        assert len(state.extracted_rules) == 1
        assert state.extracted_rules[0].name == "Age Eligibility Rule"
        assert state.processing_time_ms > 0

    @pytest.mark.asyncio
    async def test_full_pipeline_multiple_chunks(self) -> None:
        """Test full pipeline with multiple chunks."""
        # Create different rules for each chunk to avoid deduplication
        rule1_json = json.dumps({
            "rules": [{
                "name": "Rule 1",
                "description": "First rule",
                "inputs": [],
                "outputs": [],
                "confidence_score": 0.9,
            }]
        })
        rule2_json = json.dumps({
            "rules": [{
                "name": "Rule 2",
                "description": "Second rule",
                "inputs": [],
                "outputs": [],
                "confidence_score": 0.9,
            }]
        })
        rule3_json = json.dumps({
            "rules": [{
                "name": "Rule 3",
                "description": "Third rule",
                "inputs": [],
                "outputs": [],
                "confidence_score": 0.9,
            }]
        })
        
        # Create a mock that returns different responses for different chunks
        call_count = 0
        async def mock_complete(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return LLMResponse(content=rule1_json, model="test", usage={"total_tokens": 100})
            elif call_count == 2:
                return LLMResponse(content=rule2_json, model="test", usage={"total_tokens": 100})
            else:
                return LLMResponse(content=rule3_json, model="test", usage={"total_tokens": 100})
        
        mock_llm = MockLLMProvider()
        mock_llm.complete = mock_complete
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=2)

        chunks = [
            create_sample_chunk("First rule text", "chunk-1"),
            create_sample_chunk("Second rule text", "chunk-2"),
            create_sample_chunk("Third rule text", "chunk-3"),
        ]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        assert state.status == "completed"
        assert len(state.extracted_rules) == 3  # One per chunk, all different names
        assert state.processing_time_ms > 0

    @pytest.mark.asyncio
    async def test_full_pipeline_empty_chunks(self) -> None:
        """Test full pipeline with no chunks."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        state = await agent.extract(
            document_id="test-doc",
            chunks=[],
            confidence_threshold=0.5,
        )

        assert state.status == "completed"
        assert len(state.extracted_rules) == 0
        assert len(state.ambiguities) == 0

