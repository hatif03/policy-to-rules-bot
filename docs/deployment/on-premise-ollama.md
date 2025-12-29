# On-Premise Deployment Guide - Ollama Setup

This guide covers deploying the Policy-to-Rules Generator on-premise using **Ollama** as the LLM provider. Ollama is ideal for development, testing, and small-to-medium production deployments.

## Table of Contents

- [Prerequisites](#prerequisites)
- [Hardware Requirements](#hardware-requirements)
- [Installation Steps](#installation-steps)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [Troubleshooting](#troubleshooting)
- [Maintenance](#maintenance)

---

## Prerequisites

### Software Requirements

- **Docker** 20.10+ and **Docker Compose** 2.0+
- **Linux** (Ubuntu 20.04+, RHEL 8+, or similar)
- **Git** for cloning the repository
- **curl** for health checks

### Optional (for GPU acceleration)

- **NVIDIA GPU** with CUDA 11.8+ support
- **NVIDIA Container Toolkit** (nvidia-docker2)

---

## Hardware Requirements

### Minimum (CPU-only)

- **CPU**: 4 cores (8 recommended)
- **RAM**: 16 GB (32 GB recommended)
- **Storage**: 50 GB free space
- **Network**: 100 Mbps

### Recommended (with GPU)

- **CPU**: 8+ cores
- **RAM**: 32 GB+
- **GPU**: NVIDIA GPU with 8GB+ VRAM (e.g., RTX 3060, A10, T4)
- **Storage**: 100 GB+ SSD
- **Network**: 1 Gbps

### Production (High Performance)

- **CPU**: 16+ cores
- **RAM**: 64 GB+
- **GPU**: NVIDIA GPU with 16GB+ VRAM (e.g., A100, A40, RTX 4090)
- **Storage**: 500 GB+ NVMe SSD
- **Network**: 10 Gbps

---

## Installation Steps

### 1. Clone the Repository

```bash
git clone <repository-url>
cd policy-to-rules-bot
```

### 2. Set Up Environment Variables

Create a `.env` file in the project root:

```bash
cp env.example .env
```

Edit `.env` with your configuration:

```bash
# Database
DATABASE_PASSWORD=your_secure_password_here

# MinIO Storage
MINIO_ACCESS_KEY=your_minio_access_key
MINIO_SECRET_KEY=your_minio_secret_key

# Ollama Configuration
OLLAMA_MODEL_NAME=mistral:7b  # or llama3.1:8b, llama3.1:70b, etc.

# Application
LOG_LEVEL=INFO
DEBUG=false
```

### 3. (Optional) Enable GPU Support

If you have an NVIDIA GPU, install the NVIDIA Container Toolkit:

```bash
# Ubuntu/Debian
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
curl -s -L https://nvidia.github.io/nvidia-docker/gpgkey | sudo apt-key add -
curl -s -L https://nvidia.github.io/nvidia-docker/$distribution/nvidia-docker.list | \
  sudo tee /etc/apt/sources.list.d/nvidia-docker.list

sudo apt-get update
sudo apt-get install -y nvidia-container-toolkit
sudo systemctl restart docker
```

Then uncomment the GPU section in `docker-compose.ollama.yml`:

```yaml
deploy:
  resources:
    reservations:
      devices:
        - driver: nvidia
          count: 1
          capabilities: [gpu]
```

### 4. Start the Services

```bash
# Start all services
docker-compose -f docker-compose.ollama.yml up -d

# View logs
docker-compose -f docker-compose.ollama.yml logs -f

# Check service status
docker-compose -f docker-compose.ollama.yml ps
```

### 5. Initialize the Database

Wait for all services to be healthy, then run migrations:

```bash
# Run database migrations
docker-compose -f docker-compose.ollama.yml exec app python run_migrations.py

# Create vector table
docker-compose -f docker-compose.ollama.yml exec app python create_vector_table.py
```

### 6. Verify Installation

```bash
# Check API health
curl http://localhost:8000/api/v1/health

# Check Ollama status
curl http://localhost:11434/api/tags
```

---

## Configuration

### Ollama Model Selection

Choose a model based on your hardware:

| Model | Size | RAM Required | GPU VRAM | Speed | Quality |
|-------|------|--------------|----------|-------|---------|
| `mistral:7b` | 7B | 8 GB | 6 GB | Fast | Good |
| `llama3.1:8b` | 8B | 10 GB | 8 GB | Fast | Very Good |
| `llama3.1:70b` | 70B | 80 GB | 40 GB | Slow | Excellent |
| `qwen2.5:7b` | 7B | 8 GB | 6 GB | Fast | Good |

To change the model, update `.env`:

```bash
OLLAMA_MODEL_NAME=llama3.1:8b
```

Then restart Ollama:

```bash
docker-compose -f docker-compose.ollama.yml restart ollama
```

### Performance Tuning

#### For CPU-only deployments:

```bash
# In docker-compose.ollama.yml, add to ollama service:
environment:
  - OLLAMA_NUM_PARALLEL=2
  - OLLAMA_MAX_LOADED_MODELS=1
```

#### For GPU deployments:

```bash
# Use larger models for better quality
OLLAMA_MODEL_NAME=llama3.1:8b

# Enable GPU in docker-compose.ollama.yml (see step 3)
```

### Resource Limits

Adjust resource limits in `docker-compose.ollama.yml`:

```yaml
services:
  ollama:
    deploy:
      resources:
        limits:
          cpus: '4'
          memory: 16G
        reservations:
          cpus: '2'
          memory: 8G
```

---

## Running the Application

### Start Services

```bash
docker-compose -f docker-compose.ollama.yml up -d
```

### Stop Services

```bash
docker-compose -f docker-compose.ollama.yml down
```

### Stop and Remove Volumes (Clean Slate)

```bash
docker-compose -f docker-compose.ollama.yml down -v
```

### View Logs

```bash
# All services
docker-compose -f docker-compose.ollama.yml logs -f

# Specific service
docker-compose -f docker-compose.ollama.yml logs -f app
docker-compose -f docker-compose.ollama.yml logs -f ollama
```

### Access Services

- **API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs
- **MinIO Console**: http://localhost:9001 (default: minioadmin/minioadmin)
- **Ollama API**: http://localhost:11434

---

## Troubleshooting

### Ollama Model Not Downloading

```bash
# Check Ollama logs
docker-compose -f docker-compose.ollama.yml logs ollama

# Manually pull model
docker-compose -f docker-compose.ollama.yml exec ollama ollama pull mistral:7b

# Check available models
docker-compose -f docker-compose.ollama.yml exec ollama ollama list
```

### Out of Memory Errors

1. **Reduce model size**: Use a smaller model (e.g., `mistral:7b` instead of `llama3.1:70b`)
2. **Add swap space**: `sudo fallocate -l 8G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile`
3. **Limit Ollama memory**: Set `OLLAMA_NUM_PARALLEL=1` in environment

### GPU Not Detected

```bash
# Verify NVIDIA driver
nvidia-smi

# Verify Docker GPU access
docker run --rm --gpus all nvidia/cuda:11.8.0-base-ubuntu22.04 nvidia-smi

# Check container logs
docker-compose -f docker-compose.ollama.yml logs ollama
```

### Database Connection Issues

```bash
# Check PostgreSQL logs
docker-compose -f docker-compose.ollama.yml logs postgres

# Test connection
docker-compose -f docker-compose.ollama.yml exec app python -c "from database import init_db; import asyncio; asyncio.run(init_db())"
```

### Application Not Starting

```bash
# Check application logs
docker-compose -f docker-compose.ollama.yml logs app

# Check health endpoint
curl http://localhost:8000/api/v1/health

# Restart application
docker-compose -f docker-compose.ollama.yml restart app
```

---

## Maintenance

### Backup

```bash
# Backup database
docker-compose -f docker-compose.ollama.yml exec postgres pg_dump -U postgres policy_rules_db > backup_$(date +%Y%m%d).sql

# Backup MinIO data
docker-compose -f docker-compose.ollama.yml exec minio mc mirror /data /backup

# Backup Ollama models (already in volume)
docker volume inspect policy-to-rules-bot_ollama_data
```

### Updates

```bash
# Pull latest code
git pull

# Rebuild and restart
docker-compose -f docker-compose.ollama.yml build app
docker-compose -f docker-compose.ollama.yml up -d

# Run migrations if needed
docker-compose -f docker-compose.ollama.yml exec app python run_migrations.py
```

### Monitoring

```bash
# Check resource usage
docker stats

# Check service health
docker-compose -f docker-compose.ollama.yml ps

# Monitor logs
docker-compose -f docker-compose.ollama.yml logs -f --tail=100
```

### Cleanup

```bash
# Remove unused images
docker image prune -a

# Remove unused volumes (careful!)
docker volume prune

# Clean build cache
docker builder prune
```

---

## Security Considerations

1. **Change default passwords** in `.env`
2. **Use firewall** to restrict access to ports
3. **Enable TLS/SSL** for production (use reverse proxy)
4. **Regular updates** for Docker images
5. **Backup strategy** for data volumes
6. **Network isolation** using Docker networks
7. **Resource limits** to prevent DoS

---

## Next Steps

- [Cloud Deployment Guide](../deployment/cloud.md)
- [vLLM Deployment Guide](../deployment/on-premise-vllm.md)
- [API Documentation](../../README.md#api-reference)
- [Troubleshooting Guide](../../README.md#troubleshooting)








