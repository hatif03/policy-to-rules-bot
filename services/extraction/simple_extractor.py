"""
Simple rule extractor using structured LLM output.
Provides basic rule extraction without multi-step agent workflow.
"""

import json
import time
from typing import Any

from config import get_logger
from models.rule import (
    Calculation,
    Condition,
    ConditionOperator,
    DataType,
    ExtractedRuleBase,
    RuleInput,
    RuleOutput,
    SourceAnchorSchema,
)
from services.document.chunker import DocumentChunk
from services.extraction.prompts import ExtractionPrompts
from services.llm.provider import LLMMessage, LLMProvider, LLMResponse

logger = get_logger(__name__)


class SimpleRuleExtractor:
    """
    Simple rule extractor using LLM with structured output.
    
    Extracts rules from document chunks using a single LLM call per chunk.
    For more complex extraction, use the LangGraph agent in Increment 12.
    """

    def __init__(
        self,
        llm_provider: LLMProvider,
        max_tokens: int = 4096,
        temperature: float = 0.1,
    ) -> None:
        """
        Initialize the rule extractor.

        Args:
            llm_provider: LLM provider instance
            max_tokens: Maximum tokens for LLM response
            temperature: LLM temperature (lower = more deterministic)
        """
        self.llm = llm_provider
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._total_tokens = 0
        self._last_processing_time: float = 0.0

    async def extract_from_text(
        self,
        text: str,
        source_anchor: SourceAnchorSchema | None = None,
    ) -> list[ExtractedRuleBase]:
        """
        Extract rules from a text passage.

        Args:
            text: Text to extract rules from
            source_anchor: Optional source anchor information

        Returns:
            List of extracted rules
        """
        if not text.strip():
            return []

        start_time = time.perf_counter()

        # Prepare messages
        messages = [
            LLMMessage(role="system", content=ExtractionPrompts.SYSTEM_PROMPT),
            LLMMessage(
                role="user",
                content=ExtractionPrompts.format_extraction_prompt(text),
            ),
        ]

        try:
            # Call LLM with retry logic for rate limits
            from services.llm.utils.retry import retry_with_backoff
            
            async def call_llm():
                return await self.llm.complete(
                    messages=messages,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                )
            
            # Retry with exponential backoff for rate limits and transient errors
            response = await retry_with_backoff(
                call_llm,
                max_retries=3,
                initial_delay=2.0,
                max_delay=60.0,
                retryable_status_codes={429, 503, 502, 500},
            )

            self._total_tokens += response.total_tokens

            # Parse response
            rules = self._parse_extraction_response(response.content, source_anchor)

            self._last_processing_time = (time.perf_counter() - start_time) * 1000
            logger.info(
                "Rules extracted from text",
                rule_count=len(rules),
                tokens=response.total_tokens,
                elapsed_ms=round(self._last_processing_time, 2),
                text_length=len(text),
            )

            return rules

        except Exception as e:
            error_type = type(e).__name__
            error_msg = str(e)
            
            # Enhanced error logging
            logger.error(
                "Rule extraction failed",
                error=error_msg,
                error_type=error_type,
                text_length=len(text),
                text_preview=text[:200] if text else "<empty>",
                has_source_anchor=source_anchor is not None,
            )
            
            # Log specific rate limit information
            if hasattr(e, 'response') and hasattr(e.response, 'status_code'):
                status_code = e.response.status_code
                if status_code == 429:
                    logger.error(
                        "Rate limit exceeded during rule extraction",
                        status_code=status_code,
                        hint="Consider using a local LLM provider (Ollama/vLLM) to avoid rate limits",
                    )
            
            return []

    async def extract_from_chunk(
        self,
        chunk: DocumentChunk,
    ) -> list[ExtractedRuleBase]:
        """
        Extract rules from a document chunk.

        Args:
            chunk: Document chunk to extract from

        Returns:
            List of extracted rules
        """
        source_anchor = SourceAnchorSchema(
            document_id=chunk.anchor.document_id,
            chunk_ids=[chunk.anchor.chunk_id],
            pages=[chunk.anchor.page_start] if chunk.anchor.page_start else [],
            paragraphs=(
                [chunk.anchor.paragraph_start] if chunk.anchor.paragraph_start else []
            ),
            tables=[chunk.anchor.table_index] if chunk.anchor.table_index else [],
        )

        return await self.extract_from_text(chunk.content, source_anchor)

    async def extract_from_chunks(
        self,
        chunks: list[DocumentChunk],
    ) -> list[ExtractedRuleBase]:
        """
        Extract rules from multiple document chunks.

        Args:
            chunks: List of document chunks

        Returns:
            All extracted rules with deduplication
        """
        if not chunks:
            logger.warning("No chunks provided for rule extraction")
            return []
        
        logger.info(
            "Starting rule extraction from chunks",
            total_chunks=len(chunks),
            chunk_types=[chunk.chunk_type for chunk in chunks[:5]],
        )
        
        all_rules: list[ExtractedRuleBase] = []
        seen_names: set[str] = set()
        successful_chunks = 0
        failed_chunks = 0

        for i, chunk in enumerate(chunks, 1):
            logger.debug(
                "Processing chunk for rule extraction",
                chunk_index=i,
                total_chunks=len(chunks),
                chunk_type=chunk.chunk_type,
                chunk_length=len(chunk.content),
                chunk_preview=chunk.content[:100] + "..." if len(chunk.content) > 100 else chunk.content,
            )
            
            try:
                rules = await self.extract_from_chunk(chunk)
                successful_chunks += 1

                # Basic deduplication by name
                new_rules = 0
                for rule in rules:
                    if rule.name not in seen_names:
                        all_rules.append(rule)
                        seen_names.add(rule.name)
                        new_rules += 1
                    else:
                        logger.debug(f"Skipping duplicate rule: {rule.name}")

                if new_rules > 0:
                    logger.info(
                        "Chunk processed successfully",
                        chunk_index=i,
                        rules_extracted=new_rules,
                        total_rules_so_far=len(all_rules),
                    )
                else:
                    logger.debug(
                        "No new rules extracted from chunk",
                        chunk_index=i,
                    )
                    
            except Exception as e:
                failed_chunks += 1
                logger.error(
                    "Failed to extract rules from chunk",
                    chunk_index=i,
                    error=str(e),
                    error_type=type(e).__name__,
                )
                continue

        logger.info(
            "Rule extraction from chunks completed",
            total_chunks=len(chunks),
            successful_chunks=successful_chunks,
            failed_chunks=failed_chunks,
            total_rules_extracted=len(all_rules),
            unique_rule_names=list(seen_names)[:10],  # Show first 10 rule names
        )

        return all_rules

    def _parse_extraction_response(
        self,
        response: str,
        source_anchor: SourceAnchorSchema | None = None,
    ) -> list[ExtractedRuleBase]:
        """
        Parse LLM response into structured rules.

        Args:
            response: LLM response text
            source_anchor: Source anchor to attach to rules

        Returns:
            List of parsed rules
        """
        # Clean response (remove markdown code blocks if present)
        response = response.strip()
        if response.startswith("```json"):
            response = response[7:]
        if response.startswith("```"):
            response = response[3:]
        if response.endswith("```"):
            response = response[:-3]
        response = response.strip()

        try:
            data = json.loads(response)
        except json.JSONDecodeError as e:
            # Log the actual response for debugging
            logger.warning(
                "Failed to parse LLM response as JSON",
                error=str(e),
                response_preview=response[:500] if response else "<empty>",
            )
            return []

        rules_data = data.get("rules", [])
        if not isinstance(rules_data, list):
            logger.warning("Response does not contain rules array")
            return []

        rules: list[ExtractedRuleBase] = []

        for rule_data in rules_data:
            try:
                rule = self._parse_single_rule(rule_data, source_anchor)
                if rule:
                    rules.append(rule)
            except Exception as e:
                logger.warning(
                    "Failed to parse rule",
                    error=str(e),
                    rule_data=rule_data,
                )
                continue

        return rules

    def _parse_single_rule(
        self,
        data: dict[str, Any],
        source_anchor: SourceAnchorSchema | None = None,
    ) -> ExtractedRuleBase | None:
        """Parse a single rule from response data."""
        if not data.get("name"):
            return None

        # Parse inputs
        inputs = []
        for inp_data in data.get("inputs", []):
            try:
                inputs.append(
                    RuleInput(
                        name=inp_data.get("name", ""),
                        description=inp_data.get("description"),
                        data_type=DataType(inp_data.get("data_type", "string")),
                        required=inp_data.get("required", True),
                        default_value=inp_data.get("default_value"),
                        constraints=inp_data.get("constraints"),
                        source_text=inp_data.get("source_text"),
                    )
                )
            except (ValueError, KeyError) as e:
                logger.debug(f"Skipping invalid input: {e}")
                continue

        # Parse outputs
        outputs = []
        for out_data in data.get("outputs", []):
            try:
                outputs.append(
                    RuleOutput(
                        name=out_data.get("name", ""),
                        description=out_data.get("description"),
                        data_type=DataType(out_data.get("data_type", "string")),
                        possible_values=out_data.get("possible_values"),
                        source_text=out_data.get("source_text"),
                    )
                )
            except (ValueError, KeyError) as e:
                logger.debug(f"Skipping invalid output: {e}")
                continue

        # Parse conditions
        conditions = []
        for cond_data in data.get("conditions", []):
            try:
                conditions.append(
                    Condition(
                        variable=cond_data.get("variable", ""),
                        operator=ConditionOperator(
                            cond_data.get("operator", "equals")
                        ),
                        value=cond_data.get("value"),
                        value2=cond_data.get("value2"),
                    )
                )
            except (ValueError, KeyError) as e:
                logger.debug(f"Skipping invalid condition: {e}")
                continue

        # Parse calculations
        calculations = []
        for calc_data in data.get("calculations", []):
            try:
                calculations.append(
                    Calculation(
                        output_variable=calc_data.get("output_variable", ""),
                        expression=calc_data.get("expression", ""),
                        description=calc_data.get("description"),
                        source_text=calc_data.get("source_text"),
                    )
                )
            except (ValueError, KeyError) as e:
                logger.debug(f"Skipping invalid calculation: {e}")
                continue

        # Build source anchors list
        source_anchors = []
        if source_anchor:
            source_anchors.append(source_anchor)

        return ExtractedRuleBase(
            name=data.get("name", "Unnamed Rule"),
            description=data.get("description"),
            inputs=inputs,
            outputs=outputs,
            conditions=conditions if conditions else None,
            calculations=calculations if calculations else None,
            source_anchors=source_anchors,
            confidence_score=data.get("confidence_score", 0.8),
        )

    @property
    def total_tokens_used(self) -> int:
        """Get total tokens used in extraction."""
        return self._total_tokens

    def reset_token_count(self) -> None:
        """Reset token counter."""
        self._total_tokens = 0

