"""
Google Gemini provider.
"""

import asyncio
import json
from typing import Any, AsyncIterator

import httpx

from config import settings, get_logger
from services.llm.provider import LLMProvider, LLMMessage, LLMResponse

logger = get_logger(__name__)


class GeminiProvider(LLMProvider):
    """
    LLM provider using Google's Gemini API.
    
    Gemini uses a different API format than OpenAI.
    
    Supported models:
    - gemini-1.5-pro
    - gemini-1.5-flash
    - gemini-1.0-pro
    """

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        """
        Initialize the Gemini provider.

        Args:
            api_key: Google AI API key (defaults to settings)
            model_name: Model name (defaults to settings)
            timeout: Request timeout in seconds
        """
        self._api_key = api_key or getattr(settings, 'gemini_api_key', '')
        self._model_name = model_name or getattr(settings, 'gemini_model_name', 'gemini-1.5-flash')
        self._timeout = timeout
        self._base_url = "https://generativelanguage.googleapis.com/v1beta"
        
        # Default parameters
        self._default_temperature = settings.llm_temperature
        self._default_max_tokens = settings.llm_max_tokens

    @property
    def model_name(self) -> str:
        return self._model_name

    def _convert_messages(self, messages: list[LLMMessage]) -> tuple[str | None, list[dict]]:
        """
        Convert messages to Gemini format.
        
        Returns:
            Tuple of (system_instruction, contents)
        """
        system_instruction = None
        contents = []
        
        for msg in messages:
            if msg.role == "system":
                system_instruction = msg.content
            else:
                role = "user" if msg.role == "user" else "model"
                contents.append({
                    "role": role,
                    "parts": [{"text": msg.content}]
                })
        
        return system_instruction, contents

    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """Generate a completion using Gemini."""
        system_instruction, contents = self._convert_messages(messages)
        
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": temperature if temperature is not None else self._default_temperature,
                "maxOutputTokens": max_tokens if max_tokens is not None else self._default_max_tokens,
                "topP": kwargs.get("top_p", settings.llm_top_p),
            }
        }
        
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
        
        if stop:
            payload["generationConfig"]["stopSequences"] = stop

        url = f"{self._base_url}/models/{self._model_name}:generateContent?key={self._api_key}"

        # Retry logic for rate limiting
        max_retries = 3
        retry_delay = 1.0
        data = None
        
        for attempt in range(max_retries):
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(
                        url,
                        json=payload,
                        headers={"Content-Type": "application/json"},
                    )
                    
                    # Handle rate limiting with exponential backoff
                    if response.status_code == 429:
                        if attempt < max_retries - 1:
                            wait_time = retry_delay * (2 ** attempt)
                            logger.warning(
                                "Rate limited, retrying",
                                attempt=attempt + 1,
                                wait_seconds=wait_time,
                            )
                            await asyncio.sleep(wait_time)
                            continue
                        else:
                            response.raise_for_status()
                    
                    response.raise_for_status()
                    data = response.json()
                    break
            except httpx.HTTPStatusError as e:
                if e.response.status_code == 429 and attempt < max_retries - 1:
                    wait_time = retry_delay * (2 ** attempt)
                    logger.warning(
                        "Rate limited, retrying",
                        attempt=attempt + 1,
                        wait_seconds=wait_time,
                    )
                    await asyncio.sleep(wait_time)
                    continue
                logger.error(
                    "Gemini API error",
                    status_code=e.response.status_code,
                    error=str(e),
                )
                raise
            except Exception as e:
                if attempt == max_retries - 1:
                    logger.exception("Gemini completion failed", error=str(e))
                    raise
                wait_time = retry_delay * (2 ** attempt)
                await asyncio.sleep(wait_time)
                continue

        if data is None:
            raise ValueError("Failed to get response from Gemini after retries")

        # Parse Gemini response
        candidates = data.get("candidates", [])
        if not candidates:
            raise ValueError("No candidates in Gemini response")
        
        content = ""
        parts = candidates[0].get("content", {}).get("parts", [])
        for part in parts:
            if "text" in part:
                content += part["text"]

        # Token usage
        usage_metadata = data.get("usageMetadata", {})
        
        logger.debug(
            "Gemini completion generated",
            model=self._model_name,
            input_tokens=usage_metadata.get("promptTokenCount"),
            output_tokens=usage_metadata.get("candidatesTokenCount"),
        )

        return LLMResponse(
            content=content,
            model=self._model_name,
            usage={
                "prompt_tokens": usage_metadata.get("promptTokenCount", 0),
                "completion_tokens": usage_metadata.get("candidatesTokenCount", 0),
                "total_tokens": usage_metadata.get("totalTokenCount", 0),
            },
            finish_reason=candidates[0].get("finishReason"),
            raw_response=data,
        )

    async def stream(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Stream a completion using Gemini."""
        system_instruction, contents = self._convert_messages(messages)
        
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": temperature if temperature is not None else self._default_temperature,
                "maxOutputTokens": max_tokens if max_tokens is not None else self._default_max_tokens,
            }
        }
        
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
        
        if stop:
            payload["generationConfig"]["stopSequences"] = stop

        url = f"{self._base_url}/models/{self._model_name}:streamGenerateContent?key={self._api_key}&alt=sse"

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                async with client.stream(
                    "POST",
                    url,
                    json=payload,
                    headers={"Content-Type": "application/json"},
                ) as response:
                    response.raise_for_status()

                    async for line in response.aiter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        try:
                            data = json.loads(line[6:])
                            candidates = data.get("candidates", [])
                            if candidates:
                                parts = candidates[0].get("content", {}).get("parts", [])
                                for part in parts:
                                    if "text" in part:
                                        yield part["text"]
                        except json.JSONDecodeError:
                            continue

        except Exception as e:
            logger.exception("Gemini streaming failed", error=str(e))
            raise

    async def is_available(self) -> bool:
        """Check if Gemini is available."""
        try:
            url = f"{self._base_url}/models?key={self._api_key}"
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(url)
                response.raise_for_status()
                return True
        except Exception as e:
            logger.warning("Gemini not available", error=str(e))
            return False

