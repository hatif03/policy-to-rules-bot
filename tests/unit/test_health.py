"""
Unit tests for health check endpoints.
"""

import pytest
from fastapi.testclient import TestClient


class TestHealthEndpoints:
    """Tests for health check endpoints."""

    def test_health_check_returns_200(self, test_client: TestClient) -> None:
        """Test that the health check endpoint returns 200."""
        response = test_client.get("/api/v1/health")
        assert response.status_code == 200

    def test_health_check_response_structure(self, test_client: TestClient) -> None:
        """Test that the health check response has the correct structure."""
        response = test_client.get("/api/v1/health")
        data = response.json()

        assert "status" in data
        assert "timestamp" in data
        assert "version" in data
        assert "environment" in data
        assert "services" in data

    def test_health_check_status_in_valid_state(self, test_client: TestClient) -> None:
        """Test that the health check status is valid (healthy or unhealthy when services unavailable)."""
        response = test_client.get("/api/v1/health")
        data = response.json()

        # Status can be "healthy" or "unhealthy" depending on service availability
        assert data["status"] in ["healthy", "unhealthy"]

    def test_health_check_has_api_service(self, test_client: TestClient) -> None:
        """Test that the health check includes the API service."""
        response = test_client.get("/api/v1/health")
        data = response.json()

        services = data["services"]
        assert len(services) >= 1

        api_service = next((s for s in services if s["name"] == "api"), None)
        assert api_service is not None
        assert api_service["status"] == "healthy"

    def test_liveness_probe_returns_200(self, test_client: TestClient) -> None:
        """Test that the liveness probe returns 200."""
        response = test_client.get("/api/v1/health/live")
        assert response.status_code == 200

    def test_liveness_probe_response_structure(self, test_client: TestClient) -> None:
        """Test that the liveness probe response has the correct structure."""
        response = test_client.get("/api/v1/health/live")
        data = response.json()

        assert "status" in data
        assert "timestamp" in data
        assert data["status"] == "alive"

    def test_readiness_probe_returns_200(self, test_client: TestClient) -> None:
        """Test that the readiness probe returns 200."""
        response = test_client.get("/api/v1/health/ready")
        assert response.status_code == 200

    def test_readiness_probe_response_structure(self, test_client: TestClient) -> None:
        """Test that the readiness probe response has the correct structure."""
        response = test_client.get("/api/v1/health/ready")
        data = response.json()

        assert "status" in data
        assert "timestamp" in data
        assert "checks" in data

    def test_readiness_probe_has_valid_status(self, test_client: TestClient) -> None:
        """Test that the readiness probe status is valid (ready or not_ready when services unavailable)."""
        response = test_client.get("/api/v1/health/ready")
        data = response.json()

        # Status can be "ready" or "not_ready" depending on service availability
        assert data["status"] in ["ready", "not_ready"]
        # API check should always be present
        assert "api" in data["checks"]


class TestRequestContext:
    """Tests for request context middleware."""

    def test_request_id_header_in_response(self, test_client: TestClient) -> None:
        """Test that the X-Request-ID header is present in the response."""
        response = test_client.get("/api/v1/health")
        assert "X-Request-ID" in response.headers

    def test_response_time_header_in_response(self, test_client: TestClient) -> None:
        """Test that the X-Response-Time-MS header is present in the response."""
        response = test_client.get("/api/v1/health")
        assert "X-Response-Time-MS" in response.headers

    def test_custom_request_id_is_echoed(self, test_client: TestClient) -> None:
        """Test that a custom X-Request-ID is echoed back."""
        custom_id = "test-request-id-12345"
        response = test_client.get(
            "/api/v1/health",
            headers={"X-Request-ID": custom_id}
        )
        assert response.headers["X-Request-ID"] == custom_id


class TestRootRedirect:
    """Tests for root endpoint redirect."""

    def test_root_redirects(self, test_client: TestClient) -> None:
        """Test that the root endpoint redirects."""
        response = test_client.get("/", follow_redirects=False)
        assert response.status_code == 307  # Temporary redirect

