# Docker Configuration

This directory contains Docker-related configuration files.

## Files

- `init-db.sql` - PostgreSQL initialization script (enables pgvector extension)

## Environment Variables for Docker

Create a `.env` file in the project root with these variables:

```env
# Database
DATABASE_PASSWORD=postgres

# MinIO
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin

# LLM Provider (choose one: vllm, ollama, openai, azure, bedrock, gemini, groq)
LLM_PROVIDER=openai

# OpenAI
OPENAI_API_KEY=sk-...
OPENAI_MODEL_NAME=gpt-4o-mini

# Groq (alternative - fast inference)
# LLM_PROVIDER=groq
# GROQ_API_KEY=gsk_...
# GROQ_MODEL_NAME=llama-3.1-70b-versatile

# Local Ollama (running on host)
# LLM_PROVIDER=ollama
# OLLAMA_API_URL=http://host.docker.internal:11434
# OLLAMA_MODEL_NAME=llama3.1:8b

# Local vLLM (running on host)
# LLM_PROVIDER=vllm
# VLLM_API_URL=http://host.docker.internal:8080/v1
# VLLM_MODEL_NAME=meta-llama/Llama-3.1-8B-Instruct
```

## Quick Start

```bash
# From project root
docker-compose up -d

# View logs
docker-compose logs -f

# Stop
docker-compose down
```

## With Ollama in Docker (Optional)

If you want to run Ollama as a container:

```bash
# Start with Ollama included
docker-compose -f docker-compose.yml -f docker-compose.ollama.yml up -d

# Or use the helper script
./scripts/docker-start.sh --ollama
```

## Development Mode

```bash
# With hot-reload and pgAdmin
docker-compose -f docker-compose.yml -f docker-compose.dev.yml up -d
```
