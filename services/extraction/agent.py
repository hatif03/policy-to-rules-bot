"""
LangGraph extraction agent for multi-step rule extraction.
"""

import time
from typing import Any, Literal

from langgraph.graph import StateGraph, END

from config import get_logger
from models.rule import ExtractedRuleBase, SourceAnchorSchema
from services.document.chunker import DocumentChunk
from services.extraction.prompts import ExtractionPrompts
from services.extraction.simple_extractor import SimpleRuleExtractor
from services.extraction.state import AgentState, ExtractionState, AmbiguityItem
from services.llm.provider import LLMMessage, LLMProvider

logger = get_logger(__name__)


class ExtractionAgent:
    """
    LangGraph-based extraction agent for multi-step rule extraction.
    
    Workflow:
    1. Parse: Analyze document structure and extract metadata
    2. Extract: Extract rules from each chunk
    3. Detect Ambiguities: Identify unclear or conflicting statements
    4. Synthesize: Combine and deduplicate rules
    """

    def __init__(
        self,
        llm_provider: LLMProvider,
        max_tokens: int = 4096,
        temperature: float = 0.1,
    ) -> None:
        """
        Initialize the extraction agent.

        Args:
            llm_provider: LLM provider instance
            max_tokens: Maximum tokens for LLM response
            temperature: LLM temperature
        """
        self.llm = llm_provider
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._simple_extractor = SimpleRuleExtractor(llm_provider, max_tokens, temperature)
        self._graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph workflow."""
        # Create workflow graph using TypedDict state
        workflow = StateGraph(AgentState)

        # Add nodes
        workflow.add_node("parse", self._parse_node)
        workflow.add_node("extract", self._extract_node)
        workflow.add_node("detect_ambiguities", self._detect_ambiguities_node)
        workflow.add_node("synthesize", self._synthesize_node)

        # Add edges
        workflow.set_entry_point("parse")
        workflow.add_edge("parse", "extract")
        workflow.add_conditional_edges(
            "extract",
            self._should_continue_extraction,
            {
                "continue": "extract",
                "detect_ambiguities": "detect_ambiguities",
            },
        )
        workflow.add_edge("detect_ambiguities", "synthesize")
        workflow.add_edge("synthesize", END)

        return workflow.compile()

    async def _parse_node(self, state: AgentState) -> dict[str, Any]:
        """Parse document and extract metadata."""
        chunks = state.get("chunks", [])
        document_id = state.get("document_id", "")

        logger.info(
            "Parse node started",
            document_id=document_id,
            chunks=len(chunks),
        )

        # Build context summary from chunk contents
        context_parts = []
        for i, chunk in enumerate(chunks[:5]):  # First 5 chunks for summary
            context_parts.append(f"Section {i + 1}: {chunk.content[:200]}...")

        return {
            "status": "parsing",
            "context_summary": "\n".join(context_parts),
            "parsed_content": {
                "total_chunks": len(chunks),
                "chunk_types": list(set(c.chunk_type for c in chunks)),
            },
        }

    async def _extract_node(self, state: AgentState) -> dict[str, Any]:
        """Extract rules from current chunk."""
        chunks = state.get("chunks", [])
        current_index = state.get("current_chunk_index", 0)
        document_id = state.get("document_id", "")
        confidence_threshold = state.get("confidence_threshold", 0.5)
        existing_rules = state.get("extracted_rules", [])

        if current_index >= len(chunks):
            return {"status": "extracting"}

        chunk = chunks[current_index]

        logger.debug(
            "Extracting from chunk",
            chunk_index=current_index,
            chunk_type=chunk.chunk_type,
        )

        # Create source anchor
        source_anchor = SourceAnchorSchema(
            document_id=document_id,
            chunk_ids=[chunk.anchor.chunk_id],
            pages=[chunk.anchor.page_start] if chunk.anchor.page_start else [],
            paragraphs=[chunk.anchor.paragraph_start] if chunk.anchor.paragraph_start else [],
            tables=[chunk.anchor.table_index] if chunk.anchor.table_index is not None else [],
        )

        # Extract rules using simple extractor
        rules = await self._simple_extractor.extract_from_text(
            chunk.content,
            source_anchor,
        )

        # Filter by confidence threshold and append to existing
        filtered_rules = [r for r in rules if r.confidence_score >= confidence_threshold]
        all_rules = list(existing_rules) + filtered_rules

        return {
            "status": "extracting",
            "extracted_rules": all_rules,
            "current_chunk_index": current_index + 1,
            "total_tokens": state.get("total_tokens", 0) + self._simple_extractor.total_tokens_used,
        }

    def _should_continue_extraction(
        self,
        state: AgentState,
    ) -> Literal["continue", "detect_ambiguities"]:
        """Determine whether to continue extraction or move to ambiguity detection."""
        chunks = state.get("chunks", [])
        current_index = state.get("current_chunk_index", 0)
        if current_index < len(chunks):
            return "continue"
        return "detect_ambiguities"

    async def _detect_ambiguities_node(self, state: AgentState) -> dict[str, Any]:
        """Detect ambiguities in extracted rules."""
        rules = state.get("extracted_rules", [])
        existing_ambiguities = state.get("ambiguities", [])

        logger.info(
            "Detecting ambiguities",
            rules_count=len(rules),
        )

        # Analyze rules for common ambiguity patterns
        new_ambiguities: list[AmbiguityItem] = []
        for rule in rules:
            ambiguities = await self._analyze_rule_for_ambiguities(rule)
            new_ambiguities.extend(ambiguities)

        return {
            "status": "detecting_ambiguities",
            "ambiguities": list(existing_ambiguities) + new_ambiguities,
        }

    async def _analyze_rule_for_ambiguities(
        self,
        rule: ExtractedRuleBase,
    ) -> list[AmbiguityItem]:
        """Analyze a single rule for potential ambiguities."""
        ambiguities = []

        # Check for missing thresholds
        for inp in rule.inputs:
            if inp.data_type.value == "number" and not inp.constraints:
                ambiguities.append(
                    AmbiguityItem(
                        ambiguity_type="missing_threshold",
                        title=f"Missing range for {inp.name}",
                        description=f"Numeric input '{inp.name}' has no defined min/max values",
                        affected_text=inp.source_text or "",
                        suggested_question=f"What are the valid min and max values for {inp.name}?",
                        input_type="numeric",
                    )
                )

        # Check for vague descriptions
        for out in rule.outputs:
            if out.description and any(
                vague in out.description.lower()
                for vague in ["some", "various", "etc", "approximately"]
            ):
                ambiguities.append(
                    AmbiguityItem(
                        ambiguity_type="vague_quantifier",
                        title=f"Vague output description: {out.name}",
                        description=f"Output '{out.name}' has a vague description",
                        affected_text=out.description or "",
                        suggested_question=f"What are the specific values for {out.name}?",
                        input_type="enum",
                    )
                )

        return ambiguities

    async def _synthesize_node(self, state: AgentState) -> dict[str, Any]:
        """Synthesize and deduplicate extracted rules."""
        rules = state.get("extracted_rules", [])
        ambiguities = state.get("ambiguities", [])

        logger.info(
            "Synthesizing rules",
            rules_before=len(rules),
        )

        # Deduplicate rules by name
        seen_names: set[str] = set()
        deduplicated: list[ExtractedRuleBase] = []

        for rule in rules:
            # Normalize name for comparison
            normalized = rule.name.lower().strip()
            if normalized not in seen_names:
                deduplicated.append(rule)
                seen_names.add(normalized)

        logger.info(
            "Synthesis completed",
            rules_after=len(deduplicated),
            ambiguities=len(ambiguities),
        )

        # Note: We need to return the full list, not delta, for final synthesis
        # So we clear and set. This is a workaround since we need full replacement.
        return {
            "status": "completed",
            "extracted_rules": deduplicated,  # This replaces due to return
        }

    async def extract(
        self,
        document_id: str,
        chunks: list[DocumentChunk],
        confidence_threshold: float = 0.5,
    ) -> ExtractionState:
        """
        Run the full extraction workflow.

        Args:
            document_id: Document identifier
            chunks: List of document chunks to process
            confidence_threshold: Minimum confidence for rules

        Returns:
            Final extraction state with results
        """
        start_time = time.perf_counter()

        # Initialize state as dict for LangGraph compatibility
        initial_state = {
            "document_id": document_id,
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
            "confidence_threshold": confidence_threshold,
        }

        try:
            # Run the graph
            result = await self._graph.ainvoke(initial_state)

            # Calculate processing time
            processing_time = (time.perf_counter() - start_time) * 1000

            # Convert result dict back to ExtractionState
            final_state = ExtractionState(
                document_id=result.get("document_id", document_id),
                chunks=result.get("chunks", []),
                current_chunk_index=result.get("current_chunk_index", 0),
                extracted_rules=result.get("extracted_rules", []),
                ambiguities=result.get("ambiguities", []),
                status=result.get("status", "completed"),
                error_message=result.get("error_message"),
                total_tokens=result.get("total_tokens", 0),
                processing_time_ms=processing_time,
                parsed_content=result.get("parsed_content", {}),
                context_summary=result.get("context_summary", ""),
                max_rules_per_chunk=result.get("max_rules_per_chunk", 10),
                confidence_threshold=result.get("confidence_threshold", confidence_threshold),
            )

            logger.info(
                "Extraction agent completed",
                document_id=document_id,
                rules=len(final_state.extracted_rules),
                ambiguities=len(final_state.ambiguities),
                time_ms=round(final_state.processing_time_ms, 2),
            )

            return final_state

        except Exception as e:
            logger.exception(
                "Extraction agent failed",
                document_id=document_id,
                error=str(e),
            )
            return ExtractionState(
                document_id=document_id,
                chunks=chunks,
                status="failed",
                error_message=str(e),
            )

