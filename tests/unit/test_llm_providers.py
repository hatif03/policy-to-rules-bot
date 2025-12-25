"""
Unit tests for LLM providers.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from services.llm import LLMFactory, LLMProvider, LLMMessage, LLMResponse, get_llm_provider, reset_llm_provider


class TestLLMFactory:
    """Tests for LLMFactory."""

    def test_available_providers(self) -> None:
        """Test that all expected providers are available."""
        providers = LLMFactory.available_providers()
        
        expected = ["vllm", "ollama", "openai", "azure", "bedrock", "gemini", "groq"]
        for provider in expected:
            assert provider in providers, f"Provider {provider} should be available"

    def test_get_provider_info(self) -> None:
        """Test provider info returns details for all providers."""
        info = LLMFactory.get_provider_info()
        
        assert "vllm" in info
        assert info["vllm"]["name"] == "vLLM"
        assert info["vllm"]["type"] == "local"
        
        assert "openai" in info
        assert info["openai"]["type"] == "cloud"
        
        assert "bedrock" in info
        assert "boto3" in info["bedrock"]["requires"]

    def test_create_vllm_provider(self) -> None:
        """Test creating vLLM provider."""
        provider = LLMFactory.create("vllm")
        assert provider is not None
        assert provider.model_name is not None

    def test_create_ollama_provider(self) -> None:
        """Test creating Ollama provider."""
        provider = LLMFactory.create("ollama")
        assert provider is not None
        assert provider.model_name is not None

    def test_create_openai_provider(self) -> None:
        """Test creating OpenAI provider."""
        provider = LLMFactory.create("openai")
        assert provider is not None
        assert hasattr(provider, 'provider_name')
        assert provider.provider_name == "openai"

    def test_create_azure_provider(self) -> None:
        """Test creating Azure OpenAI provider."""
        provider = LLMFactory.create("azure")
        assert provider is not None
        assert hasattr(provider, 'provider_name')
        assert provider.provider_name == "azure"

    def test_create_gemini_provider(self) -> None:
        """Test creating Gemini provider."""
        provider = LLMFactory.create("gemini")
        assert provider is not None
        assert provider.model_name is not None

    def test_create_groq_provider(self) -> None:
        """Test creating Groq provider."""
        provider = LLMFactory.create("groq")
        assert provider is not None
        assert hasattr(provider, 'provider_name')
        assert provider.provider_name == "groq"

    def test_create_bedrock_provider(self) -> None:
        """Test creating Bedrock provider."""
        provider = LLMFactory.create("bedrock")
        assert provider is not None
        assert provider.model_name is not None

    def test_create_unsupported_provider_raises(self) -> None:
        """Test that unsupported provider raises ValueError."""
        with pytest.raises(ValueError) as exc_info:
            LLMFactory.create("unsupported_provider")
        
        assert "Unsupported LLM provider" in str(exc_info.value)
        assert "unsupported_provider" in str(exc_info.value)

    def test_register_custom_provider(self) -> None:
        """Test registering a custom provider."""
        class CustomProvider(LLMProvider):
            @property
            def model_name(self) -> str:
                return "custom-model"
            
            async def complete(self, messages, **kwargs):
                return LLMResponse(content="test", model="custom")
            
            async def stream(self, messages, **kwargs):
                yield "test"
            
            async def is_available(self) -> bool:
                return True
        
        LLMFactory.register("custom", CustomProvider)
        assert "custom" in LLMFactory.available_providers()
        
        provider = LLMFactory.create("custom")
        assert provider.model_name == "custom-model"


class TestGetLLMProvider:
    """Tests for get_llm_provider function."""

    def setup_method(self) -> None:
        """Reset provider before each test."""
        reset_llm_provider()

    def teardown_method(self) -> None:
        """Reset provider after each test."""
        reset_llm_provider()

    def test_get_llm_provider_returns_singleton(self) -> None:
        """Test that get_llm_provider returns the same instance."""
        provider1 = get_llm_provider("vllm")
        provider2 = get_llm_provider()
        
        assert provider1 is provider2

    def test_get_llm_provider_force_new(self) -> None:
        """Test that force_new creates a new instance."""
        provider1 = get_llm_provider("vllm")
        provider2 = get_llm_provider("vllm", force_new=True)
        
        assert provider1 is not provider2


class TestOpenAIProvider:
    """Tests for OpenAI provider."""

    def test_provider_initialization(self) -> None:
        """Test OpenAI provider initializes correctly."""
        from services.llm.providers import OpenAIProvider
        
        provider = OpenAIProvider(
            api_key="test-key",
            model_name="gpt-4o-mini",
        )
        
        assert provider.model_name == "gpt-4o-mini"
        assert provider.provider_name == "openai"

    def test_provider_headers(self) -> None:
        """Test OpenAI provider generates correct headers."""
        from services.llm.providers import OpenAIProvider
        
        provider = OpenAIProvider(api_key="test-key")
        headers = provider._get_headers()
        
        assert headers["Authorization"] == "Bearer test-key"
        assert headers["Content-Type"] == "application/json"


class TestAzureProvider:
    """Tests for Azure OpenAI provider."""

    def test_provider_initialization(self) -> None:
        """Test Azure provider initializes correctly."""
        from services.llm.providers import AzureOpenAIProvider
        
        provider = AzureOpenAIProvider(
            endpoint="https://test.openai.azure.com",
            deployment_name="gpt-4",
            api_key="test-key",
        )
        
        assert provider.model_name == "gpt-4"
        assert provider.provider_name == "azure"

    def test_provider_headers_use_api_key(self) -> None:
        """Test Azure provider uses api-key header."""
        from services.llm.providers import AzureOpenAIProvider
        
        provider = AzureOpenAIProvider(
            endpoint="https://test.openai.azure.com",
            deployment_name="gpt-4",
            api_key="test-key",
        )
        headers = provider._get_headers()
        
        assert "api-key" in headers
        assert headers["api-key"] == "test-key"
        assert "Authorization" not in headers

    def test_chat_endpoint_includes_api_version(self) -> None:
        """Test Azure chat endpoint includes API version."""
        from services.llm.providers import AzureOpenAIProvider
        
        provider = AzureOpenAIProvider(
            endpoint="https://test.openai.azure.com",
            deployment_name="gpt-4",
            api_version="2024-02-15-preview",
        )
        
        endpoint = provider._get_chat_endpoint()
        assert "api-version=2024-02-15-preview" in endpoint


class TestGroqProvider:
    """Tests for Groq provider."""

    def test_provider_initialization(self) -> None:
        """Test Groq provider initializes correctly."""
        from services.llm.providers import GroqProvider
        
        provider = GroqProvider(
            api_key="test-key",
            model_name="llama-3.1-70b-versatile",
        )
        
        assert provider.model_name == "llama-3.1-70b-versatile"
        assert provider.provider_name == "groq"

    def test_provider_uses_groq_api_url(self) -> None:
        """Test Groq provider uses correct API URL."""
        from services.llm.providers import GroqProvider
        
        provider = GroqProvider(api_key="test-key")
        
        assert "api.groq.com" in provider._api_url


class TestGeminiProvider:
    """Tests for Gemini provider."""

    def test_provider_initialization(self) -> None:
        """Test Gemini provider initializes correctly."""
        from services.llm.providers import GeminiProvider
        
        provider = GeminiProvider(
            api_key="test-key",
            model_name="gemini-1.5-flash",
        )
        
        assert provider.model_name == "gemini-1.5-flash"

    def test_message_conversion(self) -> None:
        """Test Gemini converts messages correctly."""
        from services.llm.providers import GeminiProvider
        
        provider = GeminiProvider(api_key="test-key")
        
        messages = [
            LLMMessage(role="system", content="You are helpful."),
            LLMMessage(role="user", content="Hello"),
            LLMMessage(role="assistant", content="Hi there!"),
        ]
        
        system_instruction, contents = provider._convert_messages(messages)
        
        assert system_instruction == "You are helpful."
        assert len(contents) == 2
        assert contents[0]["role"] == "user"
        assert contents[1]["role"] == "model"


class TestBedrockProvider:
    """Tests for Bedrock provider."""

    def test_provider_initialization(self) -> None:
        """Test Bedrock provider initializes correctly."""
        from services.llm.providers import BedrockProvider
        
        provider = BedrockProvider(
            model_id="anthropic.claude-3-5-sonnet-20241022-v2:0",
            region_name="us-east-1",
        )
        
        assert provider.model_name == "anthropic.claude-3-5-sonnet-20241022-v2:0"

    def test_is_claude_model(self) -> None:
        """Test Claude model detection."""
        from services.llm.providers import BedrockProvider
        
        provider = BedrockProvider(model_id="anthropic.claude-3-5-sonnet-20241022-v2:0")
        assert provider._is_claude_model() is True
        
        provider2 = BedrockProvider(model_id="meta.llama3-1-70b-instruct-v1:0")
        assert provider2._is_claude_model() is False

    def test_is_llama_model(self) -> None:
        """Test Llama model detection."""
        from services.llm.providers import BedrockProvider
        
        provider = BedrockProvider(model_id="meta.llama3-1-70b-instruct-v1:0")
        assert provider._is_llama_model() is True
        
        provider2 = BedrockProvider(model_id="anthropic.claude-3-5-sonnet-20241022-v2:0")
        assert provider2._is_llama_model() is False

    def test_is_mistral_model(self) -> None:
        """Test Mistral model detection."""
        from services.llm.providers import BedrockProvider
        
        provider = BedrockProvider(model_id="mistral.mistral-large-2402-v1:0")
        assert provider._is_mistral_model() is True

    def test_claude_payload_format(self) -> None:
        """Test Claude payload format."""
        from services.llm.providers import BedrockProvider
        
        provider = BedrockProvider(model_id="anthropic.claude-3-5-sonnet-20241022-v2:0")
        
        messages = [
            LLMMessage(role="system", content="Be helpful"),
            LLMMessage(role="user", content="Hello"),
        ]
        
        payload = provider._build_claude_payload(messages, 0.7, 1024)
        
        assert payload["anthropic_version"] == "bedrock-2023-05-31"
        assert payload["system"] == "Be helpful"
        assert payload["max_tokens"] == 1024
        assert len(payload["messages"]) == 1
        assert payload["messages"][0]["role"] == "user"

