"""
LLM services for the Policy-to-Rules Generator.
Provides provider-agnostic LLM interface with multiple backend support.

Supported Providers:
- vLLM: High-performance local inference
- Ollama: Easy local LLM deployment
- OpenAI: GPT-4, GPT-4o, GPT-3.5-turbo
- Azure OpenAI: Azure-hosted OpenAI models
- AWS Bedrock: Claude, Llama, Mistral, Titan
- Google Gemini: Gemini 1.5 Pro/Flash
- Groq: Ultra-fast LPU inference

Usage:
    from services.llm import get_llm_provider, LLMFactory
    
    # Get provider based on settings
    provider = get_llm_provider()
    
    # Or create specific provider
    provider = LLMFactory.create("openai")
    
    # Generate completion
    response = await provider.complete([
        LLMMessage(role="user", content="Hello!")
    ])
"""

from services.llm.provider import LLMProvider, LLMMessage, LLMResponse
from services.llm.factory import (
    LLMFactory,
    ProviderType,
    get_llm_provider,
    reset_llm_provider,
    check_llm_health,
)

__all__ = [
    # Core interfaces
    "LLMProvider",
    "LLMMessage",
    "LLMResponse",
    # Factory
    "LLMFactory",
    "ProviderType",
    "get_llm_provider",
    "reset_llm_provider",
    "check_llm_health",
]
