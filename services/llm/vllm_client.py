"""
vLLM provider for local LLM inference.
Supports OpenAI-compatible API endpoints.
"""

from typing import Any, AsyncIterator

import httpx

from config import settings, get_logger
from services.llm.provider import LLMProvider, LLMMessage, LLMResponse

logger = get_logger(__name__)


class VLLMProvider(LLMProvider):
    """
    LLM provider using vLLM's OpenAI-compatible API.
    
    vLLM is a high-throughput inference engine that provides
    an OpenAI-compatible API for local LLM deployment.
    """

    def __init__(
        self,
        api_url: str | None = None,
        model_name: str | None = None,
        api_key: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        """
        Initialize the vLLM provider.

        Args:
            api_url: vLLM API URL (defaults to settings)
            model_name: Model name (defaults to settings)
            api_key: Optional API key
            timeout: Request timeout in seconds
        """
        self._api_url = (api_url or settings.vllm_api_url).rstrip("/")
        self._model_name = model_name or settings.vllm_model_name
        self._api_key = api_key or settings.vllm_api_key
        self._timeout = timeout

        # Default parameters from settings
        self._default_temperature = settings.llm_temperature
        self._default_max_tokens = settings.llm_max_tokens
        self._default_top_p = settings.llm_top_p

    @property
    def model_name(self) -> str:
        return self._model_name

    def _get_headers(self) -> dict[str, str]:
        """Get request headers."""
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """Generate a completion using vLLM."""
        payload = {
            "model": self._model_name,
            "messages": self.format_messages(messages),
            "temperature": temperature if temperature is not None else self._default_temperature,
            "max_tokens": max_tokens if max_tokens is not None else self._default_max_tokens,
            "top_p": kwargs.get("top_p", self._default_top_p),
        }

        if stop:
            payload["stop"] = stop

        # Add any additional kwargs
        for key in ["frequency_penalty", "presence_penalty", "seed"]:
            if key in kwargs:
                payload[key] = kwargs[key]

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    f"{self._api_url}/chat/completions",
                    json=payload,
                    headers=self._get_headers(),
                )
                response.raise_for_status()
                data = response.json()

            # Parse response
            choice = data["choices"][0]
            content = choice["message"]["content"]
            usage = data.get("usage", {})

            logger.debug(
                "LLM completion generated",
                model=self._model_name,
                input_tokens=usage.get("prompt_tokens"),
                output_tokens=usage.get("completion_tokens"),
            )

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

        except httpx.HTTPStatusError as e:
            logger.error(
                "vLLM API error",
                status_code=e.response.status_code,
                error=str(e),
            )
            raise
        except Exception as e:
            logger.exception("vLLM completion failed", error=str(e))
            raise

    async def stream(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Stream a completion using vLLM."""
        payload = {
            "model": self._model_name,
            "messages": self.format_messages(messages),
            "temperature": temperature if temperature is not None else self._default_temperature,
            "max_tokens": max_tokens if max_tokens is not None else self._default_max_tokens,
            "top_p": kwargs.get("top_p", self._default_top_p),
            "stream": True,
        }

        if stop:
            payload["stop"] = stop

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                async with client.stream(
                    "POST",
                    f"{self._api_url}/chat/completions",
                    json=payload,
                    headers=self._get_headers(),
                ) as response:
                    response.raise_for_status()

                    async for line in response.aiter_lines():
                        if not line or line == "data: [DONE]":
                            continue
                        if line.startswith("data: "):
                            import json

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
                "vLLM streaming error",
                status_code=e.response.status_code,
                error=str(e),
            )
            raise
        except Exception as e:
            logger.exception("vLLM streaming failed", error=str(e))
            raise

    async def is_available(self) -> bool:
        """Check if vLLM is available."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    f"{self._api_url}/models",
                    headers=self._get_headers(),
                )
                response.raise_for_status()
                return True
        except Exception as e:
            logger.warning("vLLM not available", error=str(e))
            return False


