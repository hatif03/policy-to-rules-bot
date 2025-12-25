"""
OpenAI provider for GPT models.
"""

from config import settings
from services.llm.providers.base_openai import BaseOpenAICompatibleProvider


class OpenAIProvider(BaseOpenAICompatibleProvider):
    """
    LLM provider using OpenAI's API.
    
    Supports GPT-4, GPT-4o, GPT-3.5-turbo, etc.
    """

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
        api_url: str = "https://api.openai.com/v1",
        timeout: float = 120.0,
    ) -> None:
        """
        Initialize the OpenAI provider.

        Args:
            api_key: OpenAI API key (defaults to settings)
            model_name: Model name (defaults to settings)
            api_url: API URL (defaults to OpenAI)
            timeout: Request timeout in seconds
        """
        super().__init__(
            api_url=api_url,
            model_name=model_name or getattr(settings, 'openai_model_name', 'gpt-4o-mini'),
            api_key=api_key or getattr(settings, 'openai_api_key', ''),
            timeout=timeout,
        )

    @property
    def provider_name(self) -> str:
        return "openai"

