"""
Question generation service for ambiguity resolution.
"""

import json
from typing import Any

from config import get_logger
from models.ambiguity import (
    AMBIGUITY_TAXONOMY,
    AmbiguityDetection,
    AmbiguityType,
    ResolutionInputType,
    ResolutionOption,
    get_taxonomy_for_type,
)
from services.ambiguity.prompts import AmbiguityPrompts
from services.llm.provider import LLMMessage, LLMProvider

logger = get_logger(__name__)


class GeneratedQuestion:
    """A generated question for SME resolution."""

    def __init__(
        self,
        ambiguity_id: str,
        question: str,
        context: str,
        expected_format: str,
        input_type: ResolutionInputType,
        options: list[ResolutionOption] | None = None,
    ) -> None:
        self.ambiguity_id = ambiguity_id
        self.question = question
        self.context = context
        self.expected_format = expected_format
        self.input_type = input_type
        self.options = options or []

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "ambiguity_id": self.ambiguity_id,
            "question": self.question,
            "context": self.context,
            "expected_format": self.expected_format,
            "input_type": self.input_type.value,
            "options": [
                {"value": o.value, "label": o.label, "description": o.description}
                for o in self.options
            ],
        }


class QuestionGenerator:
    """
    Generates clarifying questions for ambiguity resolution.
    
    Can use:
    1. Template-based generation from taxonomy
    2. LLM-based generation for more natural questions
    """

    def __init__(
        self,
        llm_provider: LLMProvider | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> None:
        """
        Initialize the question generator.

        Args:
            llm_provider: Optional LLM for enhanced question generation
            max_tokens: Maximum tokens for LLM response
            temperature: LLM temperature
        """
        self.llm = llm_provider
        self.max_tokens = max_tokens
        self.temperature = temperature

    def generate_from_template(
        self,
        ambiguity: AmbiguityDetection,
    ) -> GeneratedQuestion:
        """
        Generate a question using taxonomy templates.

        Args:
            ambiguity: The ambiguity to generate a question for

        Returns:
            Generated question
        """
        taxonomy = get_taxonomy_for_type(ambiguity.ambiguity_type)

        if taxonomy and taxonomy.question_templates:
            # Use the first template, formatting with available context
            template = taxonomy.question_templates[0]
            question = template.format(
                term=self._extract_key_term(ambiguity.affected_text),
                items=self._extract_list_context(ambiguity.affected_text),
                entities=self._extract_entities(ambiguity.affected_text),
                rule1=ambiguity.related_rule_ids[0] if ambiguity.related_rule_ids else "Rule A",
                rule2=ambiguity.related_rule_ids[1] if len(ambiguity.related_rule_ids) > 1 else "Rule B",
            )
        else:
            question = ambiguity.suggested_question

        return GeneratedQuestion(
            ambiguity_id=ambiguity.id,
            question=question,
            context=f"Found in: {ambiguity.affected_text[:100]}...",
            expected_format=self._get_format_description(ambiguity.input_type),
            input_type=ambiguity.input_type,
            options=ambiguity.options,
        )

    async def generate_with_llm(
        self,
        ambiguity: AmbiguityDetection,
    ) -> GeneratedQuestion:
        """
        Generate a question using LLM for more natural phrasing.

        Args:
            ambiguity: The ambiguity to generate a question for

        Returns:
            Generated question
        """
        if not self.llm:
            return self.generate_from_template(ambiguity)

        messages = [
            LLMMessage(
                role="system",
                content="You are an expert at creating clear, professional questions for business analysts to resolve policy ambiguities.",
            ),
            LLMMessage(
                role="user",
                content=AmbiguityPrompts.format_question_prompt(
                    ambiguity_type=ambiguity.ambiguity_type.value,
                    category=ambiguity.category.value,
                    affected_text=ambiguity.affected_text,
                    description=ambiguity.description,
                ),
            ),
        ]

        try:
            response = await self.llm.complete(
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )

            return self._parse_llm_question(ambiguity, response.content)

        except Exception as e:
            logger.exception("LLM question generation failed", error=str(e))
            return self.generate_from_template(ambiguity)

    def _parse_llm_question(
        self,
        ambiguity: AmbiguityDetection,
        response: str,
    ) -> GeneratedQuestion:
        """Parse LLM response into GeneratedQuestion."""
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

            options = None
            if data.get("options"):
                options = [
                    ResolutionOption(
                        value=str(opt) if isinstance(opt, str) else opt.get("value", str(opt)),
                        label=str(opt) if isinstance(opt, str) else opt.get("label", str(opt)),
                        description=None if isinstance(opt, str) else opt.get("description"),
                    )
                    for opt in data["options"]
                ]

            return GeneratedQuestion(
                ambiguity_id=ambiguity.id,
                question=data.get("question", ambiguity.suggested_question),
                context=data.get("context", ambiguity.affected_text[:100]),
                expected_format=data.get(
                    "expected_format",
                    self._get_format_description(ambiguity.input_type),
                ),
                input_type=ambiguity.input_type,
                options=options or ambiguity.options,
            )

        except json.JSONDecodeError:
            logger.warning("Failed to parse LLM question response")
            return self.generate_from_template(ambiguity)

    def generate_batch(
        self,
        ambiguities: list[AmbiguityDetection],
        prioritize_by_severity: bool = True,
    ) -> list[GeneratedQuestion]:
        """
        Generate questions for multiple ambiguities.

        Args:
            ambiguities: List of ambiguities
            prioritize_by_severity: Sort by severity if True

        Returns:
            List of generated questions
        """
        if prioritize_by_severity:
            # Sort by severity (critical first)
            severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
            ambiguities = sorted(
                ambiguities,
                key=lambda a: severity_order.get(a.severity.value, 4),
            )

        return [self.generate_from_template(amb) for amb in ambiguities]

    async def generate_batch_with_llm(
        self,
        ambiguities: list[AmbiguityDetection],
        prioritize_by_severity: bool = True,
    ) -> list[GeneratedQuestion]:
        """
        Generate questions for multiple ambiguities using LLM.

        Args:
            ambiguities: List of ambiguities
            prioritize_by_severity: Sort by severity if True

        Returns:
            List of generated questions
        """
        if prioritize_by_severity:
            severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
            ambiguities = sorted(
                ambiguities,
                key=lambda a: severity_order.get(a.severity.value, 4),
            )

        results = []
        for amb in ambiguities:
            question = await self.generate_with_llm(amb)
            results.append(question)

        return results

    def _extract_key_term(self, text: str) -> str:
        """Extract the key term from affected text."""
        # Return first few words or the whole text if short
        words = text.split()[:5]
        return " ".join(words)

    def _extract_list_context(self, text: str) -> str:
        """Extract list context for incomplete enumeration."""
        # Look for common list patterns
        if "," in text:
            items = text.split(",")
            return items[0].strip() + "s" if items else "items"
        return "items"

    def _extract_entities(self, text: str) -> str:
        """Extract entity references."""
        # Common entity patterns
        entity_patterns = [
            "customers",
            "accounts",
            "transactions",
            "users",
            "applicants",
            "members",
        ]
        text_lower = text.lower()
        for entity in entity_patterns:
            if entity in text_lower:
                return entity
        return "entities"

    def _get_format_description(self, input_type: ResolutionInputType) -> str:
        """Get description of expected answer format."""
        formats = {
            ResolutionInputType.BOOLEAN: "Please answer Yes or No",
            ResolutionInputType.NUMERIC: "Please provide a specific number",
            ResolutionInputType.ENUM: "Please select from the provided options",
            ResolutionInputType.TEXT: "Please provide a detailed explanation",
            ResolutionInputType.DATE: "Please specify a date (YYYY-MM-DD)",
            ResolutionInputType.RANGE: "Please provide minimum and maximum values",
        }
        return formats.get(input_type, "Please provide your answer")


def format_questions_for_display(
    questions: list[GeneratedQuestion],
) -> str:
    """
    Format questions for display to SME.

    Args:
        questions: List of generated questions

    Returns:
        Formatted string for display
    """
    lines = ["=" * 60, "AMBIGUITY RESOLUTION QUESTIONS", "=" * 60, ""]

    for i, q in enumerate(questions, 1):
        lines.append(f"Question {i}:")
        lines.append(f"  {q.question}")
        lines.append(f"  Context: {q.context}")
        lines.append(f"  Expected: {q.expected_format}")

        if q.options:
            lines.append("  Options:")
            for opt in q.options:
                lines.append(f"    - {opt.label}: {opt.description or opt.value}")

        lines.append("")

    return "\n".join(lines)

