# On-Premise Deployment Guide - vLLM Setup

This guide covers deploying the Policy-to-Rules Generator on-premise using **vLLM** as the LLM provider. vLLM is ideal for production deployments requiring high performance and throughput.

## Table of Contents

- [Prerequisites](#prerequisites)
- [Hardware Requirements](#hardware-requirements)
- [vLLM Server Setup](#vllm-server-setup)
- [Application Setup](#application-setup)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [Troubleshooting](#troubleshooting)
- [Performance Tuning](#performance-tuning)

---

## Prerequisites

### Software Requirements

- **Docker** 20.10+ and **Docker Compose** 2.0+
- **Linux** (Ubuntu 20.04+, RHEL 8+, or similar)
- **NVIDIA GPU** with CUDA 11.8+ support
- **NVIDIA Container Toolkit** (nvidia-docker2)
- **Python 3.10+** (for vLLM server, if not using Docker)

### GPU Requirements

- **NVIDIA GPU** with compute capability 7.0+ (Volta, Turing, Ampere, Ada, Hopper)
- **CUDA** 11.8 or 12.1+
- **GPU Memory**: Minimum 16GB VRAM (24GB+ recommended)

---

## Hardware Requirements

### Minimum

- **CPU**: 8 cores
- **RAM**: 32 GB
- **GPU**: NVIDIA GPU with 16GB VRAM (e.g., RTX 3090, A10)
- **Storage**: 200 GB SSD (for models)
- **Network**: 1 Gbps

### Recommended

- **CPU**: 16+ cores
- **RAM**: 64 GB+
- **GPU**: NVIDIA GPU with 24GB+ VRAM (e.g., A100 40GB, A40, RTX 4090)
- **Storage**: 500 GB+ NVMe SSD
- **Network**: 10 Gbps

### Production (High Throughput)

- **CPU**: 32+ cores
- **RAM**: 128 GB+
- **GPU**: Multiple GPUs (e.g., 2x A100 80GB) or single A100 80GB
- **Storage**: 1 TB+ NVMe SSD
- **Network**: 10 Gbps+

---

## vLLM Server Setup

vLLM server runs separately from the application. You have two options:

### Option 1: Docker (Recommended)

Create a `docker-compose.vllm-server.yml`:

```yaml
version: '3.8'

services:
  vllm-server:
    image: vllm/vllm-openai:latest
    container_name: vllm-server
    ports:
      - "8080:8000"
    environment:
      - MODEL_NAME=meta-llama/Llama-3.1-8B-Instruct
      - TENSOR_PARALLEL_SIZE=1
      - GPU_MEMORY_UTILIZATION=0.9
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
    volumes:
      - vllm_models:/root/.cache/huggingface
    networks:
      - vllm-network
    restart: unless-stopped

volumes:
  vllm_models:
    driver: local

networks:
  vllm-network:
    driver: bridge
```

Start vLLM server:

```bash
docker-compose -f docker-compose.vllm-server.yml up -d
```

### Option 2: Native Installation

```bash
# Install vLLM
pip install vllm

# Start vLLM server
python -m vllm.entrypoints.openai.api_server \
    --model meta-llama/Llama-3.1-8B-Instruct \
    --port 8080 \
    --tensor-parallel-size 1 \
    --gpu-memory-utilization 0.9
```

### Verify vLLM Server

```bash
# Check if server is running
curl http://localhost:8080/health

# List models
curl http://localhost:8080/v1/models

# Test inference
curl http://localhost:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "meta-llama/Llama-3.1-8B-Instruct",
    "messages": [{"role": "user", "content": "Hello!"}]
  }'
```

---

## Application Setup

### 1. Clone the Repository

```bash
git clone <repository-url>
cd policy-to-rules-bot
```

### 2. Set Up Environment Variables

Create a `.env` file:

```bash
cp env.example .env
```

Edit `.env`:

```bash
# Database
DATABASE_PASSWORD=your_secure_password_here

# MinIO Storage
MINIO_ACCESS_KEY=your_minio_access_key
MINIO_SECRET_KEY=your_minio_secret_key

# vLLM Configuration
VLLM_API_URL=http://localhost:8080/v1  # or http://vllm-server:8000/v1 if in same network
VLLM_MODEL_NAME=meta-llama/Llama-3.1-8B-Instruct

# Application
LOG_LEVEL=INFO
DEBUG=false
```

### 3. Start the Application Stack

```bash
# Start all services (except vLLM which runs separately)
docker-compose -f docker-compose.vllm.yml up -d

# View logs
docker-compose -f docker-compose.vllm.yml logs -f
```

### 4. Initialize the Database

```bash
# Run migrations
docker-compose -f docker-compose.vllm.yml exec app python run_migrations.py

# Create vector table
docker-compose -f docker-compose.vllm.yml exec app python create_vector_table.py
```

### 5. Verify Installation

```bash
# Check API health
curl http://localhost:8000/api/v1/health

# Check vLLM connection
curl http://localhost:8000/api/v1/health | grep vllm
```

---

## Configuration

### vLLM Model Selection

| Model | Size | VRAM Required | Throughput | Quality |
|-------|------|---------------|------------|---------|
| `meta-llama/Llama-3.1-8B-Instruct` | 8B | 16 GB | High | Very Good |
| `meta-llama/Llama-3.1-70B-Instruct` | 70B | 80 GB | Medium | Excellent |
| `mistralai/Mistral-7B-Instruct-v0.2` | 7B | 14 GB | High | Good |
| `Qwen/Qwen2.5-7B-Instruct` | 7B | 14 GB | High | Good |

### Multi-GPU Setup

For multiple GPUs, update vLLM server configuration:

```yaml
# docker-compose.vllm-server.yml
environment:
  - TENSOR_PARALLEL_SIZE=2  # Number of GPUs
  - GPU_MEMORY_UTILIZATION=0.9
```

Or in native installation:

```bash
python -m vllm.entrypoints.openai.api_server \
    --model meta-llama/Llama-3.1-70B-Instruct \
    --tensor-parallel-size 2 \
    --gpu-memory-utilization 0.9
```

### Network Configuration

If vLLM runs on a different host or network:

```bash
# In .env
VLLM_API_URL=http://vllm-server-hostname:8080/v1

# Or if using Docker network
VLLM_API_URL=http://vllm-server:8000/v1
```

Update `docker-compose.vllm.yml` to join the same network:

```yaml
services:
  app:
    networks:
      - policy-rules-network
      - vllm-network  # Add this

networks:
  vllm-network:
    external: true  # If network already exists
```

---

## Running the Application

### Start Services

```bash
# Start vLLM server (if using Docker)
docker-compose -f docker-compose.vllm-server.yml up -d

# Start application stack
docker-compose -f docker-compose.vllm.yml up -d
```

### Stop Services

```bash
# Stop application
docker-compose -f docker-compose.vllm.yml down

# Stop vLLM server
docker-compose -f docker-compose.vllm-server.yml down
```

### View Logs

```bash
# Application logs
docker-compose -f docker-compose.vllm.yml logs -f app

# vLLM server logs
docker-compose -f docker-compose.vllm-server.yml logs -f vllm-server
```

---

## Troubleshooting

### vLLM Server Not Accessible

```bash
# Check if vLLM is running
curl http://localhost:8080/health

# Check Docker network
docker network ls
docker network inspect vllm-network

# Test from application container
docker-compose -f docker-compose.vllm.yml exec app curl http://host.docker.internal:8080/health
```

### Out of GPU Memory

1. **Use smaller model**: Switch to 8B model instead of 70B
2. **Reduce GPU memory utilization**: Set `GPU_MEMORY_UTILIZATION=0.7`
3. **Enable quantization**: Use AWQ or GPTQ quantized models
4. **Use tensor parallelism**: Split model across multiple GPUs

### Slow Inference

1. **Check GPU utilization**: `nvidia-smi`
2. **Increase batch size**: Set `--max-num-batched-tokens` in vLLM
3. **Use faster model**: Consider smaller models for faster responses
4. **Enable continuous batching**: Already enabled by default in vLLM

### Connection Errors

```bash
# Check firewall
sudo ufw status
sudo ufw allow 8080/tcp

# Check network connectivity
docker-compose -f docker-compose.vllm.yml exec app ping vllm-server

# Verify VLLM_API_URL in .env
docker-compose -f docker-compose.vllm.yml exec app env | grep VLLM
```

---

## Performance Tuning

### vLLM Server Optimization

```yaml
# docker-compose.vllm-server.yml
environment:
  - GPU_MEMORY_UTILIZATION=0.9  # Use 90% of GPU memory
  - MAX_MODEL_LEN=4096  # Maximum sequence length
  - MAX_NUM_BATCHED_TOKENS=8192  # Batch size
  - TENSOR_PARALLEL_SIZE=1  # Number of GPUs
  - PAGED_ATTENTION=1  # Enable paged attention (default)
```

### Application Optimization

```bash
# In .env
LLM_MAX_TOKENS=4096
LLM_TEMPERATURE=0.1

# Enable caching
REDIS_ENABLED=true
```

### Monitoring

```bash
# GPU usage
watch -n 1 nvidia-smi

# vLLM metrics
curl http://localhost:8080/metrics

# Application metrics
curl http://localhost:8000/api/v1/health
```

---

## Security Considerations

1. **Network isolation**: Use Docker networks to isolate vLLM server
2. **API authentication**: Add authentication to vLLM server (if exposed)
3. **Firewall rules**: Restrict access to vLLM port (8080)
4. **Resource limits**: Set CPU/memory limits for containers
5. **Regular updates**: Keep vLLM and Docker images updated

---

## Next Steps

- [Ollama Deployment Guide](../deployment/on-premise-ollama.md)
- [Cloud Deployment Guide](../deployment/cloud.md)
- [API Documentation](../../README.md#api-reference)








