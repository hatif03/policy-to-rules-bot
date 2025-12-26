"""
LLM provider factory for creating provider instances.
Supports multiple cloud and local LLM providers.
"""

from typing import Literal

from config import settings, get_logger
from services.llm.provider import LLMProvider

logger = get_logger(__name__)

# All supported provider types
ProviderType = Literal[
    "vllm",
    "ollama",
    "openai",
    "azure",
    "bedrock",
    "gemini",
    "groq",
]


class LLMFactory:
    """
    Factory for creating LLM provider instances.
    Supports multiple backends with easy switching via configuration.
    
    Supported Providers:
    - vllm: High-performance local inference with vLLM
    - ollama: Easy local LLM deployment with Ollama
    - openai: OpenAI API (GPT-4, GPT-4o, etc.)
    - azure: Azure OpenAI Service
    - bedrock: AWS Bedrock (Claude, Llama, Mistral, Titan)
    - gemini: Google Gemini (1.5 Pro, 1.5 Flash)
    - groq: Groq ultra-fast inference
    """

    _providers: dict[str, type[LLMProvider]] = {}
    _initialized: bool = False

    @classmethod
    def _ensure_initialized(cls) -> None:
        """Lazy-load providers to avoid circular imports."""
        if cls._initialized:
            return
        
        # Import providers
        from services.llm.vllm_client import VLLMProvider, OllamaProvider
        from services.llm.providers import (
            OpenAIProvider,
            AzureOpenAIProvider,
            BedrockProvider,
            GeminiProvider,
            GroqProvider,
        )
        
        cls._providers = {
            "vllm": VLLMProvider,
            "ollama": OllamaProvider,
            "openai": OpenAIProvider,
            "azure": AzureOpenAIProvider,
            "bedrock": BedrockProvider,
            "gemini": GeminiProvider,
            "groq": GroqProvider,
        }
        cls._initialized = True

    @classmethod
    def create(
        cls,
        provider_type: ProviderType | None = None,
        **kwargs,
    ) -> LLMProvider:
        """
        Create an LLM provider instance.

        Args:
            provider_type: Provider type (defaults to settings.llm_provider)
            **kwargs: Provider-specific configuration overrides

        Returns:
            LLMProvider instance

        Raises:
            ValueError: If provider type is not supported
            
        Examples:
            # Use default provider from settings
            provider = LLMFactory.create()
            
            # Specify provider explicitly
            provider = LLMFactory.create("openai")
            
            # Override settings
            provider = LLMFactory.create("groq", model_name="llama-3.1-8b-instant")
        """
        cls._ensure_initialized()
        
        provider_type = provider_type or settings.llm_provider

        if provider_type not in cls._providers:
            raise ValueError(
                f"Unsupported LLM provider: {provider_type}. "
                f"Supported providers: {list(cls._providers.keys())}"
            )

        provider_class = cls._providers[provider_type]
        
        logger.info(
            "Creating LLM provider",
            provider_type=provider_type,
            provider_class=provider_class.__name__,
        )

        return provider_class(**kwargs)

    @classmethod
    def register(cls, name: str, provider_class: type[LLMProvider]) -> None:
        """
        Register a custom LLM provider.

        Args:
            name: Provider name (used in config)
            provider_class: Provider class implementing LLMProvider
            
        Example:
            class MyCustomProvider(LLMProvider):
                ...
            
            LLMFactory.register("custom", MyCustomProvider)
        """
        cls._ensure_initialized()
        cls._providers[name] = provider_class
        logger.info(f"Registered custom LLM provider: {name}")

    @classmethod
    def available_providers(cls) -> list[str]:
        """Get list of available provider types."""
        cls._ensure_initialized()
        return list(cls._providers.keys())

    @classmethod
    def get_provider_info(cls) -> dict[str, dict]:
        """
        Get information about all available providers.
        
        Returns:
            Dict mapping provider name to info dict
        """
        cls._ensure_initialized()
        
        return {
            "vllm": {
                "name": "vLLM",
                "description": "High-performance local inference server",
                "type": "local",
                "requires": ["vLLM server running"],
            },
            "ollama": {
                "name": "Ollama",
                "description": "Easy local LLM deployment",
                "type": "local",
                "requires": ["Ollama installed and running"],
            },
            "openai": {
                "name": "OpenAI",
                "description": "OpenAI GPT models",
                "type": "cloud",
                "requires": ["OPENAI_API_KEY"],
            },
            "azure": {
                "name": "Azure OpenAI",
                "description": "Azure-hosted OpenAI models",
                "type": "cloud",
                "requires": ["AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY"],
            },
            "bedrock": {
                "name": "AWS Bedrock",
                "description": "AWS foundation models (Claude, Llama, Mistral)",
                "type": "cloud",
                "requires": ["AWS credentials", "boto3"],
            },
            "gemini": {
                "name": "Google Gemini",
                "description": "Google Gemini models",
                "type": "cloud",
                "requires": ["GEMINI_API_KEY"],
            },
            "groq": {
                "name": "Groq",
                "description": "Ultra-fast LPU inference",
                "type": "cloud",
                "requires": ["GROQ_API_KEY"],
            },
        }


# Global LLM provider instance
_llm_provider: LLMProvider | None = None


def get_llm_provider(
    provider_type: ProviderType | None = None,
    force_new: bool = False,
    **kwargs,
) -> LLMProvider:
    """
    Get an LLM provider instance (singleton pattern).

    Args:
        provider_type: Provider type (defaults to settings)
        force_new: If True, create a new instance instead of cached
        **kwargs: Provider-specific configuration

    Returns:
        LLMProvider instance
    """
    global _llm_provider

    if _llm_provider is None or force_new:
        _llm_provider = LLMFactory.create(provider_type, **kwargs)

    return _llm_provider


def reset_llm_provider() -> None:
    """Reset the global LLM provider instance."""
    global _llm_provider
    _llm_provider = None


async def check_llm_health() -> tuple[bool, str | None]:
    """
    Check LLM provider health for health endpoints.

    Returns:
        Tuple of (is_healthy, error_message)
    """
    try:
        provider = get_llm_provider()
        is_available = await provider.is_available()
        if is_available:
            return True, None
        else:
            return False, f"LLM provider ({settings.llm_provider}) not responding"
    except Exception as e:
        return False, str(e)


def create_llm_provider(
    provider_type: ProviderType | None = None,
    **kwargs,
) -> LLMProvider:
    """
    Alias for get_llm_provider() for backward compatibility.
    Creates a new LLM provider instance.

    Args:
        provider_type: Provider type (defaults to settings)
        **kwargs: Provider-specific configuration

    Returns:
        LLMProvider instance
    """
    return get_llm_provider(provider_type=provider_type, force_new=True, **kwargs)