"""
Unit tests for configuration management.
"""

import os

import pytest


class TestSettings:
    """Tests for application settings."""

    def test_settings_loads_defaults(self) -> None:
        """Test that settings loads with default values."""
        from config.settings import Settings

        # Create a new settings instance with minimal env vars
        settings = Settings(
            _env_file=None,
            database_password="test",
        )

        assert settings.app_name == "policy-to-rules-generator"
        assert settings.app_env == "development"
        assert settings.api_port == 8000
        assert settings.api_prefix == "/api/v1"

    def test_database_url_construction(self) -> None:
        """Test that database URL is constructed correctly."""
        from config.settings import Settings

        settings = Settings(
            _env_file=None,
            database_host="testhost",
            database_port=5433,
            database_name="testdb",
            database_user="testuser",
            database_password="testpass",
        )

        expected = "postgresql+asyncpg://testuser:testpass@testhost:5433/testdb"
        assert settings.database_url == expected

    def test_database_url_sync_construction(self) -> None:
        """Test that sync database URL is constructed correctly."""
        from config.settings import Settings

        settings = Settings(
            _env_file=None,
            database_host="testhost",
            database_port=5433,
            database_name="testdb",
            database_user="testuser",
            database_password="testpass",
        )

        expected = "postgresql://testuser:testpass@testhost:5433/testdb"
        assert settings.database_url_sync == expected

    def test_pii_entity_list_parsing(self) -> None:
        """Test that PII entities are parsed correctly."""
        from config.settings import Settings

        settings = Settings(
            _env_file=None,
            database_password="test",
            pii_entities="PERSON,EMAIL_ADDRESS,PHONE_NUMBER",
        )

        assert settings.pii_entity_list == ["PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER"]

    def test_redis_url_without_password(self) -> None:
        """Test Redis URL construction without password."""
        from config.settings import Settings

        settings = Settings(
            _env_file=None,
            database_password="test",
            redis_host="localhost",
            redis_port=6379,
            redis_password="",
            redis_db=0,
        )

        assert settings.redis_url == "redis://localhost:6379/0"

    def test_redis_url_with_password(self) -> None:
        """Test Redis URL construction with password."""
        from config.settings import Settings

        settings = Settings(
            _env_file=None,
            database_password="test",
            redis_host="localhost",
            redis_port=6379,
            redis_password="secret",
            redis_db=1,
        )

        assert settings.redis_url == "redis://:secret@localhost:6379/1"

    def test_llm_temperature_validation(self) -> None:
        """Test that LLM temperature is validated."""
        from config.settings import Settings
        from pydantic import ValidationError

        # Valid temperature
        settings = Settings(
            _env_file=None,
            database_password="test",
            llm_temperature=0.5,
        )
        assert settings.llm_temperature == 0.5

        # Invalid temperature (too high)
        with pytest.raises(ValidationError):
            Settings(
                _env_file=None,
                database_password="test",
                llm_temperature=3.0,
            )

    def test_get_settings_caching(self) -> None:
        """Test that get_settings returns cached instance."""
        from config.settings import get_settings

        settings1 = get_settings()
        settings2 = get_settings()

        assert settings1 is settings2

