"""
PII (Personally Identifiable Information) detection service using Presidio.
Scans document content for sensitive information before processing.
"""

from dataclasses import dataclass, field
from typing import Any

from config import settings, get_logger

logger = get_logger(__name__)

# Lazy imports to avoid loading heavy NLP models at startup
_analyzer = None
_nlp_engine = None


def _get_analyzer():
    """Lazily initialize the Presidio analyzer."""
    global _analyzer, _nlp_engine
    
    if _analyzer is None:
        try:
            from presidio_analyzer import AnalyzerEngine
            from presidio_analyzer.nlp_engine import NlpEngineProvider
            
            # Configure NLP engine with spaCy
            provider = NlpEngineProvider(nlp_configuration={
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
            })
            _nlp_engine = provider.create_engine()
            _analyzer = AnalyzerEngine(nlp_engine=_nlp_engine)
            logger.info("Presidio analyzer initialized successfully")
        except Exception as e:
            logger.error("Failed to initialize Presidio analyzer", error=str(e))
            raise
    
    return _analyzer


@dataclass
class PIIEntity:
    """Represents a detected PII entity."""
    
    entity_type: str
    text: str
    start: int
    end: int
    score: float
    
    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "entity_type": self.entity_type,
            "text": self.text,
            "start": self.start,
            "end": self.end,
            "score": self.score,
        }


@dataclass
class PIIScanResult:
    """Result of a PII scan."""
    
    has_pii: bool
    entities: list[PIIEntity] = field(default_factory=list)
    entity_counts: dict[str, int] = field(default_factory=dict)
    error: str | None = None
    
    @property
    def passed(self) -> bool:
        """Return True if no PII was found and no error occurred."""
        return not self.has_pii and self.error is None
    
    def to_dict(self) -> dict:
        """Convert to dictionary for logging/serialization."""
        return {
            "has_pii": self.has_pii,
            "entity_count": len(self.entities),
            "entity_types": list(self.entity_counts.keys()),
            "entity_counts": self.entity_counts,
            "error": self.error,
            "passed": self.passed,
        }


class PIIDetector:
    """
    PII detector using Microsoft Presidio.
    
    Presidio is an open-source SDK for PII detection and anonymization.
    It uses NLP models (spaCy) to identify sensitive information.
    """
    
    # Default entities to detect if not specified
    DEFAULT_ENTITIES = [
        "PERSON",
        "EMAIL_ADDRESS",
        "PHONE_NUMBER",
        "CREDIT_CARD",
        "US_SSN",
        "IP_ADDRESS",
        "IBAN_CODE",
        "US_BANK_NUMBER",
        "US_DRIVER_LICENSE",
        "US_PASSPORT",
    ]
    
    def __init__(
        self,
        entities: list[str] | None = None,
        score_threshold: float = 0.5,
        language: str = "en",
    ) -> None:
        """
        Initialize the PII detector.
        
        Args:
            entities: List of entity types to detect (defaults to settings or DEFAULT_ENTITIES)
            score_threshold: Minimum confidence score to report an entity (0-1)
            language: Language code for detection
        """
        self.entities = entities or settings.pii_entity_list or self.DEFAULT_ENTITIES
        self.score_threshold = score_threshold
        self.language = language
        self._analyzer = None
    
    @property
    def analyzer(self):
        """Get the Presidio analyzer instance."""
        if self._analyzer is None:
            self._analyzer = _get_analyzer()
        return self._analyzer
    
    def detect(self, text: str) -> PIIScanResult:
        """
        Detect PII in text content.
        
        Args:
            text: Text content to scan
            
        Returns:
            PIIScanResult with detected entities
        """
        if not text or not text.strip():
            return PIIScanResult(has_pii=False)
        
        try:
            # Run Presidio analysis
            results = self.analyzer.analyze(
                text=text,
                entities=self.entities,
                language=self.language,
            )
            
            # Filter by score threshold and convert to our format
            entities: list[PIIEntity] = []
            entity_counts: dict[str, int] = {}
            
            for result in results:
                if result.score >= self.score_threshold:
                    entity = PIIEntity(
                        entity_type=result.entity_type,
                        text=text[result.start:result.end],
                        start=result.start,
                        end=result.end,
                        score=result.score,
                    )
                    entities.append(entity)
                    
                    # Count by type
                    entity_counts[result.entity_type] = entity_counts.get(result.entity_type, 0) + 1
            
            has_pii = len(entities) > 0
            
            if has_pii:
                logger.warning(
                    "PII detected in content",
                    entity_count=len(entities),
                    entity_types=list(entity_counts.keys()),
                )
            else:
                logger.debug("No PII detected in content")
            
            return PIIScanResult(
                has_pii=has_pii,
                entities=entities,
                entity_counts=entity_counts,
            )
            
        except Exception as e:
            logger.exception("PII detection failed", error=str(e))
            return PIIScanResult(
                has_pii=False,
                error=str(e),
            )
    
    def detect_in_bytes(self, content: bytes, encoding: str = "utf-8") -> PIIScanResult:
        """
        Detect PII in binary content.
        
        Args:
            content: Binary content to scan
            encoding: Text encoding (default: utf-8)
            
        Returns:
            PIIScanResult with detected entities
        """
        try:
            text = content.decode(encoding, errors="ignore")
            return self.detect(text)
        except Exception as e:
            logger.error("Failed to decode content for PII detection", error=str(e))
            return PIIScanResult(
                has_pii=False,
                error=f"Failed to decode content: {str(e)}",
            )
    
    def is_available(self) -> bool:
        """
        Check if the PII detector is available.
        
        Returns:
            True if Presidio is available and working
        """
        try:
            _ = self.analyzer
            return True
        except Exception as e:
            logger.warning("PII detector not available", error=str(e))
            return False


# Global detector instance
_pii_detector: PIIDetector | None = None


def get_pii_detector() -> PIIDetector:
    """
    Get the global PII detector instance.
    
    Returns:
        PIIDetector instance
    """
    global _pii_detector
    if _pii_detector is None:
        _pii_detector = PIIDetector()
    return _pii_detector


async def check_pii_detector_health() -> tuple[bool, str | None]:
    """
    Check if the PII detector is available.
    
    Returns:
        Tuple of (is_healthy, error_message)
    """
    if not settings.pii_detection_enabled:
        return True, None  # Considered healthy if disabled
    
    try:
        detector = get_pii_detector()
        is_available = detector.is_available()
        if is_available:
            return True, None
        else:
            return False, "PII detector not initialized"
    except Exception as e:
        return False, str(e)

