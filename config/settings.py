"""
Application settings using Pydantic Settings for configuration management.
Supports environment variables and .env files.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    All settings can be overridden via environment variables or .env file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # =========================================================================
    # Application Settings
    # =========================================================================
    app_name: str = Field(default="policy-to-rules-generator", description="Application name")
    app_env: Literal["development", "staging", "production"] = Field(
        default="development", description="Application environment"
    )
    debug: bool = Field(default=False, description="Enable debug mode")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO", description="Logging level"
    )

    # API Settings
    api_host: str = Field(default="0.0.0.0", description="API host")
    api_port: int = Field(default=8000, description="API port")
    api_prefix: str = Field(default="/api/v1", description="API prefix")

    # =========================================================================
    # Database Settings
    # =========================================================================
    database_host: str = Field(default="localhost", description="Database host")
    database_port: int = Field(default=5432, description="Database port")
    database_name: str = Field(default="policy_rules_db", description="Database name")
    database_user: str = Field(default="postgres", description="Database user")
    database_password: str = Field(default="", description="Database password")
    database_pool_size: int = Field(default=5, description="Database connection pool size")
    database_max_overflow: int = Field(default=10, description="Max overflow connections")

    @computed_field
    @property
    def database_url(self) -> str:
        """Construct the async database URL."""
        return (
            f"postgresql+asyncpg://{self.database_user}:{self.database_password}"
            f"@{self.database_host}:{self.database_port}/{self.database_name}"
        )

    @computed_field
    @property
    def database_url_sync(self) -> str:
        """Construct the sync database URL for Alembic."""
        return (
            f"postgresql://{self.database_user}:{self.database_password}"
            f"@{self.database_host}:{self.database_port}/{self.database_name}"
        )

    # =========================================================================
    # MinIO / S3 Storage Settings
    # =========================================================================
    minio_endpoint: str = Field(default="localhost:9000", description="MinIO endpoint")
    minio_access_key: str = Field(default="minioadmin", description="MinIO access key")
    minio_secret_key: str = Field(default="minioadmin", description="MinIO secret key")
    minio_secure: bool = Field(default=False, description="Use HTTPS for MinIO")
    minio_bucket_documents: str = Field(default="documents", description="Documents bucket")
    minio_bucket_artifacts: str = Field(default="artifacts", description="Artifacts bucket")
    minio_bucket_temp: str = Field(default="temp", description="Temporary files bucket")

    # =========================================================================
    # LLM Provider Settings
    # =========================================================================
    llm_provider: Literal["vllm", "ollama", "openai", "azure", "bedrock", "gemini", "groq"] = Field(
        default="vllm", description="LLM provider to use"
    )

    # Common LLM Parameters
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0, description="LLM temperature")
    llm_max_tokens: int = Field(default=4096, ge=1, description="Max tokens for LLM response")
    llm_top_p: float = Field(default=0.9, ge=0.0, le=1.0, description="Top-p sampling")

    # -------------------------------------------------------------------------
    # vLLM Settings (Local high-performance inference)
    # -------------------------------------------------------------------------
    vllm_api_url: str = Field(default="http://localhost:8080/v1", description="vLLM API URL")
    vllm_model_name: str = Field(
        default="meta-llama/Llama-3.1-8B-Instruct", description="vLLM model name"
    )
    vllm_api_key: str = Field(default="", description="vLLM API key (if required)")

    # -------------------------------------------------------------------------
    # Ollama Settings (Local easy deployment)
    # -------------------------------------------------------------------------
    ollama_api_url: str = Field(default="http://localhost:11434", description="Ollama API URL")
    ollama_model_name: str = Field(default="llama3.1:8b", description="Ollama model name")

    # -------------------------------------------------------------------------
    # OpenAI Settings
    # -------------------------------------------------------------------------
    openai_api_key: str = Field(default="", description="OpenAI API key")
    openai_model_name: str = Field(default="gpt-4o-mini", description="OpenAI model name")
    openai_api_url: str = Field(
        default="https://api.openai.com/v1", description="OpenAI API URL (for proxies)"
    )

    # -------------------------------------------------------------------------
    # Azure OpenAI Settings
    # -------------------------------------------------------------------------
    azure_openai_endpoint: str = Field(
        default="", description="Azure OpenAI endpoint (e.g., https://your-resource.openai.azure.com)"
    )
    azure_openai_api_key: str = Field(default="", description="Azure OpenAI API key")
    azure_openai_deployment: str = Field(
        default="", description="Azure OpenAI deployment name"
    )
    azure_openai_api_version: str = Field(
        default="2024-02-15-preview", description="Azure OpenAI API version"
    )

    # -------------------------------------------------------------------------
    # AWS Bedrock Settings
    # -------------------------------------------------------------------------
    bedrock_model_id: str = Field(
        default="anthropic.claude-3-5-sonnet-20241022-v2:0",
        description="Bedrock model ID (e.g., anthropic.claude-3-5-sonnet-20241022-v2:0)"
    )
    aws_region: str = Field(default="us-east-1", description="AWS region for Bedrock")
    aws_profile: str | None = Field(default=None, description="AWS profile name (optional)")

    # -------------------------------------------------------------------------
    # Google Gemini Settings
    # -------------------------------------------------------------------------
    gemini_api_key: str = Field(default="", description="Google AI API key for Gemini")
    gemini_model_name: str = Field(
        default="gemini-1.5-flash", description="Gemini model name"
    )

    # -------------------------------------------------------------------------
    # Groq Settings (Ultra-fast inference)
    # -------------------------------------------------------------------------
    groq_api_key: str = Field(default="", description="Groq API key")
    groq_model_name: str = Field(
        default="llama-3.1-70b-versatile", description="Groq model name"
    )

    # =========================================================================
    # Embedding Settings
    # =========================================================================
    embedding_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2", description="Embedding model"
    )
    embedding_dimension: int = Field(default=384, description="Embedding dimension")

    # =========================================================================
    # Security Settings
    # =========================================================================
    # ClamAV
    clamav_host: str = Field(default="localhost", description="ClamAV host")
    clamav_port: int = Field(default=3310, description="ClamAV port")
    clamav_timeout: int = Field(default=30, description="ClamAV scan timeout in seconds")

    # PII Detection
    pii_detection_enabled: bool = Field(default=True, description="Enable PII detection")
    pii_entities: str = Field(
        default="PERSON,EMAIL_ADDRESS,PHONE_NUMBER,CREDIT_CARD,US_SSN,IP_ADDRESS",
        description="Comma-separated list of PII entities to detect",
    )

    @computed_field
    @property
    def pii_entity_list(self) -> list[str]:
        """Parse PII entities into a list."""
        return [e.strip() for e in self.pii_entities.split(",") if e.strip()]

    # =========================================================================
    # Authentication Settings
    # =========================================================================
    # OIDC
    oidc_enabled: bool = Field(default=False, description="Enable OIDC authentication")
    oidc_issuer_url: str = Field(default="", description="OIDC issuer URL")
    oidc_client_id: str = Field(default="", description="OIDC client ID")
    oidc_client_secret: str = Field(default="", description="OIDC client secret")
    oidc_redirect_uri: str = Field(default="", description="OIDC redirect URI")

    # SAML
    saml_enabled: bool = Field(default=False, description="Enable SAML authentication")
    saml_idp_metadata_url: str = Field(default="", description="SAML IDP metadata URL")
    saml_sp_entity_id: str = Field(default="", description="SAML SP entity ID")
    saml_acs_url: str = Field(default="", description="SAML ACS URL")

    # JWT
    jwt_secret_key: str = Field(
        default="change-me-in-production", description="JWT secret key"
    )
    jwt_algorithm: str = Field(default="HS256", description="JWT algorithm")
    jwt_access_token_expire_minutes: int = Field(
        default=30, description="Access token expiration in minutes"
    )
    jwt_refresh_token_expire_days: int = Field(
        default=7, description="Refresh token expiration in days"
    )

    # Session
    session_cookie_name: str = Field(
        default="policy_rules_session", description="Session cookie name"
    )
    session_duration_hours: int = Field(
        default=8, description="Session duration in hours"
    )
    session_max_idle_minutes: int = Field(
        default=30, description="Max idle time before session expires"
    )

    # =========================================================================
    # Redis Settings (Optional)
    # =========================================================================
    redis_enabled: bool = Field(default=False, description="Enable Redis caching")
    redis_host: str = Field(default="localhost", description="Redis host")
    redis_port: int = Field(default=6379, description="Redis port")
    redis_password: str = Field(default="", description="Redis password")
    redis_db: int = Field(default=0, description="Redis database number")

    @computed_field
    @property
    def redis_url(self) -> str:
        """Construct the Redis URL."""
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"

    # =========================================================================
    # Observability Settings
    # =========================================================================
    otel_enabled: bool = Field(default=False, description="Enable OpenTelemetry")
    otel_exporter_endpoint: str = Field(
        default="http://localhost:4317", description="OTEL exporter endpoint"
    )
    otel_service_name: str = Field(
        default="policy-to-rules-generator", description="OTEL service name"
    )


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached settings instance.
    Uses lru_cache to ensure settings are only loaded once.
    """
    return Settings()


# Global settings instance
settings = get_settings()

