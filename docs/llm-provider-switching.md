# LLM Provider Switching Guide

## Overview

The Policy-to-Rules Generator application supports **7 different LLM providers** and allows seamless switching between them without code changes. The system uses a **Factory Pattern** with a unified interface, making provider switching as simple as changing an environment variable.

## Supported Providers

| Provider | Type | Use Case | Speed | Cost |
|----------|------|----------|-------|------|
| **vLLM** | Local | Production (GPU required) | Very Fast | Free (self-hosted) |
| **Ollama** | Local | Development/Testing | Fast | Free (self-hosted) |
| **OpenAI** | Cloud | Production | Fast | Pay-per-use |
| **Azure OpenAI** | Cloud | Enterprise | Fast | Pay-per-use |
| **AWS Bedrock** | Cloud | Enterprise (AWS) | Fast | Pay-per-use |
| **Google Gemini** | Cloud | Production | Fast | Pay-per-use |
| **Groq** | Cloud | Ultra-fast inference | Very Fast | Pay-per-use |

## Architecture

### Factory Pattern

The application uses a **Factory Pattern** (`LLMFactory`) that:

1. **Lazy-loads** provider implementations to avoid circular imports
2. **Registers** all available providers at runtime
3. **Creates** provider instances based on configuration
4. **Provides** a unified interface (`LLMProvider`) for all providers

### Provider Interface

All providers implement the `LLMProvider` abstract base class, which defines:

```python
class LLMProvider(ABC):
    @property
    @abstractmethod
    def model_name(self) -> str: ...
    
    @abstractmethod
    async def complete(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> LLMResponse: ...
    
    @abstractmethod
    async def stream(
        self,
        messages: list[LLMMessage],
        temperature: float | None = None,
        max_tokens: int | None = None,
        stop: list[str] | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]: ...
    
    @abstractmethod
    async def is_available(self) -> bool: ...
```

This ensures **all providers have the same interface**, making switching transparent to the application code.

## How to Switch Providers

### Method 1: Environment Variable (Recommended)

The simplest way to switch providers is by setting the `LLM_PROVIDER` environment variable:

```bash
# Switch to Groq
export LLM_PROVIDER=groq
export GROQ_API_KEY=your_api_key_here

# Switch to OpenAI
export LLM_PROVIDER=openai
export OPENAI_API_KEY=your_api_key_here

# Switch to Ollama (local)
export LLM_PROVIDER=ollama
export OLLAMA_API_URL=http://localhost:11434
export OLLAMA_MODEL_NAME=mistral:7b
```

### Method 2: .env File

Edit your `.env` file (or create from `env.example`):

```env
# Choose your provider
LLM_PROVIDER=groq

# Provider-specific settings
GROQ_API_KEY=your_api_key_here
GROQ_MODEL_NAME=llama-3.1-70b-versatile
```

### Method 3: Docker Compose

In `docker-compose.yml`, set the environment variable:

```yaml
services:
  app:
    environment:
      LLM_PROVIDER: ${LLM_PROVIDER:-groq}  # Default to groq
      GROQ_API_KEY: ${GROQ_API_KEY:-}
      GROQ_MODEL_NAME: ${GROQ_MODEL_NAME:-llama-3.1-70b-versatile}
```

Then restart the container:

```bash
docker-compose up -d app
```

### Method 4: Runtime (Programmatic)

You can also switch providers programmatically in code:

```python
from services.llm.factory import get_llm_provider, reset_llm_provider

# Reset current provider
reset_llm_provider()

# Get new provider
provider = get_llm_provider(provider_type="groq", force_new=True)
```

## Provider-Specific Configuration

Each provider requires different configuration settings. Here's a complete guide:

### 1. vLLM (Local High-Performance)

**Best for:** Production environments with GPU access

**Requirements:**
- vLLM server running
- GPU with CUDA support
- Python environment with vLLM installed

