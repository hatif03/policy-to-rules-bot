"""
Comprehensive tests for the ExtractionAgent LangGraph workflow.

Tests the detailed agent extractor workflow including:
- Graph execution and state transitions
- Conditional edges and routing
- Multiple iterations of extract node
- State management across nodes
- Error handling and timeouts
- Token tracking
- Full workflow orchestration
"""

import json
import pytest
import time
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
from services.extraction.state import AgentState, AmbiguityItem, ExtractionState
from services.llm.provider import LLMMessage, LLMProvider, LLMResponse


class MockLLMProvider(LLMProvider):
    """Mock LLM provider for testing agent workflow."""

    def __init__(self, response_content: str = "", total_tokens: int = 100) -> None:
        self._response_content = response_content
        self._total_tokens = total_tokens
        self._model_name = "test-model"
        self._call_count = 0
        self._last_messages: list[LLMMessage] = []
        self._call_history: list[dict[str, Any]] = []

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
        """Mock LLM completion with call tracking."""
        self._call_count += 1
        self._last_messages = messages
        self._call_history.append({
            "call_number": self._call_count,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        })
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

    def reset(self) -> None:
        """Reset call tracking."""
        self._call_count = 0
        self._call_history = []


def create_sample_rule_json(rule_name: str = "Test Rule", rule_id: int = 1) -> str:
    """Create a sample rule JSON response."""
    return json.dumps({
        "rules": [
            {
                "name": f"{rule_name} {rule_id}",
                "description": f"Test rule {rule_id}",
                "inputs": [
                    {
                        "name": "input1",
                        "description": "Test input",
                        "data_type": "string",
                        "required": True,
                        "source_text": "Test source",
                    }
                ],
                "outputs": [
                    {
                        "name": "output1",
                        "description": "Test output",
                        "data_type": "boolean",
                        "source_text": "Test source",
                    }
                ],
                "conditions": [
                    {
                        "variable": "input1",
                        "operator": "equals",
                        "value": "test",
                    }
                ],
                "confidence_score": 0.9,
            }
        ]
    })


def create_sample_chunk(
    content: str = "Test content",
    chunk_id: str = "chunk-1",
    page: int = 1,
) -> DocumentChunk:
    """Create a sample document chunk."""
    anchor = ChunkAnchor(
        chunk_id=chunk_id,
        document_id="test-doc",
        page_start=page,
        page_end=page,
    )
    return DocumentChunk(
        content=content,
        anchor=anchor,
        chunk_index=0,
        chunk_type="paragraph",
    )


