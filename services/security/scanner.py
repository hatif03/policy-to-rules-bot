"""
Unified security scanner orchestrator.
Coordinates malware scanning and PII detection.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import BinaryIO

from config import get_logger, settings
from services.security.malware import MalwareScanner, MalwareScanResult, get_malware_scanner
from services.security.pii_detector import PIIDetector, PIIScanResult, get_pii_detector

logger = get_logger(__name__)


class SecurityThreatType(str, Enum):
    """Types of security threats that can be detected."""

    MALWARE = "malware"
    PII = "pii"


@dataclass
class SecurityThreat:
    """Represents a detected security threat."""

    threat_type: SecurityThreatType
    description: str
    severity: str = "high"  # low, medium, high, critical
    details: dict = field(default_factory=dict)


@dataclass
class ScanResult:
    """Result of a security scan."""

    passed: bool
    threats: list[SecurityThreat] = field(default_factory=list)
    malware_result: MalwareScanResult | None = None
    pii_result: PIIScanResult | None = None
    error: str | None = None
    scan_time_ms: float = 0.0

    def add_threat(self, threat: SecurityThreat) -> None:
        """Add a threat to the results."""
        self.threats.append(threat)
        self.passed = False

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "passed": self.passed,
            "threats": [
                {
                    "type": t.threat_type.value,
                    "description": t.description,
                    "severity": t.severity,
                    "details": t.details,
                }
                for t in self.threats
            ],
            "malware_result": self.malware_result.to_dict() if self.malware_result else None,
            "pii_result": self.pii_result.to_dict() if self.pii_result else None,
            "error": self.error,
            "scan_time_ms": self.scan_time_ms,
        }


class SecurityScanner:
    """
    Unified security scanner that orchestrates multiple security checks.
    
    Currently supports:
    - Malware scanning (ClamAV)
    - PII detection (Presidio)
    """

    def __init__(
        self,
        malware_scanner: MalwareScanner | None = None,
        pii_detector: PIIDetector | None = None,
        enable_malware_scan: bool = True,
        enable_pii_scan: bool | None = None,
    ) -> None:
        """
        Initialize the security scanner.

        Args:
            malware_scanner: Optional custom malware scanner instance
            pii_detector: Optional custom PII detector instance
            enable_malware_scan: Whether to enable malware scanning
            enable_pii_scan: Whether to enable PII detection (defaults to settings)
        """
        self._malware_scanner = malware_scanner
        self._pii_detector = pii_detector
        self._enable_malware_scan = enable_malware_scan
        self._enable_pii_scan = enable_pii_scan if enable_pii_scan is not None else settings.pii_detection_enabled

    @property
    def malware_scanner(self) -> MalwareScanner:
        """Get the malware scanner instance."""
        if self._malware_scanner is None:
            self._malware_scanner = get_malware_scanner()
        return self._malware_scanner

    @property
    def pii_detector(self) -> PIIDetector:
        """Get the PII detector instance."""
        if self._pii_detector is None:
            self._pii_detector = get_pii_detector()
        return self._pii_detector

    def scan_file_content(
        self,
        content: bytes | BinaryIO,
        filename: str | None = None,
        scan_malware: bool | None = None,
        scan_pii: bool | None = None,
    ) -> ScanResult:
        """
        Perform security scanning on file content.

        Args:
            content: File content as bytes or file-like object
            filename: Optional filename for logging
            scan_malware: Override malware scanning setting
            scan_pii: Override PII scanning setting

        Returns:
            ScanResult with all security check results
        """
        import time

        start_time = time.perf_counter()
        result = ScanResult(passed=True)

        # Convert to bytes if needed
        if hasattr(content, "read"):
            content.seek(0)
            content_bytes = content.read()
            content.seek(0)
        else:
            content_bytes = content

        # Malware scan
        should_scan_malware = scan_malware if scan_malware is not None else self._enable_malware_scan
        if should_scan_malware:
            try:
                malware_result = self.malware_scanner.scan_stream(content_bytes)
                result.malware_result = malware_result

                if not malware_result.is_clean:
                    if malware_result.malware_found:
                        result.add_threat(
                            SecurityThreat(
                                threat_type=SecurityThreatType.MALWARE,
                                description=f"Malware detected: {malware_result.malware_found}",
                                severity="critical",
                                details={"malware_name": malware_result.malware_found},
                            )
                        )
                        logger.warning(
                            "Malware detected in file",
                            filename=filename,
                            malware=malware_result.malware_found,
                        )
                    elif malware_result.error:
                        # Scanner error - we fail closed for security
                        result.error = malware_result.error
                        result.passed = False
                        logger.error(
                            "Malware scan failed",
                            filename=filename,
                            error=malware_result.error,
                        )
            except Exception as e:
                logger.exception("Malware scan exception", error=str(e))
                result.error = f"Malware scan failed: {str(e)}"
                result.passed = False

        # PII scan
        should_scan_pii = scan_pii if scan_pii is not None else self._enable_pii_scan
        if should_scan_pii:
            try:
                pii_result = self.pii_detector.detect_in_bytes(content_bytes)
                result.pii_result = pii_result

                if pii_result.has_pii:
                    # Build description with detected entity types
                    entity_types = list(pii_result.entity_counts.keys())
                    entity_summary = ", ".join(
                        f"{count} {etype}" 
                        for etype, count in pii_result.entity_counts.items()
                    )
                    
                    result.add_threat(
                        SecurityThreat(
                            threat_type=SecurityThreatType.PII,
                            description=f"PII detected: {entity_summary}",
                            severity="high",
                            details={
                                "entity_types": entity_types,
                                "entity_counts": pii_result.entity_counts,
                                "total_entities": len(pii_result.entities),
                            },
                        )
                    )
                    logger.warning(
                        "PII detected in file",
                        filename=filename,
                        entity_types=entity_types,
                        entity_count=len(pii_result.entities),
                    )
                elif pii_result.error:
                    # PII scanner error - log but don't fail (non-critical)
                    logger.warning(
                        "PII scan failed, continuing",
                        filename=filename,
                        error=pii_result.error,
                    )
            except Exception as e:
                # PII scanner completely unavailable - log and continue
                logger.warning(
                    "PII scanner unavailable, skipping",
                    filename=filename,
                    error=str(e),
                )

        result.scan_time_ms = (time.perf_counter() - start_time) * 1000

        logger.info(
            "Security scan completed",
            filename=filename,
            passed=result.passed,
            threats=len(result.threats),
            scan_time_ms=round(result.scan_time_ms, 2),
        )

        return result

    def is_available(self) -> bool:
        """
        Check if the security scanner is available.

        Returns:
            True if all enabled scanners are available
        """
        if self._enable_malware_scan:
            if not self.malware_scanner.ping():
                return False
        if self._enable_pii_scan:
            if not self.pii_detector.is_available():
                return False
        return True


# Global security scanner instance
_security_scanner: SecurityScanner | None = None


def get_security_scanner() -> SecurityScanner:
    """
    Get the global security scanner instance.

    Returns:
        SecurityScanner instance
    """
    global _security_scanner
    if _security_scanner is None:
        _security_scanner = SecurityScanner()
    return _security_scanner

