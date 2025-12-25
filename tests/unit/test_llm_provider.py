"""
Unit tests for LLM provider abstraction.
"""

import pytest


class TestLLMMessage:
    """Tests for LLMMessage dataclass."""

    def test_message_creation(self) -> None:
        """Test creating an LLM message."""
        from services.llm.provider import LLMMessage

        msg = LLMMessage(role="user", content="Hello")
        assert msg.role == "user"
        assert msg.content == "Hello"


class TestLLMResponse:
    """Tests for LLMResponse dataclass."""

    def test_response_creation(self) -> None:
        """Test creating an LLM response."""
        from services.llm.provider import LLMResponse

        response = LLMResponse(
            content="Generated text",
            model="test-model",
            usage={"prompt_tokens": 10, "completion_tokens": 20},
        )
        assert response.content == "Generated text"
        assert response.model == "test-model"

    def test_response_token_properties(self) -> None:
        """Test token count properties."""
        from services.llm.provider import LLMResponse

        response = LLMResponse(
            content="Text",
            model="test",
            usage={
                "prompt_tokens": 10,
                "completion_tokens": 20,
                "total_tokens": 30,
            },
        )
        assert response.input_tokens == 10
        assert response.output_tokens == 20
        assert response.total_tokens == 30

    def test_response_default_usage(self) -> None:
        """Test response with default usage."""
        from services.llm.provider import LLMResponse

        response = LLMResponse(content="Text", model="test")
        assert response.input_tokens == 0
        assert response.output_tokens == 0


class TestVLLMProvider:
    """Tests for VLLMProvider."""

    def test_provider_initialization(self) -> None:
        """Test vLLM provider initialization."""
        from services.llm.vllm_client import VLLMProvider

        provider = VLLMProvider(
            api_url="http://localhost:8080/v1",
            model_name="test-model",
        )
        assert provider.model_name == "test-model"

    def test_provider_default_settings(self) -> None:
        """Test vLLM provider uses default settings."""
        from services.llm.vllm_client import VLLMProvider
        from config import settings

        provider = VLLMProvider()
        assert provider._model_name == settings.vllm_model_name

    def test_format_messages(self) -> None:
        """Test message formatting."""
        from services.llm.vllm_client import VLLMProvider
        from services.llm.provider import LLMMessage

        provider = VLLMProvider()
        messages = [
            LLMMessage(role="system", content="You are helpful"),
            LLMMessage(role="user", content="Hello"),
        ]
        
        formatted = provider.format_messages(messages)
        
        assert len(formatted) == 2
        assert formatted[0]["role"] == "system"
        assert formatted[0]["content"] == "You are helpful"
        assert formatted[1]["role"] == "user"
        assert formatted[1]["content"] == "Hello"


class TestOllamaProvider:
    """Tests for OllamaProvider."""

    def test_provider_initialization(self) -> None:
        """Test Ollama provider initialization."""
        from services.llm.vllm_client import OllamaProvider

        provider = OllamaProvider(
            api_url="http://localhost:11434",
            model_name="llama3.1:8b",
        )
        assert provider.model_name == "llama3.1:8b"

    def test_provider_default_settings(self) -> None:
        """Test Ollama provider uses default settings."""
        from services.llm.vllm_client import OllamaProvider
        from config import settings

        provider = OllamaProvider()
        assert provider._model_name == settings.ollama_model_name


class TestLLMFactory:
    """Tests for LLMFactory."""

    def test_create_vllm_provider(self) -> None:
        """Test creating vLLM provider."""
        from services.llm.factory import LLMFactory
        from services.llm.vllm_client import VLLMProvider

        provider = LLMFactory.create("vllm")
        assert isinstance(provider, VLLMProvider)

    def test_create_ollama_provider(self) -> None:
        """Test creating Ollama provider."""
        from services.llm.factory import LLMFactory
        from services.llm.vllm_client import OllamaProvider

        provider = LLMFactory.create("ollama")
        assert isinstance(provider, OllamaProvider)

    def test_available_providers(self) -> None:
        """Test listing available providers."""
        from services.llm.factory import LLMFactory

        providers = LLMFactory.available_providers()
        assert "vllm" in providers
        assert "ollama" in providers

    def test_invalid_provider_raises(self) -> None:
        """Test that invalid provider raises error."""
        from services.llm.factory import LLMFactory

        with pytest.raises(ValueError):
            LLMFactory.create("invalid_provider")


class TestGetLLMProvider:
    """Tests for get_llm_provider function."""

    def test_get_provider_creates_instance(self) -> None:
        """Test getting provider creates an instance."""
        from services.llm.factory import get_llm_provider, _llm_provider
        import services.llm.factory as factory_module

        # Reset global
        factory_module._llm_provider = None

        provider = get_llm_provider(force_new=True)
        assert provider is not None

    def test_get_provider_caches_instance(self) -> None:
        """Test that provider instance is cached."""
        from services.llm.factory import get_llm_provider
        import services.llm.factory as factory_module

        # Reset global
        factory_module._llm_provider = None

        provider1 = get_llm_provider()
        provider2 = get_llm_provider()
        
        assert provider1 is provider2

    def test_force_new_creates_new_instance(self) -> None:
        """Test that force_new creates a new instance."""
        from services.llm.factory import get_llm_provider
        import services.llm.factory as factory_module

        # Reset global
        factory_module._llm_provider = None

        provider1 = get_llm_provider()
        provider2 = get_llm_provider(force_new=True)
        
        assert provider1 is not provider2