class TestAgentGraphExecution:
    """Test the LangGraph workflow execution."""

    @pytest.mark.asyncio
    async def test_graph_builds_correctly(self) -> None:
        """Test that the graph is built with correct structure."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        assert agent._graph is not None
        # Verify graph has the expected nodes
        # Note: LangGraph doesn't expose node list directly, but we can verify by execution

    @pytest.mark.asyncio
    async def test_workflow_execution_order(self) -> None:
        """Test that workflow executes nodes in correct order."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunks = [create_sample_chunk("Test content", "chunk-1")]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        # Verify execution order by checking state transitions
        assert state.status == "completed"
        assert state.parsed_content is not None
        assert "total_chunks" in state.parsed_content
        assert len(state.extracted_rules) > 0
        # Should have gone through: parse -> extract -> detect_ambiguities -> synthesize

    @pytest.mark.asyncio
    async def test_parse_node_executes_first(self) -> None:
        """Test that parse node executes first and sets up state."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm)

        chunks = [
            create_sample_chunk("First chunk", "chunk-1"),
            create_sample_chunk("Second chunk", "chunk-2"),
        ]

        # Execute just the parse node
        initial_state: AgentState = {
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

        result = await agent._parse_node(initial_state)

        assert result["status"] == "parsing"
        assert "context_summary" in result
        assert "parsed_content" in result
        assert result["parsed_content"]["total_chunks"] == 2
        assert len(result["context_summary"]) > 0


class TestConditionalEdges:
    """Test the conditional edge logic (should_continue_extraction)."""

    @pytest.mark.asyncio
    async def test_should_continue_with_remaining_chunks(self) -> None:
        """Test that extraction continues when chunks remain."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [
                create_sample_chunk("Chunk 1", "chunk-1"),
                create_sample_chunk("Chunk 2", "chunk-2"),
            ],
            "current_chunk_index": 0,  # Only processed first chunk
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

        result = agent._should_continue_extraction(state)
        assert result == "continue"

    @pytest.mark.asyncio
    async def test_should_stop_when_all_chunks_processed(self) -> None:
        """Test that extraction stops when all chunks are processed."""
        mock_llm = MockLLMProvider()
        agent = ExtractionAgent(mock_llm)

        state: AgentState = {
            "document_id": "test-doc",
            "chunks": [
                create_sample_chunk("Chunk 1", "chunk-1"),
                create_sample_chunk("Chunk 2", "chunk-2"),
            ],
            "current_chunk_index": 2,  # All chunks processed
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

        result = agent._should_continue_extraction(state)
        assert result == "detect_ambiguities"

    @pytest.mark.asyncio
    async def test_extract_node_iteration(self) -> None:
        """Test that extract node can iterate multiple times."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        # Process 2 chunks at a time, but we have 5 chunks
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=2)

        chunks = [
            create_sample_chunk(f"Chunk {i}", f"chunk-{i}") for i in range(5)
        ]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        # Should have processed all 5 chunks
        assert state.status == "completed"
        assert state.current_chunk_index == 5
        # Should have made multiple LLM calls (one per chunk)
        assert mock_llm._call_count == 5


class TestStateManagement:
    """Test state management across the workflow."""

    @pytest.mark.asyncio
    async def test_state_preservation_across_nodes(self) -> None:
        """Test that state is preserved correctly across nodes."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunks = [
            create_sample_chunk("Chunk 1", "chunk-1"),
            create_sample_chunk("Chunk 2", "chunk-2"),
        ]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.7,  # Custom threshold
        )

        # Verify state is preserved
        assert state.document_id == "test-doc"
        assert state.confidence_threshold == 0.7
        assert len(state.chunks) == 2
        assert state.current_chunk_index == 2

    @pytest.mark.asyncio
    async def test_token_tracking_accumulation(self) -> None:
        """Test that tokens are accumulated across chunks."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json, total_tokens=150)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunks = [
            create_sample_chunk("Chunk 1", "chunk-1"),
            create_sample_chunk("Chunk 2", "chunk-2"),
            create_sample_chunk("Chunk 3", "chunk-3"),
        ]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        # Should have accumulated tokens from all chunks
        assert state.total_tokens > 0
        # Each chunk uses 150 tokens, so 3 chunks = 450 tokens
        assert state.total_tokens == 450

    @pytest.mark.asyncio
    async def test_extraction_start_time_preserved(self) -> None:
        """Test that extraction start time is preserved across iterations."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunks = [
            create_sample_chunk("Chunk 1", "chunk-1"),
            create_sample_chunk("Chunk 2", "chunk-2"),
        ]

        start_before = time.perf_counter()
        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )
        end_after = time.perf_counter()

        # Processing time should be calculated
        assert state.processing_time_ms > 0
        assert state.processing_time_ms < (end_after - start_before) * 1000 + 100  # Allow some margin


