"""
Tool definitions for the LangGraph extraction agent.
"""

from typing import Any

from langchain_core.tools import tool

from config import get_logger
from models.rule import DataType, RuleInput, RuleOutput

logger = get_logger(__name__)


@tool
def extract_input_variable(
    name: str,
    description: str,
    data_type: str,
    required: bool = True,
    constraints: dict | None = None,
    source_text: str | None = None,
) -> dict:
    """
    Extract an input variable from the policy document.
    
    Args:
        name: Variable name in camelCase
        description: Description of what the input represents
        data_type: One of: string, number, boolean, date, datetime, list, object
        required: Whether the input is required
        constraints: Optional constraints like min, max, pattern
        source_text: The original text this was extracted from
    
    Returns:
        Dictionary representing the extracted input
    """
    try:
        input_var = RuleInput(
            name=name,
            description=description,
            data_type=DataType(data_type),
            required=required,
            constraints=constraints,
            source_text=source_text,
        )
        logger.debug(f"Extracted input variable: {name}")
        return input_var.model_dump()
    except Exception as e:
        logger.warning(f"Failed to extract input variable: {e}")
        return {"error": str(e)}


@tool
def extract_output_variable(
    name: str,
    description: str,
    data_type: str,
    possible_values: list | None = None,
    source_text: str | None = None,
) -> dict:
    """
    Extract an output variable from the policy document.
    
    Args:
        name: Variable name in camelCase
        description: Description of what the output represents
        data_type: One of: string, number, boolean, date, datetime, list, object
        possible_values: Optional list of possible values for enumerated outputs
        source_text: The original text this was extracted from
    
    Returns:
        Dictionary representing the extracted output
    """
    try:
        output_var = RuleOutput(
            name=name,
            description=description,
            data_type=DataType(data_type),
            possible_values=possible_values,
            source_text=source_text,
        )
        logger.debug(f"Extracted output variable: {name}")
        return output_var.model_dump()
    except Exception as e:
        logger.warning(f"Failed to extract output variable: {e}")
        return {"error": str(e)}


@tool
def flag_ambiguity(
    ambiguity_type: str,
    title: str,
    description: str,
    affected_text: str,
    suggested_question: str,
    input_type: str = "free-text",
) -> dict:
    """
    Flag an ambiguity found in the policy document for SME review.
    
    Args:
        ambiguity_type: Type of ambiguity (undefined_variable, vague_quantifier, 
            missing_threshold, conflicting_statements, temporal_gap, etc.)
        title: Short title for the ambiguity
        description: Detailed description of the ambiguity
        affected_text: The text containing the ambiguity
        suggested_question: Question to ask SME for resolution
        input_type: Type of input expected (boolean, numeric, enum, free-text)
    
    Returns:
        Dictionary representing the flagged ambiguity
    """
    from services.extraction.state import AmbiguityItem

    try:
        ambiguity = AmbiguityItem(
            ambiguity_type=ambiguity_type,
            title=title,
            description=description,
            affected_text=affected_text,
            suggested_question=suggested_question,
            input_type=input_type,
        )
        logger.debug(f"Flagged ambiguity: {title}")
        return ambiguity.model_dump()
    except Exception as e:
        logger.warning(f"Failed to flag ambiguity: {e}")
        return {"error": str(e)}


@tool
def search_related_content(
    query: str,
    max_results: int = 5,
) -> list[dict]:
    """
    Search for related content in the document using semantic search.
    
    Args:
        query: Search query
        max_results: Maximum number of results to return
    
    Returns:
        List of relevant text passages with their locations
    """
    # This is a placeholder - actual implementation would use vector store
    logger.debug(f"Searching for: {query}")
    return [{"content": "Placeholder - implement with vector store", "relevance": 0.0}]


@tool
def validate_data_type(value: str, expected_type: str) -> dict:
    """
    Validate that a value matches the expected data type.
    
    Args:
        value: The value to validate
        expected_type: Expected type (string, number, boolean, date, etc.)
    
    Returns:
        Dictionary with validation result
    """
    type_validators = {
        "string": lambda v: isinstance(v, str),
        "number": lambda v: v.replace(".", "").replace("-", "").isdigit(),
        "boolean": lambda v: v.lower() in ["true", "false", "yes", "no"],
        "date": lambda v: len(v) >= 8,  # Simplified check
    }

    validator = type_validators.get(expected_type, lambda v: True)
    is_valid = validator(value)

    return {
        "value": value,
        "expected_type": expected_type,
        "is_valid": is_valid,
    }


# List of all available tools
EXTRACTION_TOOLS = [
    extract_input_variable,
    extract_output_variable,
    flag_ambiguity,
    search_related_content,
    validate_data_type,
]

