"""
Base OpenAI-compatible provider.
Many providers (OpenAI, Azure, Groq, vLLM) use the same API format.
"""

import json
from typing import Any, AsyncIterator

import httpx

from config import settings, get_logger
from services.llm.provider import LLMProvider, LLMMessage, LLMResponse

logger = get_logger(__name__)


class BaseOpenAICompatibleProvider(LLMProvider):
    """
    Base class for OpenAI-compatible API providers.
    
    Provides shared implementation for providers that follow the OpenAI API format:
    - OpenAI
    - Azure OpenAI
    - Groq
    - vLLM
    - Together AI
    - Anyscale
    - etc.
    """

    def __init__(
        self,
        api_url: str,
        model_name: str,
        api_key: str | None = None,
        timeout: float = 120.0,
        default_temperature: float | None = None,
        default_max_tokens: int | None = None,
        default_top_p: float | None = None,
    ) -> None:
        """
        Initialize the OpenAI-compatible provider.

        Args:
            api_url: API base URL
            model_name: Model identifier
            api_key: API key for authentication
            timeout: Request timeout in seconds
            default_temperature: Default temperature
            default_max_tokens: Default max tokens
            default_top_p: Default top-p sampling
        """
        self._api_url = api_url.rstrip("/")
        self._model_name = model_name
        self._api_key = api_key
        self._timeout = timeout
        
        # Default parameters
        self._default_temperature = default_temperature or settings.llm_temperature
        self._default_max_tokens = default_max_tokens or settings.llm_max_tokens
        self._default_top_p = default_top_p or settings.llm_top_p

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def provider_name(self) -> str:
        """Override in subclasses to identify the provider."""
        return "openai-compatible"

    def _get_headers(self) -> dict[str, str]:
        """Get request headers. Override for custom auth."""
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def _get_chat_endpoint(self) -> str:
        """Get chat completions endpoint. Override if different."""
        return f"{self._api_url}/chat/completions"

    def _get_models_endpoint(self) -> str:
        """Get models list endpoint for health check."""
        return f"{self._api_url}/models"

    def _build_payload(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        stream: bool = False,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Build request payload. Override for custom fields."""
        payload = {
            "model": self._model_name,
            "messages": self.format_messages(messages),
            "temperature": temperature if temperature is not None else self._default_temperature,
            "max_tokens": max_tokens if max_tokens is not None else self._default_max_tokens,
            "top_p": kwargs.get("top_p", self._default_top_p),
        }

        if stream:
            payload["stream"] = True

        if stop:
            payload["stop"] = stop

        # Add common optional parameters
        for key in ["frequency_penalty", "presence_penalty", "seed", "response_format"]:
            if key in kwargs:
                payload[key] = kwargs[key]

        return payload

    def _parse_response(self, data: dict[str, Any]) -> LLMResponse:
        """Parse API response. Override for custom response format."""
        choice = data["choices"][0]
        content = choice["message"]["content"]
        usage = data.get("usage", {})

        return LLMResponse(
            content=content,
            model=data.get("model", self._model_name),
            usage={
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0),
            },
            finish_reason=choice.get("finish_reason"),
            raw_response=data,
        )

    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """Generate a completion with automatic retry for rate limits."""
        from services.llm.utils.retry import retry_with_backoff
        
        payload = self._build_payload(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stop=stop,
            stream=False,
            **kwargs,
        )

        async def _make_request() -> LLMResponse:
            """Inner function for retry logic."""
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    self._get_chat_endpoint(),
                    json=payload,
                    headers=self._get_headers(),
                )
                response.raise_for_status()
                data = response.json()

            result = self._parse_response(data)
            
            logger.debug(
                "LLM completion generated",
                provider=self.provider_name,
                model=self._model_name,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
            )

            return result

        try:
            # Use retry logic for rate limits and transient errors
            result = await retry_with_backoff(
                _make_request,
                max_retries=3,
                initial_delay=2.0,
                max_delay=60.0,
                retryable_status_codes={429, 503, 502, 500},
            )
            return result

        except httpx.HTTPStatusError as e:
            # Log the actual error response body for debugging
            try:
                error_body = e.response.text
            except Exception:
                error_body = "Could not read error body"
            
            status_code = e.response.status_code
            logger.error(
                f"{self.provider_name} API error",
                status_code=status_code,
                error=str(e),
                response_body=error_body[:500],  # Limit response body length
            )
            
            # Provide helpful hints for common errors
            if status_code == 429:
                logger.error(
                    "Rate limit exceeded",
                    provider=self.provider_name,
                    hint="Consider using a local LLM provider (Ollama/vLLM) to avoid rate limits",
                )
            elif status_code == 401:
                logger.error(
                    "Authentication failed",
                    provider=self.provider_name,
                    hint="Check API key configuration",
                )
            
            raise
        except Exception as e:
            logger.exception(f"{self.provider_name} completion failed", error=str(e))
            raise

    async def stream(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Stream a completion."""
        payload = self._build_payload(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stop=stop,
            stream=True,
            **kwargs,
        )

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                async with client.stream(
                    "POST",
                    self._get_chat_endpoint(),
                    json=payload,
                    headers=self._get_headers(),
                ) as response:
                    response.raise_for_status()

                    async for line in response.aiter_lines():
                        if not line or line == "data: [DONE]":
                            continue
                        if line.startswith("data: "):
                            try:
                                data = json.loads(line[6:])
                                delta = data["choices"][0].get("delta", {})
                                content = delta.get("content", "")
                                if content:
                                    yield content
                            except json.JSONDecodeError:
                                continue

        except httpx.HTTPStatusError as e:
            logger.error(
                f"{self.provider_name} streaming error",
                status_code=e.response.status_code,
                error=str(e),
            )
            raise
        except Exception as e:
            logger.exception(f"{self.provider_name} streaming failed", error=str(e))
            raise

    async def is_available(self) -> bool:
        """Check if the provider is available."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    self._get_models_endpoint(),
                    headers=self._get_headers(),
                )
                response.raise_for_status()
                return True
        except Exception as e:
            logger.warning(f"{self.provider_name} not available", error=str(e))
            return False