class TestExtractNodeIterations:
    """Test multiple iterations of the extract node."""

    @pytest.mark.asyncio
    async def test_large_number_of_chunks(self) -> None:
        """Test processing a large number of chunks with iterations."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        # Process 3 chunks at a time, but we have 10 chunks
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=3)

        chunks = [
            create_sample_chunk(f"Chunk {i}", f"chunk-{i}") for i in range(10)
        ]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        assert state.status == "completed"
        assert state.current_chunk_index == 10
        assert mock_llm._call_count == 10  # One call per chunk

    @pytest.mark.asyncio
    async def test_chunk_batching_respects_limit(self) -> None:
        """Test that chunks are processed in batches respecting max_concurrent_chunks."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        # Process only 2 chunks at a time
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=2)

        chunks = [
            create_sample_chunk(f"Chunk {i}", f"chunk-{i}") for i in range(5)
        ]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        assert state.status == "completed"
        assert state.current_chunk_index == 5
        # Should process in batches: 2, 2, 1
        assert mock_llm._call_count == 5

    @pytest.mark.asyncio
    async def test_max_chunks_per_execution_limit(self) -> None:
        """Test that max_chunks_per_execution limit is respected."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=3)

        # Create 60 chunks (more than max_chunks_per_execution of 50)
        chunks = [
            create_sample_chunk(f"Chunk {i}", f"chunk-{i}") for i in range(60)
        ]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        assert state.status == "completed"
        assert state.current_chunk_index == 60
        # Should process all chunks across multiple extract node executions
        assert mock_llm._call_count == 60


class TestErrorHandling:
    """Test error handling in the agent workflow."""

    @pytest.mark.asyncio
    async def test_chunk_extraction_timeout(self) -> None:
        """Test that chunk timeout is handled gracefully."""
        async def slow_complete(*args, **kwargs):
            import asyncio
            await asyncio.sleep(10)  # Longer than timeout
            return LLMResponse(content="{}", model="test", usage={})

        mock_llm = MockLLMProvider()
        mock_llm.complete = slow_complete
        agent = ExtractionAgent(mock_llm, chunk_timeout=0.1, max_concurrent_chunks=1)

        chunks = [create_sample_chunk("Test content", "chunk-1")]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        # Should complete despite timeout
        assert state.status == "completed"
        # No rules extracted due to timeout
        assert len(state.extracted_rules) == 0

    @pytest.mark.asyncio
    async def test_chunk_extraction_exception(self) -> None:
        """Test that exceptions during chunk extraction are handled."""
        async def failing_complete(*args, **kwargs):
            raise Exception("LLM error")

        mock_llm = MockLLMProvider()
        mock_llm.complete = failing_complete
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunks = [create_sample_chunk("Test content", "chunk-1")]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        # Should complete despite exception
        assert state.status == "completed"
        # No rules extracted due to error
        assert len(state.extracted_rules) == 0

    @pytest.mark.asyncio
    async def test_full_extraction_timeout(self) -> None:
        """Test that full extraction timeout is handled."""
        async def slow_complete(*args, **kwargs):
            import asyncio
            await asyncio.sleep(2)  # Slow but not too slow
            return LLMResponse(content=create_sample_rule_json(), model="test", usage={"total_tokens": 100})

        mock_llm = MockLLMProvider()
        mock_llm.complete = slow_complete
        # Very short timeout
        agent = ExtractionAgent(mock_llm, max_extraction_time=0.5, max_concurrent_chunks=1)

        chunks = [create_sample_chunk("Test content", "chunk-1")]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        # Should return failed state due to timeout
        assert state.status == "failed"
        assert state.error_message is not None
        assert "timeout" in state.error_message.lower()

    @pytest.mark.asyncio
    async def test_invalid_json_response(self) -> None:
        """Test handling of invalid JSON from LLM."""
        mock_llm = MockLLMProvider(response_content="This is not JSON")
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunks = [create_sample_chunk("Test content", "chunk-1")]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        # Should complete but with no rules
        assert state.status == "completed"
        assert len(state.extracted_rules) == 0


class TestConfidenceFiltering:
    """Test confidence threshold filtering."""

    @pytest.mark.asyncio
    async def test_confidence_filtering_works(self) -> None:
        """Test that rules below confidence threshold are filtered."""
        rule_json = json.dumps({
            "rules": [
                {
                    "name": "High Confidence Rule",
                    "description": "High",
                    "inputs": [],
                    "outputs": [],
                    "confidence_score": 0.9,
                },
                {
                    "name": "Low Confidence Rule",
                    "description": "Low",
                    "inputs": [],
                    "outputs": [],
                    "confidence_score": 0.3,
                },
            ]
        })
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunks = [create_sample_chunk("Test content", "chunk-1")]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,  # Should filter out low confidence
        )

        assert state.status == "completed"
        assert len(state.extracted_rules) == 1
        assert state.extracted_rules[0].name == "High Confidence Rule"

    @pytest.mark.asyncio
    async def test_confidence_threshold_zero(self) -> None:
        """Test with confidence threshold of 0 (accept all)."""
        rule_json = json.dumps({
            "rules": [
                {
                    "name": "Low Confidence Rule",
                    "description": "Low",
                    "inputs": [],
                    "outputs": [],
                    "confidence_score": 0.1,
                },
            ]
        })
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunks = [create_sample_chunk("Test content", "chunk-1")]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.0,  # Accept all
        )

        assert state.status == "completed"
        assert len(state.extracted_rules) == 1


class TestAmbiguityDetection:
    """Test ambiguity detection in the workflow."""

    @pytest.mark.asyncio
    async def test_ambiguities_detected_and_included(self) -> None:
        """Test that ambiguities are detected and included in final state."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        # Create a rule with missing threshold (will trigger ambiguity)
        chunks = [create_sample_chunk("Test content", "chunk-1")]

        # We need to mock the extraction to return a rule with missing threshold
        # For now, let's test with a rule that has the issue
        async def mock_extract_with_ambiguity(*args, **kwargs):
            rule = ExtractedRuleBase(
                name="Test Rule",
                description="Test",
                inputs=[
                    RuleInput(
                        name="amount",
                        description="Amount",
                        data_type=DataType.NUMBER,
                        # No constraints - will trigger ambiguity
                    )
                ],
                outputs=[
                    RuleOutput(name="result", description="Result", data_type=DataType.STRING)
                ],
                source_anchors=[SourceAnchorSchema(document_id="test-doc", chunk_ids=["chunk-1"])],
            )
            return [rule], 100

        # Patch the extract method
        with patch.object(agent, '_extract_chunk_with_timeout', side_effect=mock_extract_with_ambiguity):
            state = await agent.extract(
                document_id="test-doc",
                chunks=chunks,
                confidence_threshold=0.5,
            )

            assert state.status == "completed"
            # Should have detected ambiguities
            assert len(state.ambiguities) > 0
            assert any(a.ambiguity_type == "missing_threshold" for a in state.ambiguities)


