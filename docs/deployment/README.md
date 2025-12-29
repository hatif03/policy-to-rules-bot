# Deployment Documentation

This directory contains comprehensive deployment guides for the Policy-to-Rules Generator.

## Quick Navigation

### On-Premise Deployment

- **[Ollama Setup](./on-premise-ollama.md)** ⭐ Recommended
  - Easy setup, no GPU required
  - Perfect for development and small-medium production
  - CPU or GPU support

- **[vLLM Setup](./on-premise-vllm.md)**
  - High-performance inference
  - Requires NVIDIA GPU
  - Best for production with high throughput

### Cloud Deployment

- **[Cloud Deployment Guide](./cloud.md)**
  - AWS (ECS, EKS, EC2)
  - Azure (Container Instances, AKS)
  - Google Cloud Platform (Cloud Run, GKE)
  - Kubernetes (any platform)
  - Cost optimization strategies

## Choosing Your Deployment

### Decision Tree

```
Do you have a GPU?
├─ Yes → vLLM (high performance) or Ollama (easier)
└─ No → Ollama (CPU) or Cloud API (OpenAI, Bedrock, etc.)

Where will you deploy?
├─ On-premise → [On-Premise Guides](./on-premise-ollama.md)
├─ Cloud → [Cloud Guide](./cloud.md)
└─ Kubernetes → [Cloud Guide - Kubernetes](./cloud.md#kubernetes-deployment)

What's your use case?
├─ Development/Testing → Ollama (Docker)
├─ Small Production → Ollama (On-premise or Cloud)
├─ High Throughput → vLLM (On-premise or Cloud)
└─ Enterprise → Cloud (AWS Bedrock, Azure OpenAI)
```

## Quick Start

### Option 1: Docker with Ollama (Easiest)

```bash
docker-compose -f docker-compose.ollama.yml up -d
```

See: [On-Premise Ollama Guide](./on-premise-ollama.md)

### Option 2: Docker with vLLM

```bash
# Start vLLM server separately, then:
docker-compose -f docker-compose.vllm.yml up -d
```

See: [On-Premise vLLM Guide](./on-premise-vllm.md)

### Option 3: Cloud Deployment

Choose your platform:
- [AWS](./cloud.md#aws-deployment)
- [Azure](./cloud.md#azure-deployment)
- [GCP](./cloud.md#google-cloud-platform)

## Comparison Matrix

| Deployment | Setup Time | Cost | Performance | Scalability | Best For |
|------------|------------|------|-------------|-------------|----------|
| **Ollama (Docker)** | 5 min | Free | Medium | Low | Development |
| **Ollama (On-premise)** | 30 min | Low | Medium | Medium | Small teams |
| **vLLM (On-premise)** | 1 hour | Medium | High | High | Production |
| **AWS Bedrock** | 30 min | Medium | High | Very High | Enterprise |
| **Azure OpenAI** | 30 min | Medium | High | Very High | Enterprise |
| **Kubernetes** | 2 hours | Medium-High | High | Very High | Large scale |

## Support

For deployment issues:
1. Check the specific deployment guide
2. Review [Troubleshooting sections](./on-premise-ollama.md#troubleshooting)
3. Check [Main README](../../README.md#troubleshooting)








