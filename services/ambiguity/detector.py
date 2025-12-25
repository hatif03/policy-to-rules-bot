"""
Ambiguity detection service using LLM and pattern matching.
"""

import json
import re
import uuid
from typing import Any

from config import get_logger
from models.ambiguity import (
    AMBIGUITY_TAXONOMY,
    AmbiguityCategory,
    AmbiguityDetection,
    AmbiguitySeverity,
    AmbiguityType,
    ResolutionInputType,
    ResolutionOption,
)
from models.rule import ExtractedRuleBase, SourceAnchorSchema
from services.ambiguity.prompts import AmbiguityPrompts
from services.llm.provider import LLMMessage, LLMProvider

logger = get_logger(__name__)


class AmbiguityDetector:
    """
    Detects ambiguities in policy text using LLM analysis and pattern matching.
    
    Combines:
    1. Rule-based pattern matching for common ambiguity patterns
    2. LLM-based analysis for semantic ambiguities
    """

    def __init__(
        self,
        llm_provider: LLMProvider | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.1,
    ) -> None:
        """
        Initialize the ambiguity detector.

        Args:
            llm_provider: Optional LLM provider for semantic analysis
            max_tokens: Maximum tokens for LLM response
            temperature: LLM temperature
        """
        self.llm = llm_provider
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._compile_patterns()

    def _compile_patterns(self) -> None:
        """Compile regex patterns from taxonomy."""
        self._patterns: dict[AmbiguityType, list[re.Pattern]] = {}

        for entry in AMBIGUITY_TAXONOMY:
            if entry.detection_patterns:
                compiled = [
                    re.compile(p, re.IGNORECASE)
                    for p in entry.detection_patterns
                ]
                self._patterns[entry.ambiguity_type] = compiled

    async def detect_in_text(
        self,
        text: str,
        source_anchor: SourceAnchorSchema | None = None,
        use_llm: bool = True,
    ) -> list[AmbiguityDetection]:
        """
        Detect ambiguities in a text passage.

        Args:
            text: Text to analyze
            source_anchor: Optional source location
            use_llm: Whether to use LLM for semantic analysis

        Returns:
            List of detected ambiguities
        """
        if not text.strip():
            return []

        ambiguities: list[AmbiguityDetection] = []

        # Pattern-based detection
        pattern_results = self._detect_with_patterns(text, source_anchor)
        ambiguities.extend(pattern_results)

        # LLM-based detection
        if use_llm and self.llm:
            llm_results = await self._detect_with_llm(text, source_anchor)
            # Deduplicate with pattern results
            llm_results = self._deduplicate(llm_results, ambiguities)
            ambiguities.extend(llm_results)

        logger.info(
            "Ambiguities detected",
            text_length=len(text),
            pattern_count=len(pattern_results),
            total_count=len(ambiguities),
        )

        return ambiguities

    def _detect_with_patterns(
        self,
        text: str,
        source_anchor: SourceAnchorSchema | None = None,
    ) -> list[AmbiguityDetection]:
        """Detect ambiguities using regex patterns."""
        ambiguities: list[AmbiguityDetection] = []

        for ambiguity_type, patterns in self._patterns.items():
            # Get taxonomy entry for this type
            taxonomy = next(
                (t for t in AMBIGUITY_TAXONOMY if t.ambiguity_type == ambiguity_type),
                None,
            )
            if not taxonomy:
                continue

            for pattern in patterns:
                for match in pattern.finditer(text):
                    # Get surrounding context
                    start = max(0, match.start() - 50)
                    end = min(len(text), match.end() + 50)
                    context = text[start:end]

                    # Generate question from template
                    try:
                        question = taxonomy.question_templates[0].format(
                            term=match.group(),
                            items=match.group(),  # Default fallback
                            entities=match.group(),  # Default fallback
                        )
                    except KeyError:
                        question = f"Please clarify: {match.group()}"

                    detection = AmbiguityDetection(
                        id=str(uuid.uuid4()),
                        ambiguity_type=ambiguity_type,
                        category=taxonomy.category,
                        severity=taxonomy.default_severity,
                        title=f"{taxonomy.name}: '{match.group()}'",
                        description=f"{taxonomy.description}. Found: '{match.group()}'",
                        affected_text=context.strip(),
                        source_anchor=source_anchor,
                        suggested_question=question,
                        input_type=taxonomy.default_input_type,
                        confidence_score=0.7,  # Pattern matches are fairly reliable
                    )
                    ambiguities.append(detection)

        return ambiguities

    async def _detect_with_llm(
        self,
        text: str,
        source_anchor: SourceAnchorSchema | None = None,
    ) -> list[AmbiguityDetection]:
        """Detect ambiguities using LLM analysis."""
        if not self.llm:
            return []

        messages = [
            LLMMessage(role="system", content=AmbiguityPrompts.SYSTEM_PROMPT),
            LLMMessage(
                role="user",
                content=AmbiguityPrompts.format_detection_prompt(text),
            ),
        ]

        try:
            response = await self.llm.complete(
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )

            return self._parse_llm_response(response.content, source_anchor)

        except Exception as e:
            logger.exception("LLM ambiguity detection failed", error=str(e))
            return []

    def _parse_llm_response(
        self,
        response: str,
        source_anchor: SourceAnchorSchema | None = None,
    ) -> list[AmbiguityDetection]:
        """Parse LLM response into AmbiguityDetection objects."""
        # Clean response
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
            logger.warning("Failed to parse LLM response as JSON", error=str(e))
            return []

        ambiguities_data = data.get("ambiguities", [])
        if not isinstance(ambiguities_data, list):
            return []

        results: list[AmbiguityDetection] = []

        for item in ambiguities_data:
            try:
                # Map string values to enums
                ambiguity_type = AmbiguityType(item.get("ambiguity_type", "undefined_term"))
                category = AmbiguityCategory(item.get("category", "terminology"))
                severity = AmbiguitySeverity(item.get("severity", "medium"))
                input_type = ResolutionInputType(item.get("input_type", "text"))

                # Parse options if present
                options = None
                if item.get("options"):
                    options = [
                        ResolutionOption(
                            value=opt.get("value", ""),
                            label=opt.get("label", ""),
                            description=opt.get("description"),
                        )
                        for opt in item["options"]
                    ]

                detection = AmbiguityDetection(
                    id=str(uuid.uuid4()),
                    ambiguity_type=ambiguity_type,
                    category=category,
                    severity=severity,
                    title=item.get("title", "Detected Ambiguity"),
                    description=item.get("description", ""),
                    affected_text=item.get("affected_text", ""),
                    source_anchor=source_anchor,
                    suggested_question=item.get("suggested_question", ""),
                    input_type=input_type,
                    options=options,
                    confidence_score=item.get("confidence_score", 0.8),
                    suggested_default=item.get("suggested_default"),
                )
                results.append(detection)

            except (ValueError, KeyError) as e:
                logger.debug(f"Skipping invalid ambiguity item: {e}")
                continue

        return results

    def _deduplicate(
        self,
        new_items: list[AmbiguityDetection],
        existing: list[AmbiguityDetection],
    ) -> list[AmbiguityDetection]:
        """Remove duplicates based on affected text and type."""
        existing_keys = {
            (a.ambiguity_type, a.affected_text[:50]) for a in existing
        }

        return [
            item
            for item in new_items
            if (item.ambiguity_type, item.affected_text[:50]) not in existing_keys
        ]

    async def detect_conflicts_in_rules(
        self,
        rules: list[ExtractedRuleBase],
    ) -> list[AmbiguityDetection]:
        """
        Detect conflicts between extracted rules.

        Args:
            rules: List of extracted rules to analyze

        Returns:
            List of conflict detections
        """
        if not self.llm or len(rules) < 2:
            return []

        # Convert rules to JSON for LLM analysis
        rules_json = json.dumps(
            [
                {
                    "id": f"rule-{i}",
                    "name": r.name,
                    "condition": r.condition or "",
                    "outputs": [o.model_dump() for o in r.outputs],
                }
                for i, r in enumerate(rules)
            ],
            indent=2,
        )

        messages = [
            LLMMessage(role="system", content=AmbiguityPrompts.SYSTEM_PROMPT),
            LLMMessage(
                role="user",
                content=AmbiguityPrompts.format_conflict_prompt(rules_json),
            ),
        ]

        try:
            response = await self.llm.complete(
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )

            return self._parse_conflict_response(response.content)

        except Exception as e:
            logger.exception("Conflict detection failed", error=str(e))
            return []

    def _parse_conflict_response(
        self,
        response: str,
    ) -> list[AmbiguityDetection]:
        """Parse conflict detection response."""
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
        except json.JSONDecodeError:
            return []

        conflicts = data.get("conflicts", [])
        results: list[AmbiguityDetection] = []

        for conflict in conflicts:
            try:
                severity_str = conflict.get("severity", "high")
                severity = AmbiguitySeverity(severity_str)

                detection = AmbiguityDetection(
                    id=str(uuid.uuid4()),
                    ambiguity_type=AmbiguityType.CONFLICTING_RULES,
                    category=AmbiguityCategory.LOGICAL,
                    severity=severity,
                    title=f"Rule Conflict: {conflict.get('rule1_id')} vs {conflict.get('rule2_id')}",
                    description=conflict.get("description", ""),
                    affected_text=f"Rules: {conflict.get('rule1_id')}, {conflict.get('rule2_id')}",
                    suggested_question=conflict.get(
                        "suggested_resolution",
                        "Which rule should take precedence?",
                    ),
                    input_type=ResolutionInputType.ENUM,
                    confidence_score=0.9,
                    related_rule_ids=[
                        conflict.get("rule1_id", ""),
                        conflict.get("rule2_id", ""),
                    ],
                )
                results.append(detection)
            except (ValueError, KeyError):
                continue

        return results

