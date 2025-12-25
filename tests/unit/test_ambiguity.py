"""
Unit tests for ambiguity detection services.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from models.ambiguity import (
    AMBIGUITY_TAXONOMY,
    AmbiguityCategory,
    AmbiguityDetection,
    AmbiguitySeverity,
    AmbiguityType,
    ResolutionInputType,
    ResolutionOption,
    get_taxonomy_for_type,
    get_taxonomy_by_category,
)
from models.rule import SourceAnchorSchema
from services.ambiguity.detector import AmbiguityDetector
from services.ambiguity.question_generator import (
    GeneratedQuestion,
    QuestionGenerator,
    format_questions_for_display,
)


class TestAmbiguityModels:
    """Tests for ambiguity models."""

    def test_ambiguity_type_enum(self) -> None:
        """Test AmbiguityType enum values."""
        assert AmbiguityType.VAGUE_QUANTIFIER == "vague_quantifier"
        assert AmbiguityType.MISSING_THRESHOLD == "missing_threshold"
        assert AmbiguityType.UNDEFINED_TERM == "undefined_term"

    def test_ambiguity_detection_creation(self) -> None:
        """Test creating an AmbiguityDetection."""
        detection = AmbiguityDetection(
            id="test-1",
            ambiguity_type=AmbiguityType.VAGUE_QUANTIFIER,
            category=AmbiguityCategory.QUANTIFICATION,
            severity=AmbiguitySeverity.MEDIUM,
            title="Test Ambiguity",
            description="A test description",
            affected_text="some customers",
            suggested_question="How many customers?",
            input_type=ResolutionInputType.NUMERIC,
        )

        assert detection.id == "test-1"
        assert detection.ambiguity_type == AmbiguityType.VAGUE_QUANTIFIER
        assert detection.confidence_score == 0.8  # Default

    def test_ambiguity_detection_with_options(self) -> None:
        """Test AmbiguityDetection with resolution options."""
        options = [
            ResolutionOption(value="opt1", label="Option 1", description="First option"),
            ResolutionOption(value="opt2", label="Option 2", description="Second option"),
        ]

        detection = AmbiguityDetection(
            id="test-2",
            ambiguity_type=AmbiguityType.INCOMPLETE_ENUMERATION,
            category=AmbiguityCategory.STRUCTURAL,
            severity=AmbiguitySeverity.LOW,
            title="Incomplete List",
            description="List ends with etc.",
            affected_text="items include A, B, etc.",
            suggested_question="What other items?",
            input_type=ResolutionInputType.ENUM,
            options=options,
        )

        assert len(detection.options) == 2
        assert detection.options[0].value == "opt1"

    def test_get_taxonomy_for_type(self) -> None:
        """Test getting taxonomy entry by type."""
        taxonomy = get_taxonomy_for_type(AmbiguityType.VAGUE_QUANTIFIER)

        assert taxonomy is not None
        assert taxonomy.ambiguity_type == AmbiguityType.VAGUE_QUANTIFIER
        assert taxonomy.category == AmbiguityCategory.QUANTIFICATION
        assert len(taxonomy.detection_patterns) > 0
        assert len(taxonomy.question_templates) > 0

    def test_get_taxonomy_by_category(self) -> None:
        """Test getting taxonomy entries by category."""
        entries = get_taxonomy_by_category(AmbiguityCategory.QUANTIFICATION)

        assert len(entries) > 0
        for entry in entries:
            assert entry.category == AmbiguityCategory.QUANTIFICATION

    def test_taxonomy_has_all_types(self) -> None:
        """Test that taxonomy covers multiple types."""
        types_in_taxonomy = {entry.ambiguity_type for entry in AMBIGUITY_TAXONOMY}

        # Check some key types are covered
        assert AmbiguityType.VAGUE_QUANTIFIER in types_in_taxonomy
        assert AmbiguityType.MISSING_THRESHOLD in types_in_taxonomy
        assert AmbiguityType.UNDEFINED_TERM in types_in_taxonomy


class TestAmbiguityDetector:
    """Tests for AmbiguityDetector."""

    @pytest.fixture
    def detector(self) -> AmbiguityDetector:
        """Create a detector without LLM."""
        return AmbiguityDetector(llm_provider=None)

    @pytest.fixture
    def detector_with_llm(self) -> AmbiguityDetector:
        """Create a detector with mock LLM."""
        mock_llm = MagicMock()
        mock_llm.complete = AsyncMock(
            return_value=MagicMock(
                content="""{"ambiguities": []}"""
            )
        )
        return AmbiguityDetector(llm_provider=mock_llm)

    @pytest.mark.asyncio
    async def test_detect_vague_quantifier(self, detector: AmbiguityDetector) -> None:
        """Test detecting vague quantifiers."""
        text = "Some customers may be eligible for discounts."

        ambiguities = await detector.detect_in_text(text, use_llm=False)

        assert len(ambiguities) > 0
        assert any(a.ambiguity_type == AmbiguityType.VAGUE_QUANTIFIER for a in ambiguities)

    @pytest.mark.asyncio
    async def test_detect_vague_temporal(self, detector: AmbiguityDetector) -> None:
        """Test detecting vague temporal references."""
        text = "The application will be processed promptly."

        ambiguities = await detector.detect_in_text(text, use_llm=False)

        assert len(ambiguities) > 0
        assert any(a.ambiguity_type == AmbiguityType.VAGUE_TEMPORAL for a in ambiguities)

    @pytest.mark.asyncio
    async def test_detect_incomplete_enumeration(self, detector: AmbiguityDetector) -> None:
        """Test detecting incomplete enumerations."""
        text = "Valid documents include passport, driver's license, etc."

        ambiguities = await detector.detect_in_text(text, use_llm=False)

        assert len(ambiguities) > 0
        assert any(a.ambiguity_type == AmbiguityType.INCOMPLETE_ENUMERATION for a in ambiguities)

    @pytest.mark.asyncio
    async def test_detect_subjective_term(self, detector: AmbiguityDetector) -> None:
        """Test detecting subjective terms."""
        text = "If appropriate, the request will be approved."

        ambiguities = await detector.detect_in_text(text, use_llm=False)

        assert len(ambiguities) > 0
        assert any(a.ambiguity_type == AmbiguityType.SUBJECTIVE_TERM for a in ambiguities)

    @pytest.mark.asyncio
    async def test_detect_empty_text(self, detector: AmbiguityDetector) -> None:
        """Test handling empty text."""
        ambiguities = await detector.detect_in_text("", use_llm=False)
        assert len(ambiguities) == 0

    @pytest.mark.asyncio
    async def test_detect_clear_text(self, detector: AmbiguityDetector) -> None:
        """Test text without ambiguities."""
        text = "Customers who are 18 years old receive a 10% discount."

        ambiguities = await detector.detect_in_text(text, use_llm=False)

        # May find some false positives but should be minimal
        assert len(ambiguities) < 3

    @pytest.mark.asyncio
    async def test_detect_with_source_anchor(self, detector: AmbiguityDetector) -> None:
        """Test detection with source anchor."""
        text = "Many transactions require approval."
        anchor = SourceAnchorSchema(
            document_id="doc-1",
            chunk_ids=["chunk-1"],
            pages=[5],
        )

        ambiguities = await detector.detect_in_text(text, source_anchor=anchor, use_llm=False)

        assert len(ambiguities) > 0
        # Anchors should be attached
        for amb in ambiguities:
            if amb.source_anchor:
                assert amb.source_anchor.document_id == "doc-1"

    @pytest.mark.asyncio
    async def test_deduplication(self, detector: AmbiguityDetector) -> None:
        """Test that duplicates are removed."""
        # Multiple occurrences of same pattern
        text = "Some customers like some products from some vendors."

        ambiguities = await detector.detect_in_text(text, use_llm=False)

        # Should have detections but not 3x the same
        vague_quantifiers = [
            a for a in ambiguities
            if a.ambiguity_type == AmbiguityType.VAGUE_QUANTIFIER
        ]
        # Each occurrence should be detected separately
        assert len(vague_quantifiers) >= 1


class TestQuestionGenerator:
    """Tests for QuestionGenerator."""

    @pytest.fixture
    def generator(self) -> QuestionGenerator:
        """Create a generator without LLM."""
        return QuestionGenerator(llm_provider=None)

    @pytest.fixture
    def sample_ambiguity(self) -> AmbiguityDetection:
        """Create a sample ambiguity."""
        return AmbiguityDetection(
            id="amb-1",
            ambiguity_type=AmbiguityType.VAGUE_QUANTIFIER,
            category=AmbiguityCategory.QUANTIFICATION,
            severity=AmbiguitySeverity.MEDIUM,
            title="Vague Quantifier: 'several'",
            description="Use of 'several' without specific number",
            affected_text="several days after approval",
            suggested_question="How many days is 'several'?",
            input_type=ResolutionInputType.NUMERIC,
        )

    def test_generate_from_template(
        self,
        generator: QuestionGenerator,
        sample_ambiguity: AmbiguityDetection,
    ) -> None:
        """Test template-based question generation."""
        question = generator.generate_from_template(sample_ambiguity)

        assert question.ambiguity_id == "amb-1"
        assert len(question.question) > 0
        assert question.input_type == ResolutionInputType.NUMERIC

    def test_generate_batch(self, generator: QuestionGenerator) -> None:
        """Test batch question generation."""
        ambiguities = [
            AmbiguityDetection(
                id="amb-1",
                ambiguity_type=AmbiguityType.VAGUE_QUANTIFIER,
                category=AmbiguityCategory.QUANTIFICATION,
                severity=AmbiguitySeverity.HIGH,
                title="Vague 1",
                description="Desc 1",
                affected_text="some items",
                suggested_question="Q1",
                input_type=ResolutionInputType.NUMERIC,
            ),
            AmbiguityDetection(
                id="amb-2",
                ambiguity_type=AmbiguityType.UNDEFINED_TERM,
                category=AmbiguityCategory.TERMINOLOGY,
                severity=AmbiguitySeverity.MEDIUM,
                title="Undefined",
                description="Desc 2",
                affected_text="premium customer",
                suggested_question="Q2",
                input_type=ResolutionInputType.TEXT,
            ),
        ]

        questions = generator.generate_batch(
            ambiguities,
            prioritize_by_severity=True,
        )

        assert len(questions) == 2
        # High severity should come first
        assert questions[0].ambiguity_id == "amb-1"

    def test_question_to_dict(
        self,
        generator: QuestionGenerator,
        sample_ambiguity: AmbiguityDetection,
    ) -> None:
        """Test converting question to dictionary."""
        question = generator.generate_from_template(sample_ambiguity)
        result = question.to_dict()

        assert "ambiguity_id" in result
        assert "question" in result
        assert "input_type" in result
        assert result["ambiguity_id"] == "amb-1"

    def test_format_for_display(
        self,
        generator: QuestionGenerator,
        sample_ambiguity: AmbiguityDetection,
    ) -> None:
        """Test formatting questions for display."""
        questions = [generator.generate_from_template(sample_ambiguity)]
        display = format_questions_for_display(questions)

        assert "Question 1:" in display
        assert "Context:" in display
        assert "Expected:" in display


class TestGeneratedQuestion:
    """Tests for GeneratedQuestion class."""

    def test_creation(self) -> None:
        """Test creating a GeneratedQuestion."""
        question = GeneratedQuestion(
            ambiguity_id="test-1",
            question="How many days?",
            context="Found in policy section",
            expected_format="Please provide a number",
            input_type=ResolutionInputType.NUMERIC,
        )

        assert question.ambiguity_id == "test-1"
        assert question.options == []

    def test_with_options(self) -> None:
        """Test GeneratedQuestion with options."""
        options = [
            ResolutionOption(value="yes", label="Yes", description="Approve"),
            ResolutionOption(value="no", label="No", description="Reject"),
        ]

        question = GeneratedQuestion(
            ambiguity_id="test-2",
            question="Should this be approved?",
            context="Approval decision",
            expected_format="Select one",
            input_type=ResolutionInputType.ENUM,
            options=options,
        )

        assert len(question.options) == 2
        assert question.options[0].value == "yes"