**Configuration:**
```env
LLM_PROVIDER=vllm
VLLM_API_URL=http://localhost:8080/v1
VLLM_MODEL_NAME=meta-llama/Llama-3.1-8B-Instruct
VLLM_API_KEY=  # Optional, if authentication is enabled
```

**Setup:**
```bash
# Start vLLM server
python -m vllm.entrypoints.openai.api_server \
  --model meta-llama/Llama-3.1-8B-Instruct \
  --port 8080
```

**Advantages:**
- Very fast inference (GPU-accelerated)
- No API costs
- Full control over model and infrastructure
- Supports continuous batching

**Disadvantages:**
- Requires GPU hardware
- More complex setup
- Requires model management

---

### 2. Ollama (Local Easy Deployment)

**Best for:** Development, testing, and small-scale deployments

**Requirements:**
- Ollama installed and running
- Sufficient RAM for model (typically 8GB+)

**Configuration:**
```env
LLM_PROVIDER=ollama
OLLAMA_API_URL=http://localhost:11434
OLLAMA_MODEL_NAME=mistral:7b
```

**Setup:**
```bash
# Install Ollama (see https://ollama.ai)
# Pull a model
ollama pull mistral:7b

# Start Ollama (usually runs as a service)
ollama serve
```

**Advantages:**
- Easy installation and setup
- No API costs
- Good for development
- Supports many open-source models

**Disadvantages:**
- Slower than vLLM (CPU/limited GPU)
- Limited to models available in Ollama
- May require significant RAM

---

### 3. OpenAI

**Best for:** Production with high-quality models

**Requirements:**
- OpenAI API key
- Internet connection

**Configuration:**
```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL_NAME=gpt-4o-mini
OPENAI_API_URL=https://api.openai.com/v1  # Optional, for proxies
```

**Available Models:**
- `gpt-4o` - Most capable
- `gpt-4o-mini` - Fast and cost-effective (recommended)
- `gpt-4-turbo` - High performance
- `gpt-3.5-turbo` - Fast and cheap

**Advantages:**
- High-quality models
- Reliable API
- Good documentation
- Fast response times

**Disadvantages:**
- Pay-per-use pricing
- Requires internet connection
- Rate limits may apply

---

### 4. Azure OpenAI

**Best for:** Enterprise deployments on Azure

**Requirements:**
- Azure subscription
- Azure OpenAI resource created
- API key and endpoint

**Configuration:**
```env
LLM_PROVIDER=azure
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com
AZURE_OPENAI_API_KEY=your_api_key
AZURE_OPENAI_DEPLOYMENT=your-deployment-name
AZURE_OPENAI_API_VERSION=2024-02-15-preview
```

**Setup:**
1. Create Azure OpenAI resource in Azure Portal
2. Deploy a model (e.g., gpt-4, gpt-35-turbo)
3. Get endpoint and API key
4. Configure environment variables

**Advantages:**
- Enterprise-grade security
- Data residency options
- Integration with Azure services
- SLA guarantees

**Disadvantages:**
- Requires Azure subscription
- More complex setup
- Pay-per-use pricing

---

### 5. AWS Bedrock

**Best for:** Enterprise deployments on AWS

**Requirements:**
- AWS account
- AWS credentials (IAM role, profile, or environment variables)
- Bedrock access enabled

**Configuration:**
```env
LLM_PROVIDER=bedrock
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
AWS_REGION=us-east-1
AWS_PROFILE=  # Optional, if using named profile
```

**Available Models:**
- `anthropic.claude-3-5-sonnet-20241022-v2:0` - Claude 3.5 Sonnet
- `anthropic.claude-3-opus-20240229-v1:0` - Claude 3 Opus
- `meta.llama3-1-70b-instruct` - Llama 3.1 70B
- `mistral.mistral-large-2402-v1:0` - Mistral Large

