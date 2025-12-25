"""
LLM provider factory for creating provider instances.
"""

from typing import Literal

from config import settings, get_logger
from services.llm.provider import LLMProvider
from services.llm.vllm_client import VLLMProvider, OllamaProvider

logger = get_logger(__name__)

ProviderType = Literal["vllm", "ollama"]


class LLMFactory:
    """
    Factory for creating LLM provider instances.
    Supports multiple backends with easy switching.
    """

    _providers: dict[str, type[LLMProvider]] = {
        "vllm": VLLMProvider,
        "ollama": OllamaProvider,
    }

    @classmethod
    def create(
        cls,
        provider_type: ProviderType | None = None,
        **kwargs,
    ) -> LLMProvider:
        """
        Create an LLM provider instance.

        Args:
            provider_type: Provider type (defaults to settings)
            **kwargs: Provider-specific configuration

        Returns:
            LLMProvider instance

        Raises:
            ValueError: If provider type is not supported
        """
        provider_type = provider_type or settings.llm_provider

        if provider_type not in cls._providers:
            raise ValueError(
                f"Unsupported LLM provider: {provider_type}. "
                f"Supported: {list(cls._providers.keys())}"
            )

        provider_class = cls._providers[provider_type]
        logger.info(
            "Creating LLM provider",
            provider_type=provider_type,
        )

        return provider_class(**kwargs)

    @classmethod
    def register(cls, name: str, provider_class: type[LLMProvider]) -> None:
        """
        Register a new LLM provider type.

        Args:
            name: Provider name
            provider_class: Provider class
        """
        cls._providers[name] = provider_class
        logger.info(f"Registered LLM provider: {name}")

    @classmethod
    def available_providers(cls) -> list[str]:
        """Get list of available provider types."""
        return list(cls._providers.keys())


# Global LLM provider instance
_llm_provider: LLMProvider | None = None


def get_llm_provider(
    provider_type: ProviderType | None = None,
    force_new: bool = False,
    **kwargs,
) -> LLMProvider:
    """
    Get an LLM provider instance.

    Args:
        provider_type: Provider type (defaults to settings)
        force_new: If True, create a new instance
        **kwargs: Provider-specific configuration

    Returns:
        LLMProvider instance
    """
    global _llm_provider

    if _llm_provider is None or force_new:
        _llm_provider = LLMFactory.create(provider_type, **kwargs)

    return _llm_provider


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