class OllamaProvider(LLMProvider):
    """
    LLM provider using Ollama for local inference.
    Alternative to vLLM for smaller deployments.
    """

    def __init__(
        self,
        api_url: str | None = None,
        model_name: str | None = None,
        timeout: float = 300.0,  # Increased to 5 minutes for Ollama (can be slow)
    ) -> None:
        """
        Initialize the Ollama provider.

        Args:
            api_url: Ollama API URL (defaults to settings)
            model_name: Model name (defaults to settings)
            timeout: Request timeout in seconds (default: 300 for Ollama)
        """
        self._api_url = (api_url or settings.ollama_api_url).rstrip("/")
        self._model_name = model_name or settings.ollama_model_name
        self._timeout = timeout

        # Default parameters from settings
        self._default_temperature = settings.llm_temperature
        self._default_max_tokens = settings.llm_max_tokens

    @property
    def model_name(self) -> str:
        return self._model_name

    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """Generate a completion using Ollama."""
        payload = {
            "model": self._model_name,
            "messages": self.format_messages(messages),
            "stream": False,
            "options": {
                "temperature": temperature if temperature is not None else self._default_temperature,
                "num_predict": max_tokens if max_tokens is not None else self._default_max_tokens,
            },
        }

        if stop:
            payload["options"]["stop"] = stop

        try:
            # Use retry logic for Ollama (can be slow/unreliable)
            from services.llm.utils.retry import retry_with_backoff
            
            async def _make_request():
                # Create timeout with separate connect and read timeouts
                timeout = httpx.Timeout(
                    connect=10.0,  # 10 seconds to connect
                    read=self._timeout,  # Full timeout for reading response
                    write=10.0,  # 10 seconds to write request
                    pool=10.0,  # 10 seconds to get connection from pool
                )
                
                async with httpx.AsyncClient(timeout=timeout) as client:
                    response = await client.post(
                        f"{self._api_url}/api/chat",
                        json=payload,
                    )
                    response.raise_for_status()
                    data = response.json()
                    return data
            
            # Retry with backoff for transient errors
            data = await retry_with_backoff(
                _make_request,
                max_retries=2,  # Fewer retries for Ollama (it's local)
                initial_delay=2.0,
                max_delay=30.0,  # Shorter max delay for local service
                retryable_status_codes={500, 502, 503},  # Don't retry 429 for Ollama
                retryable_exceptions=(httpx.TimeoutException, httpx.ConnectError),
            )

            content = data.get("message", {}).get("content", "")

            # Ollama provides different usage format
            prompt_eval_count = data.get("prompt_eval_count", 0)
            eval_count = data.get("eval_count", 0)

            return LLMResponse(
                content=content,
                model=self._model_name,
                usage={
                    "prompt_tokens": prompt_eval_count,
                    "completion_tokens": eval_count,
                    "total_tokens": prompt_eval_count + eval_count,
                },
                finish_reason=data.get("done_reason"),
                raw_response=data,
            )

        except Exception as e:
            logger.exception("Ollama completion failed", error=str(e))
            raise

    async def stream(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Stream a completion using Ollama."""
        payload = {
            "model": self._model_name,
            "messages": self.format_messages(messages),
            "stream": True,
            "options": {
                "temperature": temperature if temperature is not None else self._default_temperature,
                "num_predict": max_tokens if max_tokens is not None else self._default_max_tokens,
            },
        }

        if stop:
            payload["options"]["stop"] = stop

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                async with client.stream(
                    "POST",
                    f"{self._api_url}/api/chat",
                    json=payload,
                ) as response:
                    response.raise_for_status()

                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        import json

                        try:
                            data = json.loads(line)
                            content = data.get("message", {}).get("content", "")
                            if content:
                                yield content
                        except json.JSONDecodeError:
                            continue

        except Exception as e:
            logger.exception("Ollama streaming failed", error=str(e))
            raise

    async def is_available(self) -> bool:
        """Check if Ollama is available."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(f"{self._api_url}/api/tags")
                response.raise_for_status()
                return True
        except Exception as e:
            logger.warning("Ollama not available", error=str(e))
            return False