**Setup:**
1. Enable Bedrock in AWS Console
2. Request access to desired models
3. Configure AWS credentials
4. Set environment variables

**Advantages:**
- Access to multiple model providers
- Enterprise security
- Integration with AWS services
- Pay-per-use pricing

**Disadvantages:**
- Requires AWS account
- Model access must be requested
- More complex setup

---

### 6. Google Gemini

**Best for:** Production with Google AI models

**Requirements:**
- Google AI API key
- Internet connection

**Configuration:**
```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_api_key
GEMINI_MODEL_NAME=gemini-1.5-flash
```

**Available Models:**
- `gemini-1.5-pro` - Most capable
- `gemini-1.5-flash` - Fast and efficient (recommended)
- `gemini-1.0-pro` - Standard model

**Advantages:**
- High-quality models
- Good performance
- Competitive pricing
- Fast response times

**Disadvantages:**
- Pay-per-use pricing
- Requires internet connection
- Rate limits may apply

---

### 7. Groq

**Best for:** Ultra-fast inference requirements

**Requirements:**
- Groq API key
- Internet connection

**Configuration:**
```env
LLM_PROVIDER=groq
GROQ_API_KEY=your_api_key
GROQ_MODEL_NAME=llama-3.1-70b-versatile
```

**Available Models:**
- `llama-3.1-70b-versatile` - Most capable
- `llama-3.1-8b-instant` - Fast and efficient
- `mixtral-8x7b-32768` - Mixtral model
- `gemma2-9b-it` - Gemma model

**Advantages:**
- **Extremely fast** inference (LPU hardware)
- Competitive pricing
- Good for high-throughput scenarios
- OpenAI-compatible API

**Disadvantages:**
- Pay-per-use pricing
- Requires internet connection
- Limited model selection

---

## Common LLM Parameters

These parameters apply to **all providers** and can be configured globally:

```env
# Temperature (0.0 = deterministic, 2.0 = creative)
LLM_TEMPERATURE=0.1

# Maximum tokens in response
LLM_MAX_TOKENS=4096

# Top-p sampling (nucleus sampling)
LLM_TOP_P=0.9
```

These can also be overridden per-request in code.

## How the Application Uses Providers

### 1. Provider Initialization

When the application starts, it reads the `LLM_PROVIDER` setting:

```python
# In config/settings.py
llm_provider: Literal["vllm", "ollama", "openai", "azure", "bedrock", "gemini", "groq"] = Field(
    default="vllm", description="LLM provider to use"
)
```

### 2. Provider Creation

The factory creates the appropriate provider instance:

```python
# In services/llm/factory.py
def get_llm_provider(provider_type: ProviderType | None = None) -> LLMProvider:
    provider_type = provider_type or settings.llm_provider
    return LLMFactory.create(provider_type)
```

### 3. Usage in Services

Services use the provider through the unified interface:

```python
# In services/extraction/simple_extractor.py
from services.llm.factory import create_llm_provider

llm = create_llm_provider()  # Gets configured provider
response = await llm.complete(messages=[...])
```

### 4. Singleton Pattern

The application uses a **singleton pattern** to cache the provider instance:

```python
# Global provider instance (cached)
_llm_provider: LLMProvider | None = None

def get_llm_provider(force_new: bool = False) -> LLMProvider:
    global _llm_provider
    if _llm_provider is None or force_new:
        _llm_provider = LLMFactory.create()
    return _llm_provider
```

This ensures:
- **Single instance** per application lifecycle
- **Efficient** resource usage
- **Easy switching** by calling `reset_llm_provider()` then `get_llm_provider()`

## Switching Providers at Runtime

### For Docker Containers

1. **Update environment variable:**
   ```bash
   # Set in docker-compose.yml or as environment variable
   export LLM_PROVIDER=groq
   export GROQ_API_KEY=your_key
   ```

2. **Restart the container:**
   ```bash
   docker-compose restart app
   ```

