"""
Unit tests for security scanning services.
"""

import pytest


class TestMalwareScanResult:
    """Tests for MalwareScanResult."""

    def test_clean_result(self) -> None:
        """Test clean scan result."""
        from services.security.malware import MalwareScanResult

        result = MalwareScanResult(is_clean=True)
        assert result.is_clean is True
        assert result.malware_found is None
        assert result.error is None
        assert result.passed is True

    def test_infected_result(self) -> None:
        """Test infected scan result."""
        from services.security.malware import MalwareScanResult

        result = MalwareScanResult(
            is_clean=False,
            malware_found="Eicar-Test-Signature",
        )
        assert result.is_clean is False
        assert result.malware_found == "Eicar-Test-Signature"
        assert result.passed is False

    def test_error_result(self) -> None:
        """Test error scan result."""
        from services.security.malware import MalwareScanResult

        result = MalwareScanResult(
            is_clean=False,
            error="Connection refused",
        )
        assert result.is_clean is False
        assert result.error == "Connection refused"
        assert result.passed is False

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        from services.security.malware import MalwareScanResult

        result = MalwareScanResult(
            is_clean=False,
            malware_found="Test-Virus",
        )
        data = result.to_dict()
        assert data["is_clean"] is False
        assert data["malware_found"] == "Test-Virus"
        assert data["passed"] is False


class TestMalwareScanner:
    """Tests for MalwareScanner."""

    def test_scanner_initialization(self) -> None:
        """Test scanner initialization with default settings."""
        from services.security.malware import MalwareScanner

        scanner = MalwareScanner()
        assert scanner.host is not None
        assert scanner.port is not None
        assert scanner.timeout is not None

    def test_scanner_custom_settings(self) -> None:
        """Test scanner initialization with custom settings."""
        from services.security.malware import MalwareScanner

        scanner = MalwareScanner(
            host="custom-host",
            port=12345,
            timeout=60,
        )
        assert scanner.host == "custom-host"
        assert scanner.port == 12345
        assert scanner.timeout == 60


class TestSecurityThreat:
    """Tests for SecurityThreat dataclass."""

    def test_threat_creation(self) -> None:
        """Test threat creation."""
        from services.security.scanner import SecurityThreat, SecurityThreatType

        threat = SecurityThreat(
            threat_type=SecurityThreatType.MALWARE,
            description="Malware detected: Eicar-Test",
            severity="critical",
            details={"malware_name": "Eicar-Test"},
        )
        assert threat.threat_type == SecurityThreatType.MALWARE
        assert threat.severity == "critical"
        assert "malware_name" in threat.details


class TestScanResult:
    """Tests for ScanResult dataclass."""

    def test_passed_result(self) -> None:
        """Test passed scan result."""
        from services.security.scanner import ScanResult

        result = ScanResult(passed=True)
        assert result.passed is True
        assert len(result.threats) == 0
        assert result.error is None

    def test_add_threat(self) -> None:
        """Test adding a threat to result."""
        from services.security.scanner import ScanResult, SecurityThreat, SecurityThreatType

        result = ScanResult(passed=True)
        result.add_threat(
            SecurityThreat(
                threat_type=SecurityThreatType.MALWARE,
                description="Test threat",
            )
        )
        assert result.passed is False
        assert len(result.threats) == 1

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        from services.security.scanner import ScanResult, SecurityThreat, SecurityThreatType

        result = ScanResult(passed=False, scan_time_ms=100.5)
        result.add_threat(
            SecurityThreat(
                threat_type=SecurityThreatType.MALWARE,
                description="Test malware",
            )
        )
        data = result.to_dict()
        assert data["passed"] is False
        assert len(data["threats"]) == 1
        assert data["threats"][0]["type"] == "malware"
        assert data["scan_time_ms"] == 100.5


class TestSecurityScanner:
    """Tests for SecurityScanner."""

    def test_scanner_initialization(self) -> None:
        """Test scanner initialization."""
        from services.security.scanner import SecurityScanner

        scanner = SecurityScanner(
            enable_malware_scan=True,
            enable_pii_scan=True,
        )
        assert scanner._enable_malware_scan is True
        assert scanner._enable_pii_scan is True

    def test_scanner_disabled_scans(self) -> None:
        """Test scanner with disabled scans."""
        from services.security.scanner import SecurityScanner

        scanner = SecurityScanner(
            enable_malware_scan=False,
            enable_pii_scan=False,
        )
        
        # With all scans disabled, should pass immediately
        result = scanner.scan_file_content(
            content=b"test content",
            filename="test.txt",
        )
        assert result.passed is True


