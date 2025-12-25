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

# LLM Provider (choose one)
LLM_PROVIDER=ollama
OLLAMA_MODEL_NAME=llama3.1:8b

# For cloud providers:
# LLM_PROVIDER=openai
# OPENAI_API_KEY=sk-...

# LLM_PROVIDER=groq
# GROQ_API_KEY=gsk_...

# Security
JWT_SECRET_KEY=change-me-in-production-use-a-long-random-string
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

