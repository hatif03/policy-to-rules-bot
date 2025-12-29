"""
LangGraph extraction agent for multi-step rule extraction.
"""

import asyncio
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

# Maximum time for extraction: 30 minutes (1800 seconds) - safety net only
# The 15-minute target is a guideline, but we prioritize complete results
MAX_EXTRACTION_TIME_SECONDS = 1800
# Timeout per chunk: 300 seconds (5 minutes) for Ollama/local models
CHUNK_TIMEOUT_SECONDS = 300
# Maximum concurrent chunk extractions
# Reduced for Ollama to avoid overwhelming the local model
MAX_CONCURRENT_CHUNKS = 3


class ExtractionAgent:
    """
    LangGraph-based extraction agent for multi-step rule extraction.
    
    Workflow:
    1. Parse: Analyze document structure and extract metadata
    2. Extract: Extract rules from each chunk (parallel processing for speed)
    3. Detect Ambiguities: Identify unclear or conflicting statements
    4. Synthesize: Combine and deduplicate rules
    
    Performance:
    - Processes chunks in parallel (up to 10 concurrent) for faster extraction
    - Targets ~15 minutes for a 30-page PDF, but prioritizes complete results
    - Has a 30-minute safety timeout to prevent infinite hangs
    - Each chunk has a 60-second timeout to prevent individual hangs
    """

    def __init__(
        self,
        llm_provider: LLMProvider,
        max_tokens: int = 4096,
        temperature: float = 0.1,
        max_extraction_time: float = MAX_EXTRACTION_TIME_SECONDS,
        chunk_timeout: float = CHUNK_TIMEOUT_SECONDS,
        max_concurrent_chunks: int = MAX_CONCURRENT_CHUNKS,
    ) -> None:
        """
        Initialize the extraction agent.

        Args:
            llm_provider: LLM provider instance
            max_tokens: Maximum tokens for LLM response
            temperature: LLM temperature
            max_extraction_time: Maximum time for entire extraction in seconds (default: 1800 = 30 min, safety net only)
            chunk_timeout: Timeout per chunk in seconds (default: 60)
            max_concurrent_chunks: Maximum concurrent chunk extractions (default: 10)
        """
        self.llm = llm_provider
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.max_extraction_time = max_extraction_time
        self.chunk_timeout = chunk_timeout
        self.max_concurrent_chunks = max_concurrent_chunks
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
        """Extract rules from chunks in parallel - processes all chunks for complete results."""
        chunks = state.get("chunks", [])
        current_index = state.get("current_chunk_index", 0)
        document_id = state.get("document_id", "")
        confidence_threshold = state.get("confidence_threshold", 0.5)
        existing_rules = state.get("extracted_rules", [])
        start_time = state.get("_extraction_start_time", time.perf_counter())
        total_tokens = state.get("total_tokens", 0)

        if current_index >= len(chunks):
            return {
                "status": "extracting",
                "extracted_rules": existing_rules,
                "current_chunk_index": current_index,
                "total_tokens": total_tokens,
                "_extraction_start_time": start_time,
            }

        # Get remaining chunks to process - prioritize complete results
        # Limit chunks per execution to prevent very long single node executions
        # Process up to 50 chunks at a time (5 batches of 10 concurrent)
        max_chunks_per_execution = 50
        remaining_chunks = chunks[current_index:]
        chunks_to_process = remaining_chunks[:max_chunks_per_execution]
        
        elapsed = time.perf_counter() - start_time
        logger.info(
            "Processing chunks in parallel",
            start_index=current_index,
            total_chunks=len(chunks),
            remaining_chunks=len(remaining_chunks),
            chunks_this_execution=len(chunks_to_process),
            elapsed_seconds=round(elapsed, 1),
        )

        # Process chunks in parallel batches
        all_new_rules: list[ExtractedRuleBase] = []
        processed_count = 0
        failed_count = 0

        # Process in batches to respect concurrency limits
        for batch_start in range(0, len(chunks_to_process), self.max_concurrent_chunks):
            batch = chunks_to_process[batch_start:batch_start + self.max_concurrent_chunks]
            
            # Log progress periodically
            if batch_start % (self.max_concurrent_chunks * 3) == 0:
                elapsed = time.perf_counter() - start_time
                logger.info(
                    "Processing batch",
                    batch_num=(batch_start // self.max_concurrent_chunks) + 1,
                    processed_so_far=processed_count,
                    remaining=len(chunks_to_process) - batch_start,
                    elapsed_seconds=round(elapsed, 1),
                )

            # Process batch in parallel
            tasks = [
                self._extract_chunk_with_timeout(
                    chunk,
                    document_id,
                    confidence_threshold,
                    start_time,
                )
                for chunk in batch
            ]
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            for i, result in enumerate(results):
                chunk_idx = batch_start + i
                chunk = batch[i] if i < len(batch) else None
                
                if isinstance(result, Exception):
                    failed_count += 1
                    logger.warning(
                        "Chunk extraction failed in batch",
                        chunk_index=chunk_idx,
                        chunk_id=chunk.anchor.chunk_id if chunk else "unknown",
                        error=str(result),
                        error_type=type(result).__name__,
                        chunk_preview=chunk.content[:150] + "..." if chunk and len(chunk.content) > 150 else (chunk.content if chunk else "N/A"),
                    )
                else:
                    chunk_rules, chunk_tokens = result
                    if chunk_rules:
                        logger.info(
                            "Chunk extraction succeeded in batch",
                            chunk_index=chunk_idx,
                            chunk_id=chunk.anchor.chunk_id if chunk else "unknown",
                            rules_extracted=len(chunk_rules),
                            rule_names=[r.name for r in chunk_rules[:3]],  # Show first 3 rule names
                            tokens_used=chunk_tokens,
                        )
                    else:
                        logger.debug(
                            "Chunk processed but no rules extracted",
                            chunk_index=chunk_idx,
                            chunk_id=chunk.anchor.chunk_id if chunk else "unknown",
                            tokens_used=chunk_tokens,
                        )
                    all_new_rules.extend(chunk_rules)
                    total_tokens += chunk_tokens
                    processed_count += 1

        # Combine with existing rules
        all_rules = list(existing_rules) + all_new_rules
        new_index = current_index + processed_count + failed_count

        elapsed = time.perf_counter() - start_time
        logger.info(
            "Batch extraction completed",
            processed=processed_count,
            failed=failed_count,
            new_rules=len(all_new_rules),
            total_rules=len(all_rules),
            new_index=new_index,
            elapsed_seconds=round(elapsed, 1),
        )

        return {
            "status": "extracting",
            "extracted_rules": all_rules,
            "current_chunk_index": new_index,
            "total_tokens": total_tokens,
            "_extraction_start_time": start_time,  # Preserve start time
        }

    async def _extract_chunk_with_timeout(
        self,
        chunk: DocumentChunk,
        document_id: str,
        confidence_threshold: float,
        start_time: float,
    ) -> tuple[list[ExtractedRuleBase], int]:
        """
        Extract rules from a single chunk with timeout.
        
        Creates a temporary extractor instance to accurately track tokens per chunk.
        
        Returns:
            Tuple of (rules, tokens_used)
        """
        # Create source anchor
        source_anchor = SourceAnchorSchema(
            document_id=document_id,
            chunk_ids=[chunk.anchor.chunk_id],
            pages=[chunk.anchor.page_start] if chunk.anchor.page_start else [],
            paragraphs=[chunk.anchor.paragraph_start] if chunk.anchor.paragraph_start else [],
            tables=[chunk.anchor.table_index] if chunk.anchor.table_index is not None else [],
        )

        # Create a temporary extractor instance for accurate token tracking
        # This ensures parallel extractions don't interfere with each other's token counts
        temp_extractor = SimpleRuleExtractor(
            self.llm,
            self.max_tokens,
            self.temperature,
        )

        try:
            # Log chunk details before extraction
            logger.debug(
                "Starting chunk extraction",
                chunk_id=chunk.anchor.chunk_id,
                chunk_type=chunk.chunk_type,
                content_length=len(chunk.content),
                content_preview=chunk.content[:200] + "..." if len(chunk.content) > 200 else chunk.content,
                page_start=chunk.anchor.page_start,
                confidence_threshold=confidence_threshold,
            )
            
            # Extract with per-chunk timeout
            extraction_start = time.perf_counter()
            rules = await asyncio.wait_for(
                temp_extractor.extract_from_text(
                    chunk.content,
                    source_anchor,
                ),
                timeout=self.chunk_timeout,
            )
            extraction_time = time.perf_counter() - extraction_start

            # Log extraction results before filtering
            logger.debug(
                "Chunk extraction completed",
                chunk_id=chunk.anchor.chunk_id,
                rules_before_filter=len(rules),
                extraction_time_seconds=round(extraction_time, 2),
                tokens_used=temp_extractor.total_tokens_used,
            )

            # Filter by confidence threshold
            filtered_rules = [r for r in rules if r.confidence_score >= confidence_threshold]
            tokens_used = temp_extractor.total_tokens_used
            
            # Log filtering results
            if len(filtered_rules) < len(rules):
                logger.info(
                    "Rules filtered by confidence threshold",
                    chunk_id=chunk.anchor.chunk_id,
                    rules_before_filter=len(rules),
                    rules_after_filter=len(filtered_rules),
                    confidence_threshold=confidence_threshold,
                    filtered_out=len(rules) - len(filtered_rules),
                )
            
            if filtered_rules:
                logger.info(
                    "Chunk extraction succeeded with rules",
                    chunk_id=chunk.anchor.chunk_id,
                    rules_extracted=len(filtered_rules),
                    rule_names=[r.name for r in filtered_rules],
                    tokens_used=tokens_used,
                    extraction_time_seconds=round(extraction_time, 2),
                )
            else:
                logger.debug(
                    "Chunk extraction completed but no rules extracted",
                    chunk_id=chunk.anchor.chunk_id,
                    rules_before_filter=len(rules),
                    rules_after_filter=0,
                    confidence_threshold=confidence_threshold,
                )

            return filtered_rules, tokens_used

        except asyncio.TimeoutError:
            logger.warning(
                "Chunk extraction timed out",
                chunk_id=chunk.anchor.chunk_id,
                timeout=self.chunk_timeout,
                chunk_preview=chunk.content[:200] if chunk.content else "<empty>",
            )
            return [], 0
        except Exception as e:
            logger.warning(
                "Chunk extraction failed",
                chunk_id=chunk.anchor.chunk_id,
                error=str(e),
                error_type=type(e).__name__,
                chunk_preview=chunk.content[:200] if chunk.content else "<empty>",
            )
            # Log full exception for debugging
            logger.debug(
                "Chunk extraction exception details",
                chunk_id=chunk.anchor.chunk_id,
                exc_info=True,
            )
            return [], 0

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

        # Analyze rules for common ambiguity patterns (synchronous, fast)
        new_ambiguities: list[AmbiguityItem] = []
        for rule in rules:
            ambiguities = self._analyze_rule_for_ambiguities(rule)
            new_ambiguities.extend(ambiguities)

        logger.info(
            "Ambiguity detection completed",
            ambiguities_found=len(new_ambiguities),
        )

        return {
            "status": "detecting_ambiguities",
            "ambiguities": list(existing_ambiguities) + new_ambiguities,
        }

    def _analyze_rule_for_ambiguities(
        self,
        rule: ExtractedRuleBase,
    ) -> list[AmbiguityItem]:
        """
        Analyze a single rule for potential ambiguities (synchronous for speed).
        
        This is a fast, synchronous operation that doesn't require async.
        """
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
        Run the full extraction workflow with timeout protection.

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
            "_extraction_start_time": start_time,  # Track start time for timeout checks
        }

        try:
            # Run the graph with overall timeout as safety net only
            # We prioritize complete results, so timeout is lenient (30 min)
            result = await asyncio.wait_for(
                self._graph.ainvoke(initial_state),
                timeout=self.max_extraction_time,
            )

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

            # Verify all chunks were processed
            total_chunks = len(chunks)
            processed_chunks = final_state.current_chunk_index
            if processed_chunks < total_chunks:
                logger.warning(
                    "Not all chunks were processed",
                    document_id=document_id,
                    processed_chunks=processed_chunks,
                    total_chunks=total_chunks,
                )

            logger.info(
                "Extraction agent completed",
                document_id=document_id,
                rules=len(final_state.extracted_rules),
                ambiguities=len(final_state.ambiguities),
                time_ms=round(final_state.processing_time_ms, 2),
                time_seconds=round(final_state.processing_time_ms / 1000, 1),
                chunks_processed=processed_chunks,
                total_chunks=total_chunks,
            )

            return final_state

        except asyncio.TimeoutError:
            processing_time = (time.perf_counter() - start_time) * 1000
            logger.error(
                "Extraction agent timed out (safety net limit exceeded)",
                document_id=document_id,
                time_limit=self.max_extraction_time,
                elapsed_seconds=round(processing_time / 1000, 1),
            )
            
            # Return failed state - this should rarely happen with 30 min limit
            return ExtractionState(
                document_id=document_id,
                chunks=chunks,
                status="failed",
                error_message=f"Extraction exceeded safety timeout of {self.max_extraction_time} seconds",
                processing_time_ms=processing_time,
            )

        except Exception as e:
            processing_time = (time.perf_counter() - start_time) * 1000
            logger.exception(
                "Extraction agent failed",
                document_id=document_id,
                error=str(e),
                elapsed_seconds=round(processing_time / 1000, 1),
            )
            return ExtractionState(
                document_id=document_id,
                chunks=chunks,
                status="failed",
                error_message=str(e),
                processing_time_ms=processing_time,
            )