3. **Verify the switch:**
   ```bash
   docker exec policy-rules-app printenv LLM_PROVIDER
   ```

### For Development

1. **Update .env file:**
   ```env
   LLM_PROVIDER=groq
   GROQ_API_KEY=your_key
   ```

2. **Restart the application:**
   ```bash
   # If using uvicorn directly
   uvicorn main:app --reload
   
   # If using Docker
   docker-compose restart app
   ```

### Programmatic Switching

```python
from services.llm.factory import reset_llm_provider, get_llm_provider

# Reset current provider
reset_llm_provider()

# Get new provider (will use new settings)
provider = get_llm_provider(provider_type="groq", force_new=True)
```

## Verification

### Check Current Provider

**Via Environment:**
```bash
# In container
docker exec policy-rules-app printenv LLM_PROVIDER

# In application logs
docker logs policy-rules-app | grep "Creating LLM provider"
```

**Via API:**
```bash
# Health check endpoint (if implemented)
curl http://localhost:8000/api/v1/health
```

**Via Code:**
```python
from config import settings
print(f"Current provider: {settings.llm_provider}")
```

### Test Provider Availability

```python
from services.llm.factory import get_llm_provider

provider = get_llm_provider()
is_available = await provider.is_available()
print(f"Provider available: {is_available}")
```

## Troubleshooting

### Provider Not Found

**Error:** `ValueError: Unsupported LLM provider: xyz`

**Solution:**
- Check that the provider name is spelled correctly
- Verify it's one of: `vllm`, `ollama`, `openai`, `azure`, `bedrock`, `gemini`, `groq`
- Check environment variable is set correctly

### Provider Not Responding

**Error:** `Provider not available` or connection errors

**Solutions:**
1. **For local providers (vLLM, Ollama):**
   - Verify the service is running
   - Check the API URL is correct
   - Ensure network connectivity (Docker networking)

2. **For cloud providers:**
   - Verify API key is set correctly
   - Check internet connectivity
   - Verify API key has proper permissions
   - Check rate limits haven't been exceeded

### Configuration Not Applied

**Issue:** Changes to environment variables not taking effect

**Solutions:**
1. **Restart the application:**
   ```bash
   docker-compose restart app
   ```

2. **Check environment variable precedence:**
   - Docker Compose environment variables override .env
   - System environment variables override Docker Compose
   - Verify variable names match exactly (case-sensitive in some contexts)

3. **Clear provider cache:**
   ```python
   from services.llm.factory import reset_llm_provider
   reset_llm_provider()
   ```

## Best Practices

### 1. Use Environment Variables

Always use environment variables for provider configuration, never hardcode:

```python
# ✅ Good
provider = get_llm_provider()  # Uses settings.llm_provider

# ❌ Bad
provider = LLMFactory.create("openai")  # Hardcoded
```

### 2. Provider-Specific Settings

Keep provider-specific settings in `.env` or environment:

```env
# Provider selection
LLM_PROVIDER=groq

# Provider-specific (only Groq settings needed)
GROQ_API_KEY=your_key
GROQ_MODEL_NAME=llama-3.1-70b-versatile

# Common settings (apply to all)
LLM_TEMPERATURE=0.1
LLM_MAX_TOKENS=4096
```

### 3. Health Checks

Implement health checks for providers:

```python
from services.llm.factory import check_llm_health

is_healthy, error = await check_llm_health()
if not is_healthy:
    logger.error(f"LLM provider unhealthy: {error}")
```

### 4. Fallback Strategy

Consider implementing fallback logic:

```python
providers = ["groq", "openai", "ollama"]
for provider_name in providers:
    try:
        provider = get_llm_provider(provider_type=provider_name, force_new=True)
        if await provider.is_available():
            break
    except Exception as e:
        logger.warning(f"Provider {provider_name} unavailable: {e}")
        continue
```

### 5. Testing Different Providers

