"""
Groq provider for ultra-fast inference.
"""

from config import settings
from services.llm.providers.base_openai import BaseOpenAICompatibleProvider


class GroqProvider(BaseOpenAICompatibleProvider):
    """
    LLM provider using Groq's ultra-fast inference API.
    
    Groq uses custom LPU (Language Processing Unit) hardware for 
    extremely fast inference speeds. API is OpenAI-compatible.
    
    Supported models:
    - llama-3.1-70b-versatile
    - llama-3.1-8b-instant
    - llama3-groq-70b-8192-tool-use-preview
    - mixtral-8x7b-32768
    - gemma2-9b-it
    """

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
        timeout: float = 60.0,  # Groq is fast, shorter timeout
    ) -> None:
        """
        Initialize the Groq provider.

        Args:
            api_key: Groq API key (defaults to settings)
            model_name: Model name (defaults to settings)
            timeout: Request timeout in seconds
        """
        super().__init__(
            api_url="https://api.groq.com/openai/v1",
            model_name=model_name or getattr(settings, 'groq_model_name', 'llama-3.1-70b-versatile'),
            api_key=api_key or getattr(settings, 'groq_api_key', ''),
            timeout=timeout,
        )

    @property
    def provider_name(self) -> str:
        return "groq"

