# LLM Provider Quick Reference

## Quick Switch Commands

### Switch to Groq
```bash
export LLM_PROVIDER=groq
export GROQ_API_KEY=your_key
docker-compose restart app
```

### Switch to Ollama
```bash
export LLM_PROVIDER=ollama
export OLLAMA_API_URL=http://localhost:11434
export OLLAMA_MODEL_NAME=mistral:7b
docker-compose restart app
```

### Switch to OpenAI
```bash
export LLM_PROVIDER=openai
export OPENAI_API_KEY=sk-...
export OPENAI_MODEL_NAME=gpt-4o-mini
docker-compose restart app
```

## Provider Comparison

| Provider | Setup | Speed | Cost | Best For |
|----------|-------|-------|------|----------|
| **Groq** | API Key | ⚡⚡⚡ | $ | Ultra-fast inference |
| **vLLM** | GPU Server | ⚡⚡⚡ | Free* | Production (GPU) |
| **Ollama** | Install | ⚡⚡ | Free* | Development |
| **OpenAI** | API Key | ⚡⚡ | $$$ | High quality |
| **Gemini** | API Key | ⚡⚡ | $$ | Balanced |
| **Azure** | Azure Setup | ⚡⚡ | $$$ | Enterprise |
| **Bedrock** | AWS Setup | ⚡⚡ | $$ | AWS Enterprise |

*Requires hardware

## Required Environment Variables

### All Providers
```env
LLM_PROVIDER=<provider_name>
LLM_TEMPERATURE=0.1
LLM_MAX_TOKENS=4096
```

### Groq
```env
GROQ_API_KEY=your_key
GROQ_MODEL_NAME=llama-3.1-70b-versatile
```

### Ollama
```env
OLLAMA_API_URL=http://localhost:11434
OLLAMA_MODEL_NAME=mistral:7b
```

### OpenAI
```env
OPENAI_API_KEY=sk-...
OPENAI_MODEL_NAME=gpt-4o-mini
```

### Azure OpenAI
```env
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com
AZURE_OPENAI_API_KEY=your_key
AZURE_OPENAI_DEPLOYMENT=deployment-name
```

### AWS Bedrock
```env
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
AWS_REGION=us-east-1
```

### Google Gemini
```env
GEMINI_API_KEY=your_key
GEMINI_MODEL_NAME=gemini-1.5-flash
```

## Verify Current Provider

```bash
# Check environment variable
docker exec policy-rules-app printenv LLM_PROVIDER

# Check logs
docker logs policy-rules-app | grep "Creating LLM provider"
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Provider not found | Check spelling: must be one of: vllm, ollama, openai, azure, bedrock, gemini, groq |
| Connection failed | Verify API key/endpoint, check network connectivity |
| Timeout errors | Increase timeout in provider settings or check provider status |
| Not switching | Restart container: `docker-compose restart app` |

## See Also

- Full documentation: [llm-provider-switching.md](./llm-provider-switching.md)
- Environment template: [../env.example](../env.example)
- Docker configuration: [../docker-compose.yml](../docker-compose.yml)