class TestSecurityThreatType:
    """Tests for SecurityThreatType enum."""

    def test_threat_types(self) -> None:
        """Test threat type values."""
        from services.security.scanner import SecurityThreatType

        assert SecurityThreatType.MALWARE.value == "malware"
        assert SecurityThreatType.PII.value == "pii"


class TestPIIEntity:
    """Tests for PIIEntity dataclass."""

    def test_entity_creation(self) -> None:
        """Test entity creation."""
        from services.security.pii_detector import PIIEntity

        entity = PIIEntity(
            entity_type="EMAIL_ADDRESS",
            text="test@example.com",
            start=0,
            end=16,
            score=0.95,
        )
        assert entity.entity_type == "EMAIL_ADDRESS"
        assert entity.score == 0.95

    def test_entity_to_dict(self) -> None:
        """Test entity to_dict."""
        from services.security.pii_detector import PIIEntity

        entity = PIIEntity(
            entity_type="PHONE_NUMBER",
            text="555-1234",
            start=10,
            end=18,
            score=0.8,
        )
        data = entity.to_dict()
        assert data["entity_type"] == "PHONE_NUMBER"
        assert data["text"] == "555-1234"
        assert data["start"] == 10
        assert data["end"] == 18


class TestPIIScanResult:
    """Tests for PIIScanResult."""

    def test_clean_result(self) -> None:
        """Test clean scan result."""
        from services.security.pii_detector import PIIScanResult

        result = PIIScanResult(has_pii=False)
        assert result.has_pii is False
        assert result.passed is True
        assert len(result.entities) == 0

    def test_pii_found_result(self) -> None:
        """Test result with PII found."""
        from services.security.pii_detector import PIIScanResult, PIIEntity

        result = PIIScanResult(
            has_pii=True,
            entities=[
                PIIEntity(
                    entity_type="EMAIL_ADDRESS",
                    text="test@example.com",
                    start=0,
                    end=16,
                    score=0.95,
                )
            ],
            entity_counts={"EMAIL_ADDRESS": 1},
        )
        assert result.has_pii is True
        assert result.passed is False
        assert len(result.entities) == 1

    def test_to_dict(self) -> None:
        """Test to_dict serialization."""
        from services.security.pii_detector import PIIScanResult

        result = PIIScanResult(
            has_pii=True,
            entity_counts={"EMAIL_ADDRESS": 2, "PHONE_NUMBER": 1},
        )
        data = result.to_dict()
        assert data["has_pii"] is True
        assert "EMAIL_ADDRESS" in data["entity_types"]
        assert data["entity_counts"]["EMAIL_ADDRESS"] == 2


class TestPIIDetector:
    """Tests for PIIDetector."""

    def test_detector_initialization(self) -> None:
        """Test detector initialization with default settings."""
        from services.security.pii_detector import PIIDetector

        detector = PIIDetector()
        assert len(detector.entities) > 0
        assert detector.score_threshold == 0.5
        assert detector.language == "en"

    def test_detector_custom_settings(self) -> None:
        """Test detector initialization with custom settings."""
        from services.security.pii_detector import PIIDetector

        detector = PIIDetector(
            entities=["EMAIL_ADDRESS", "PHONE_NUMBER"],
            score_threshold=0.8,
            language="en",
        )
        assert detector.entities == ["EMAIL_ADDRESS", "PHONE_NUMBER"]
        assert detector.score_threshold == 0.8

    def test_detect_empty_text(self) -> None:
        """Test detection on empty text."""
        from services.security.pii_detector import PIIDetector

        detector = PIIDetector()
        result = detector.detect("")
        assert result.has_pii is False
        assert result.passed is True

    def test_detect_in_bytes_empty(self) -> None:
        """Test detection on empty bytes."""
        from services.security.pii_detector import PIIDetector

        detector = PIIDetector()
        result = detector.detect_in_bytes(b"")
        assert result.has_pii is False

