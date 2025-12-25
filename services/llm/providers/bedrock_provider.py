"""
AWS Bedrock provider for Claude, Llama, Mistral, and other models.
"""

import json
from typing import Any, AsyncIterator

from config import settings, get_logger
from services.llm.provider import LLMProvider, LLMMessage, LLMResponse

logger = get_logger(__name__)


class BedrockProvider(LLMProvider):
    """
    LLM provider using AWS Bedrock.
    
    Supports multiple model families:
    - Anthropic Claude (claude-3-5-sonnet, claude-3-opus, claude-3-haiku)
    - Meta Llama 3 (llama3-70b-instruct, llama3-8b-instruct)
    - Mistral (mistral-large, mistral-small)
    - Amazon Titan
    - Cohere Command
    
    Requires boto3 and proper AWS credentials configured.
    """

    def __init__(
        self,
        model_id: str | None = None,
        region_name: str | None = None,
        profile_name: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        """
        Initialize the Bedrock provider.

        Args:
            model_id: Bedrock model ID (defaults to settings)
            region_name: AWS region (defaults to settings or environment)
            profile_name: AWS profile name (optional)
            timeout: Request timeout in seconds
        """
        self._model_id = model_id or getattr(settings, 'bedrock_model_id', 'anthropic.claude-3-5-sonnet-20241022-v2:0')
        self._region_name = region_name or getattr(settings, 'aws_region', 'us-east-1')
        self._profile_name = profile_name or getattr(settings, 'aws_profile', None)
        self._timeout = timeout
        
        # Default parameters
        self._default_temperature = settings.llm_temperature
        self._default_max_tokens = settings.llm_max_tokens
        
        # Lazy-load boto3 client
        self._client = None

    def _get_client(self):
        """Get or create boto3 Bedrock client."""
        if self._client is None:
            try:
                import boto3
                
                session_kwargs = {}
                if self._profile_name:
                    session_kwargs["profile_name"] = self._profile_name
                if self._region_name:
                    session_kwargs["region_name"] = self._region_name
                
                session = boto3.Session(**session_kwargs)
                self._client = session.client(
                    "bedrock-runtime",
                    region_name=self._region_name,
                )
            except ImportError:
                raise ImportError(
                    "boto3 is required for Bedrock provider. "
                    "Install with: pip install boto3"
                )
        return self._client

    @property
    def model_name(self) -> str:
        return self._model_id

    def _is_claude_model(self) -> bool:
        """Check if using Anthropic Claude model."""
        return "anthropic" in self._model_id.lower() or "claude" in self._model_id.lower()

    def _is_llama_model(self) -> bool:
        """Check if using Meta Llama model."""
        return "llama" in self._model_id.lower() or "meta" in self._model_id.lower()

    def _is_mistral_model(self) -> bool:
        """Check if using Mistral model."""
        return "mistral" in self._model_id.lower()

    def _build_claude_payload(
        self,
        messages: list[LLMMessage],
        temperature: float,
        max_tokens: int,
        stop: list[str] | None = None,
    ) -> dict[str, Any]:
        """Build payload for Anthropic Claude models."""
        # Extract system message
        system_content = None
        chat_messages = []
        
        for msg in messages:
            if msg.role == "system":
                system_content = msg.content
            else:
                chat_messages.append({
                    "role": msg.role,
                    "content": msg.content,
                })
        
        payload = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": chat_messages,
        }
        
        if system_content:
            payload["system"] = system_content
        
        if stop:
            payload["stop_sequences"] = stop
        
        return payload

    def _build_llama_payload(
        self,
        messages: list[LLMMessage],
        temperature: float,
        max_tokens: int,
    ) -> dict[str, Any]:
        """Build payload for Meta Llama models."""
        # Format messages into Llama prompt format
        prompt_parts = []
        
        for msg in messages:
            if msg.role == "system":
                prompt_parts.append(f"<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n{msg.content}<|eot_id|>")
            elif msg.role == "user":
                prompt_parts.append(f"<|start_header_id|>user<|end_header_id|>\n\n{msg.content}<|eot_id|>")
            elif msg.role == "assistant":
                prompt_parts.append(f"<|start_header_id|>assistant<|end_header_id|>\n\n{msg.content}<|eot_id|>")
        
        prompt_parts.append("<|start_header_id|>assistant<|end_header_id|>\n\n")
        prompt = "".join(prompt_parts)
        
        return {
            "prompt": prompt,
            "max_gen_len": max_tokens,
            "temperature": temperature,
        }

    def _build_mistral_payload(
        self,
        messages: list[LLMMessage],
        temperature: float,
        max_tokens: int,
    ) -> dict[str, Any]:
        """Build payload for Mistral models."""
        # Format for Mistral Instruct
        prompt_parts = []
        
        for msg in messages:
            if msg.role == "system":
                prompt_parts.append(f"<s>[INST] {msg.content}\n")
            elif msg.role == "user":
                prompt_parts.append(f"{msg.content} [/INST]")
            elif msg.role == "assistant":
                prompt_parts.append(f"{msg.content}</s>[INST] ")
        
        return {
            "prompt": "".join(prompt_parts),
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """Generate a completion using Bedrock."""
        temp = temperature if temperature is not None else self._default_temperature
        max_tok = max_tokens if max_tokens is not None else self._default_max_tokens

        # Build model-specific payload
        if self._is_claude_model():
            payload = self._build_claude_payload(messages, temp, max_tok, stop)
        elif self._is_llama_model():
            payload = self._build_llama_payload(messages, temp, max_tok)
        elif self._is_mistral_model():
            payload = self._build_mistral_payload(messages, temp, max_tok)
        else:
            # Generic payload for other models
            payload = {
                "inputText": "\n".join(f"{m.role}: {m.content}" for m in messages),
                "textGenerationConfig": {
                    "maxTokenCount": max_tok,
                    "temperature": temp,
                }
            }

        try:
            import asyncio
            
            client = self._get_client()
            
            # boto3 is synchronous, run in executor
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: client.invoke_model(
                    modelId=self._model_id,
                    body=json.dumps(payload),
                    contentType="application/json",
                    accept="application/json",
                )
            )
            
            response_body = json.loads(response["body"].read())
            
            # Parse response based on model type
            if self._is_claude_model():
                content = response_body.get("content", [{}])[0].get("text", "")
                usage = response_body.get("usage", {})
                input_tokens = usage.get("input_tokens", 0)
                output_tokens = usage.get("output_tokens", 0)
                finish_reason = response_body.get("stop_reason")
            elif self._is_llama_model():
                content = response_body.get("generation", "")
                input_tokens = response_body.get("prompt_token_count", 0)
                output_tokens = response_body.get("generation_token_count", 0)
                finish_reason = response_body.get("stop_reason")
            elif self._is_mistral_model():
                outputs = response_body.get("outputs", [{}])
                content = outputs[0].get("text", "") if outputs else ""
                input_tokens = 0  # Mistral doesn't provide token counts
                output_tokens = 0
                finish_reason = outputs[0].get("stop_reason") if outputs else None
            else:
                results = response_body.get("results", [{}])
                content = results[0].get("outputText", "") if results else ""
                input_tokens = response_body.get("inputTextTokenCount", 0)
                output_tokens = results[0].get("tokenCount", 0) if results else 0
                finish_reason = results[0].get("completionReason") if results else None

            logger.debug(
                "Bedrock completion generated",
                model=self._model_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

            return LLMResponse(
                content=content,
                model=self._model_id,
                usage={
                    "prompt_tokens": input_tokens,
                    "completion_tokens": output_tokens,
                    "total_tokens": input_tokens + output_tokens,
                },
                finish_reason=finish_reason,
                raw_response=response_body,
            )

        except Exception as e:
            logger.exception("Bedrock completion failed", error=str(e))
            raise

    async def stream(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Stream a completion using Bedrock."""
        temp = temperature if temperature is not None else self._default_temperature
        max_tok = max_tokens if max_tokens is not None else self._default_max_tokens

        # Build model-specific payload
        if self._is_claude_model():
            payload = self._build_claude_payload(messages, temp, max_tok, stop)
        elif self._is_llama_model():
            payload = self._build_llama_payload(messages, temp, max_tok)
        else:
            # For non-streaming models, fall back to complete
            response = await self.complete(messages, temperature, max_tokens, stop, **kwargs)
            yield response.content
            return

        try:
            import asyncio
            
            client = self._get_client()
            
            # For streaming, use invoke_model_with_response_stream
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: client.invoke_model_with_response_stream(
                    modelId=self._model_id,
                    body=json.dumps(payload),
                    contentType="application/json",
                    accept="application/json",
                )
            )
            
            # Process stream events
            for event in response.get("body", []):
                chunk = event.get("chunk")
                if chunk:
                    chunk_data = json.loads(chunk.get("bytes", b"{}").decode())
                    
                    if self._is_claude_model():
                        if chunk_data.get("type") == "content_block_delta":
                            delta = chunk_data.get("delta", {})
                            text = delta.get("text", "")
                            if text:
                                yield text
                    elif self._is_llama_model():
                        generation = chunk_data.get("generation", "")
                        if generation:
                            yield generation

        except Exception as e:
            logger.exception("Bedrock streaming failed", error=str(e))
            raise

    async def is_available(self) -> bool:
        """Check if Bedrock is available."""
        try:
            import asyncio
            
            client = self._get_client()
            
            # List foundation models to check availability
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: client.list_foundation_models()
            )
            return True
        except ImportError:
            logger.warning("boto3 not installed for Bedrock")
            return False
        except Exception as e:
            logger.warning("Bedrock not available", error=str(e))
            return False

