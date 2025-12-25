"""
Azure OpenAI provider.
"""

from typing import Any

from config import settings, get_logger
from services.llm.providers.base_openai import BaseOpenAICompatibleProvider

logger = get_logger(__name__)


class AzureOpenAIProvider(BaseOpenAICompatibleProvider):
    """
    LLM provider using Azure OpenAI Service.
    
    Azure uses a different URL structure and API versioning.
    """

    def __init__(
        self,
        endpoint: str | None = None,
        deployment_name: str | None = None,
        api_key: str | None = None,
        api_version: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        """
        Initialize the Azure OpenAI provider.

        Args:
            endpoint: Azure OpenAI endpoint (e.g., https://your-resource.openai.azure.com)
            deployment_name: Deployment name (model deployment)
            api_key: Azure API key
            api_version: API version (defaults to 2024-02-15-preview)
            timeout: Request timeout in seconds
        """
        self._endpoint = (endpoint or getattr(settings, 'azure_openai_endpoint', '')).rstrip("/")
        self._deployment_name = deployment_name or getattr(settings, 'azure_openai_deployment', '')
        self._api_version = api_version or getattr(settings, 'azure_openai_api_version', '2024-02-15-preview')
        
        # Build the API URL for Azure format
        api_url = f"{self._endpoint}/openai/deployments/{self._deployment_name}"
        
        super().__init__(
            api_url=api_url,
            model_name=self._deployment_name,
            api_key=api_key or getattr(settings, 'azure_openai_api_key', ''),
            timeout=timeout,
        )

    @property
    def provider_name(self) -> str:
        return "azure"

    def _get_headers(self) -> dict[str, str]:
        """Azure uses api-key header instead of Bearer token."""
        return {
            "Content-Type": "application/json",
            "api-key": self._api_key or "",
        }

    def _get_chat_endpoint(self) -> str:
        """Azure chat endpoint includes API version."""
        return f"{self._api_url}/chat/completions?api-version={self._api_version}"

    def _get_models_endpoint(self) -> str:
        """Azure models endpoint for health check."""
        return f"{self._endpoint}/openai/models?api-version={self._api_version}"

    def _build_payload(
        self,
        messages: list,
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        stream: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Azure doesn't need model in payload (it's in the URL)."""
        payload = super()._build_payload(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stop=stop,
            stream=stream,
            **kwargs,
        )
        # Azure deployment is in the URL, not the payload
        del payload["model"]
        return payload