class TestSynthesis:
    """Test rule synthesis and deduplication."""

    @pytest.mark.asyncio
    async def test_rules_deduplicated_by_name(self) -> None:
        """Test that duplicate rules are removed during synthesis."""
        rule_json = create_sample_rule_json("Test Rule", 1)
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        # All chunks return the same rule
        chunks = [
            create_sample_chunk("Chunk 1", "chunk-1"),
            create_sample_chunk("Chunk 2", "chunk-2"),
            create_sample_chunk("Chunk 3", "chunk-3"),
        ]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        assert state.status == "completed"
        # Should deduplicate to 1 rule
        assert len(state.extracted_rules) == 1

    @pytest.mark.asyncio
    async def test_different_rules_preserved(self) -> None:
        """Test that different rules are preserved."""
        # Create different responses for each chunk
        call_count = 0
        async def mock_complete(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            rule_json = create_sample_rule_json(f"Rule {call_count}", call_count)
            return LLMResponse(content=rule_json, model="test", usage={"total_tokens": 100})

        mock_llm = MockLLMProvider()
        mock_llm.complete = mock_complete
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunks = [
            create_sample_chunk("Chunk 1", "chunk-1"),
            create_sample_chunk("Chunk 2", "chunk-2"),
            create_sample_chunk("Chunk 3", "chunk-3"),
        ]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        assert state.status == "completed"
        # Should preserve all 3 different rules
        assert len(state.extracted_rules) == 3


class TestFullWorkflowIntegration:
    """Test the complete workflow end-to-end."""

    @pytest.mark.asyncio
    async def test_complete_workflow_with_all_steps(self) -> None:
        """Test complete workflow from start to finish."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=2)

        chunks = [
            create_sample_chunk("First rule: age >= 18", "chunk-1"),
            create_sample_chunk("Second rule: premium discount", "chunk-2"),
            create_sample_chunk("Third rule: eligibility check", "chunk-3"),
        ]

        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        # Verify all steps completed
        assert state.status == "completed"
        assert state.document_id == "test-doc"
        assert len(state.chunks) == 3
        assert state.current_chunk_index == 3
        assert len(state.extracted_rules) > 0
        assert state.total_tokens > 0
        assert state.processing_time_ms > 0
        assert state.parsed_content is not None
        assert "total_chunks" in state.parsed_content
        assert len(state.context_summary) > 0

    @pytest.mark.asyncio
    async def test_workflow_with_empty_chunks(self) -> None:
        """Test workflow with no chunks."""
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
        assert state.current_chunk_index == 0

    @pytest.mark.asyncio
    async def test_workflow_state_transitions(self) -> None:
        """Test that state transitions through all expected statuses."""
        rule_json = create_sample_rule_json()
        mock_llm = MockLLMProvider(response_content=rule_json)
        agent = ExtractionAgent(mock_llm, max_concurrent_chunks=1)

        chunks = [create_sample_chunk("Test content", "chunk-1")]

        # We can't directly observe intermediate states, but we can verify final state
        state = await agent.extract(
            document_id="test-doc",
            chunks=chunks,
            confidence_threshold=0.5,
        )

        # Final state should be completed
        assert state.status == "completed"
        # Should have gone through: pending -> parsing -> extracting -> detecting_ambiguities -> synthesizing -> completed

