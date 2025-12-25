"""
State definitions for the LangGraph extraction agent.
"""

from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict

from pydantic import BaseModel

from models.rule import ExtractedRuleBase, SourceAnchorSchema
from services.document.chunker import DocumentChunk


class AmbiguityItem(BaseModel):
    """An ambiguity detected in the policy document."""

    ambiguity_type: str
    title: str
    description: str
    affected_text: str
    suggested_question: str
    input_type: str
    source_anchor: SourceAnchorSchema | None = None
    confidence_score: float = 0.8


class AgentState(TypedDict, total=False):
    """
    TypedDict state for the LangGraph extraction workflow.
    
    Using TypedDict for proper LangGraph compatibility.
    """

    # Document information
    document_id: str
    chunks: list[DocumentChunk]
    current_chunk_index: int

    # Extraction results - no reducer, managed manually
    extracted_rules: list[ExtractedRuleBase]
    ambiguities: list[AmbiguityItem]

    # Processing state
    status: str
    error_message: str | None

    # Metrics
    total_tokens: int
    processing_time_ms: float

    # Intermediate data
    parsed_content: dict[str, Any]
    context_summary: str

    # Configuration
    max_rules_per_chunk: int
    confidence_threshold: float


@dataclass
class ExtractionState:
    """
    Dataclass wrapper for extraction state for easier manipulation.
    
    This is the returned state from the agent (converted from TypedDict).
    """

    # Document information
    document_id: str
    chunks: list[DocumentChunk] = field(default_factory=list)
    current_chunk_index: int = 0

    # Extraction results
    extracted_rules: list[ExtractedRuleBase] = field(default_factory=list)
    ambiguities: list[AmbiguityItem] = field(default_factory=list)

    # Processing state
    status: Literal["pending", "parsing", "extracting", "detecting_ambiguities", "synthesizing", "completed", "failed"] = "pending"
    error_message: str | None = None

    # Metrics
    total_tokens: int = 0
    processing_time_ms: float = 0.0

    # Intermediate data
    parsed_content: dict[str, Any] = field(default_factory=dict)
    context_summary: str = ""

    # Configuration
    max_rules_per_chunk: int = 10
    confidence_threshold: float = 0.5

    def add_rule(self, rule: ExtractedRuleBase) -> None:
        """Add an extracted rule to the state."""
        self.extracted_rules.append(rule)

    def add_ambiguity(self, ambiguity: AmbiguityItem) -> None:
        """Add a detected ambiguity to the state."""
        self.ambiguities.append(ambiguity)

    def get_current_chunk(self) -> DocumentChunk | None:
        """Get the current chunk being processed."""
        if self.current_chunk_index < len(self.chunks):
            return self.chunks[self.current_chunk_index]
        return None

    def advance_to_next_chunk(self) -> bool:
        """Move to the next chunk. Returns True if there are more chunks."""
        self.current_chunk_index += 1
        return self.current_chunk_index < len(self.chunks)

    def to_dict(self) -> dict[str, Any]:
        """Convert state to dictionary for logging/serialization."""
        return {
            "document_id": self.document_id,
            "status": self.status,
            "chunks_processed": self.current_chunk_index,
            "total_chunks": len(self.chunks),
            "rules_extracted": len(self.extracted_rules),
            "ambiguities_found": len(self.ambiguities),
            "total_tokens": self.total_tokens,
            "processing_time_ms": self.processing_time_ms,
        }