Test your application with different providers:

```bash
# Test with Groq
LLM_PROVIDER=groq python -m pytest

# Test with Ollama
LLM_PROVIDER=ollama python -m pytest

# Test with OpenAI
LLM_PROVIDER=openai python -m pytest
```

## Code Examples

### Example 1: Switching in Docker Compose

```yaml
# docker-compose.yml
services:
  app:
    environment:
      # Switch to Groq
      LLM_PROVIDER: groq
      GROQ_API_KEY: ${GROQ_API_KEY}
      GROQ_MODEL_NAME: llama-3.1-70b-versatile
      
      # Or switch to Ollama
      # LLM_PROVIDER: ollama
      # OLLAMA_API_URL: http://ollama:11434
      # OLLAMA_MODEL_NAME: mistral:7b
```

### Example 2: Using Provider in Code

```python
from services.llm.factory import get_llm_provider
from services.llm.provider import LLMMessage

# Get configured provider
llm = get_llm_provider()

# Use unified interface (works with any provider)
messages = [
    LLMMessage(role="system", content="You are a helpful assistant."),
    LLMMessage(role="user", content="Extract rules from this text...")
]

response = await llm.complete(
    messages=messages,
    temperature=0.1,
    max_tokens=4096
)

print(response.content)
```

### Example 3: Checking Provider Info

```python
from services.llm.factory import LLMFactory

# Get available providers
providers = LLMFactory.available_providers()
print(f"Available providers: {providers}")

# Get provider information
info = LLMFactory.get_provider_info()
for name, details in info.items():
    print(f"{name}: {details['description']}")
    print(f"  Type: {details['type']}")
    print(f"  Requires: {details['requires']}")
```

## Migration Guide

### Switching from One Provider to Another

1. **Backup current configuration:**
   ```bash
   cp .env .env.backup
   ```

2. **Update provider setting:**
   ```env
   LLM_PROVIDER=new_provider
   ```

3. **Configure new provider settings:**
   ```env
   # Example: Switching to Groq
   GROQ_API_KEY=your_new_key
   GROQ_MODEL_NAME=llama-3.1-70b-versatile
   ```

4. **Restart application:**
   ```bash
   docker-compose restart app
   ```

5. **Verify:**
   ```bash
   docker logs policy-rules-app | grep "Creating LLM provider"
   ```

6. **Test:**
   - Run a simple extraction request
   - Check logs for errors
   - Verify response quality

## Performance Considerations

### Provider Speed Comparison

1. **Groq** - Fastest (LPU hardware)
2. **vLLM** - Very fast (GPU-accelerated)
3. **OpenAI/Gemini** - Fast (optimized cloud)
4. **Ollama** - Moderate (CPU/limited GPU)
5. **Bedrock/Azure** - Fast (cloud, depends on model)

### Cost Considerations

- **Local (vLLM, Ollama):** Free but requires hardware
- **Cloud:** Pay-per-use, varies by provider and model
- **Groq:** Very competitive pricing for speed
- **OpenAI:** Higher cost but high quality
- **Gemini:** Competitive pricing

## Security Considerations

### API Keys

- **Never commit API keys** to version control
- Use environment variables or secrets management
- Rotate keys regularly
- Use least-privilege access

### Local Providers

- **vLLM/Ollama:** Data stays on-premises
- No data sent to external services
- Full control over model and data

### Cloud Providers

- Review data processing agreements
- Check data residency requirements
- Enable encryption in transit
- Monitor API usage and costs

## Conclusion

The LLM provider switching system is designed to be:

- **Simple:** Change one environment variable
- **Flexible:** Support multiple providers
- **Transparent:** Same interface for all providers
- **Efficient:** Singleton pattern for resource management
- **Extensible:** Easy to add new providers

For questions or issues, refer to:
- Provider-specific documentation
- Application logs
- Health check endpoints
- Provider status pages








