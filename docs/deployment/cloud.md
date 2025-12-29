# Cloud Deployment Guide

This guide covers deploying the Policy-to-Rules Generator on major cloud platforms (AWS, Azure, GCP) with various LLM provider options.

## Table of Contents

- [Overview](#overview)
- [AWS Deployment](#aws-deployment)
- [Azure Deployment](#azure-deployment)
- [Google Cloud Platform](#google-cloud-platform)
- [Kubernetes Deployment](#kubernetes-deployment)
- [Serverless Deployment](#serverless-deployment)
- [Cost Optimization](#cost-optimization)

---

## Overview

### Deployment Options

| Platform | Service | Best For | LLM Options |
|----------|---------|----------|-------------|
| **AWS** | ECS/EKS | Enterprise AWS users | Bedrock, OpenAI, vLLM on EC2 |
| **Azure** | AKS/Container Instances | Enterprise Azure users | Azure OpenAI, OpenAI |
| **GCP** | GKE/Cloud Run | Enterprise GCP users | Vertex AI, OpenAI |
| **Kubernetes** | Any K8s cluster | Multi-cloud, on-premise | All providers |
| **Serverless** | Lambda/Cloud Functions | Low traffic, cost-sensitive | OpenAI, Bedrock |

### LLM Provider Selection

| Provider | Cost | Latency | Best For |
|----------|------|---------|----------|
| **AWS Bedrock** | $$ | Medium | AWS-native deployments |
| **Azure OpenAI** | $$ | Medium | Azure-native deployments |
| **Vertex AI** | $$ | Medium | GCP-native deployments |
| **OpenAI API** | $$$ | Low | All platforms |
| **vLLM on EC2/GCE** | $ | Low | High throughput |
| **Ollama on EC2/GCE** | $ | Medium | Development/testing |

---

## AWS Deployment

### Option 1: ECS with Fargate

#### Prerequisites

- AWS CLI configured
- Docker installed locally
- ECR repository created

#### Steps

1. **Build and Push Docker Image**

```bash
# Login to ECR
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin <account-id>.dkr.ecr.us-east-1.amazonaws.com

# Build image
docker build -f Dockerfile.ollama -t policy-rules-app:latest .

# Tag and push
docker tag policy-rules-app:latest <account-id>.dkr.ecr.us-east-1.amazonaws.com/policy-rules-app:latest
docker push <account-id>.dkr.ecr.us-east-1.amazonaws.com/policy-rules-app:latest
```

2. **Create ECS Task Definition**

```json
{
  "family": "policy-rules-app",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "2048",
  "memory": "4096",
  "containerDefinitions": [
    {
      "name": "app",
      "image": "<account-id>.dkr.ecr.us-east-1.amazonaws.com/policy-rules-app:latest",
      "portMappings": [
        {
          "containerPort": 8000,
          "protocol": "tcp"
        }
      ],
      "environment": [
        {"name": "LLM_PROVIDER", "value": "bedrock"},
        {"name": "BEDROCK_MODEL_ID", "value": "anthropic.claude-3-5-sonnet-20241022-v2:0"},
        {"name": "AWS_REGION", "value": "us-east-1"},
        {"name": "DATABASE_HOST", "value": "your-rds-endpoint"},
        {"name": "DATABASE_PASSWORD", "value": "from-secrets-manager"},
        {"name": "MINIO_ENDPOINT", "value": "your-s3-endpoint"}
      ],
      "logConfiguration": {
        "logDriver": "awslogs",
        "options": {
          "awslogs-group": "/ecs/policy-rules-app",
          "awslogs-region": "us-east-1",
          "awslogs-stream-prefix": "ecs"
        }
      }
    }
  ]
}
```

3. **Create ECS Service**

```bash
aws ecs create-service \
  --cluster policy-rules-cluster \
  --service-name policy-rules-service \
  --task-definition policy-rules-app \
  --desired-count 2 \
  --launch-type FARGATE \
  --network-configuration "awsvpcConfiguration={subnets=[subnet-xxx],securityGroups=[sg-xxx],assignPublicIp=ENABLED}" \
  --load-balancers "targetGroupArn=arn:aws:elasticloadbalancing:...,containerName=app,containerPort=8000"
```

#### Using AWS Bedrock

1. **Enable Bedrock Access**

```bash
aws bedrock-models list-foundation-models --region us-east-1
```

2. **Configure IAM Role**

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream"
      ],
      "Resource": "arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-3-5-sonnet-20241022-v2:0"
    }
  ]
}
```

3. **Set Environment Variables**

```bash
LLM_PROVIDER=bedrock
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
AWS_REGION=us-east-1
```

### Option 2: EKS (Kubernetes)

See [Kubernetes Deployment](#kubernetes-deployment) section.

### Option 3: EC2 with vLLM

1. **Launch EC2 Instance**

```bash
# Use GPU instance (e.g., g5.xlarge for 24GB VRAM)
aws ec2 run-instances \
  --image-id ami-xxx \
  --instance-type g5.xlarge \
  --key-name your-key \
  --security-group-ids sg-xxx \
  --subnet-id subnet-xxx \
  --user-data file://user-data-vllm.sh
```

2. **Install vLLM**

```bash
# user-data-vllm.sh
#!/bin/bash
apt-get update
apt-get install -y docker.io nvidia-docker2
systemctl start docker
docker run -d --gpus all -p 8080:8000 \
  vllm/vllm-openai:latest \
  --model meta-llama/Llama-3.1-8B-Instruct
```

3. **Deploy Application**

Use ECS or EKS to deploy the application, pointing to vLLM server.

---

## Azure Deployment

### Option 1: Azure Container Instances (ACI)

#### Prerequisites

- Azure CLI installed
- Docker installed

#### Steps

1. **Create Resource Group**

```bash
az group create --name policy-rules-rg --location eastus
```

2. **Create Azure Container Registry**

```bash
az acr create --resource-group policy-rules-rg --name policyrulesacr --sku Basic
az acr login --name policyrulesacr
```

3. **Build and Push Image**

```bash
docker build -f Dockerfile.ollama -t policy-rules-app:latest .
docker tag policy-rules-app:latest policyrulesacr.azurecr.io/policy-rules-app:latest
docker push policyrulesacr.azurecr.io/policy-rules-app:latest
```

4. **Deploy Container Instance**

```bash
az container create \
  --resource-group policy-rules-rg \
  --name policy-rules-app \
  --image policyrulesacr.azurecr.io/policy-rules-app:latest \
  --cpu 2 \
  --memory 4 \
  --registry-login-server policyrulesacr.azurecr.io \
  --registry-username policyrulesacr \
  --registry-password <password> \
  --environment-variables \
    LLM_PROVIDER=azure \
    AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com \
    AZURE_OPENAI_API_KEY=<key> \
    DATABASE_HOST=your-postgres-server.postgres.database.azure.com
```

### Option 2: Azure Kubernetes Service (AKS)

See [Kubernetes Deployment](#kubernetes-deployment) section.

### Option 3: Using Azure OpenAI

1. **Create Azure OpenAI Resource**

```bash
az cognitiveservices account create \
  --name policy-rules-openai \
  --resource-group policy-rules-rg \
  --kind OpenAI \
  --sku S0 \
  --location eastus
```

2. **Deploy Model**

```bash
az cognitiveservices account deployment create \
  --name policy-rules-openai \
  --resource-group policy-rules-rg \
  --deployment-name gpt-4o-mini \
  --model-name gpt-4o-mini \
  --model-version "0613" \
  --model-format OpenAI
```

3. **Configure Application**

```bash
LLM_PROVIDER=azure
AZURE_OPENAI_ENDPOINT=https://policy-rules-openai.openai.azure.com
AZURE_OPENAI_API_KEY=<key>
AZURE_OPENAI_DEPLOYMENT=gpt-4o-mini
```

---

## Google Cloud Platform

### Option 1: Cloud Run

#### Prerequisites

- gcloud CLI installed
- Docker installed

#### Steps

1. **Build and Push to GCR**

```bash
# Set project
gcloud config set project your-project-id

# Build and push
gcloud builds submit --tag gcr.io/your-project-id/policy-rules-app

# Deploy to Cloud Run
gcloud run deploy policy-rules-app \
  --image gcr.io/your-project-id/policy-rules-app \
  --platform managed \
  --region us-central1 \
  --memory 4Gi \
  --cpu 2 \
  --set-env-vars LLM_PROVIDER=gemini,GEMINI_API_KEY=<key>
```

### Option 2: GKE (Kubernetes)

See [Kubernetes Deployment](#kubernetes-deployment) section.

### Option 3: Using Vertex AI

1. **Enable Vertex AI API**

```bash
gcloud services enable aiplatform.googleapis.com
```

2. **Configure Application**

```bash
# Note: Vertex AI integration requires custom provider implementation
LLM_PROVIDER=vertex-ai
VERTEX_AI_PROJECT=your-project-id
VERTEX_AI_LOCATION=us-central1
VERTEX_AI_MODEL=gemini-1.5-pro
```

---

## Kubernetes Deployment

### Prerequisites

- Kubernetes cluster (EKS, AKS, GKE, or on-premise)
- kubectl configured
- Helm (optional, for easier deployment)

### Deployment Files

#### 1. Namespace

```yaml
# k8s/namespace.yaml
apiVersion: v1
kind: Namespace
metadata:
  name: policy-rules
```

#### 2. ConfigMap

```yaml
# k8s/configmap.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: policy-rules-config
  namespace: policy-rules
data:
  LLM_PROVIDER: "openai"
  LOG_LEVEL: "INFO"
  APP_ENV: "production"
```

#### 3. Secrets

```yaml
# k8s/secrets.yaml
apiVersion: v1
kind: Secret
metadata:
  name: policy-rules-secrets
  namespace: policy-rules
type: Opaque
stringData:
  DATABASE_PASSWORD: "your-password"
  OPENAI_API_KEY: "your-key"
  MINIO_SECRET_KEY: "your-secret"
```

#### 4. Deployment

```yaml
# k8s/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: policy-rules-app
  namespace: policy-rules
spec:
  replicas: 3
  selector:
    matchLabels:
      app: policy-rules-app
  template:
    metadata:
      labels:
        app: policy-rules-app
    spec:
      containers:
      - name: app
        image: your-registry/policy-rules-app:latest
        ports:
        - containerPort: 8000
        envFrom:
        - configMapRef:
            name: policy-rules-config
        - secretRef:
            name: policy-rules-secrets
        resources:
          requests:
            memory: "2Gi"
            cpu: "1000m"
          limits:
            memory: "4Gi"
            cpu: "2000m"
        livenessProbe:
          httpGet:
            path: /api/v1/health/live
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /api/v1/health/ready
            port: 8000
          initialDelaySeconds: 10
          periodSeconds: 5
```

#### 5. Service

```yaml
# k8s/service.yaml
apiVersion: v1
kind: Service
metadata:
  name: policy-rules-service
  namespace: policy-rules
spec:
  selector:
    app: policy-rules-app
  ports:
  - port: 80
    targetPort: 8000
  type: LoadBalancer
```

#### 6. Ingress

```yaml
# k8s/ingress.yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: policy-rules-ingress
  namespace: policy-rules
  annotations:
    cert-manager.io/cluster-issuer: letsencrypt-prod
spec:
  tls:
  - hosts:
    - api.yourdomain.com
    secretName: policy-rules-tls
  rules:
  - host: api.yourdomain.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: policy-rules-service
            port:
              number: 80
```

### Deploy

```bash
# Apply all resources
kubectl apply -f k8s/

# Check status
kubectl get pods -n policy-rules
kubectl get services -n policy-rules

# View logs
kubectl logs -f deployment/policy-rules-app -n policy-rules
```

### Using Helm

```bash
# Create Helm chart
helm create policy-rules

# Install
helm install policy-rules ./policy-rules \
  --namespace policy-rules \
  --set image.repository=your-registry/policy-rules-app \
  --set image.tag=latest \
  --set llm.provider=openai \
  --set secrets.openaiApiKey=<key>
```

---

## Serverless Deployment

### AWS Lambda

**Note**: Lambda has limitations (15-minute timeout, 10GB memory). Consider using ECS Fargate instead.

### Azure Functions

**Note**: Similar limitations. Use Container Instances or AKS.

### GCP Cloud Functions

**Note**: Similar limitations. Use Cloud Run instead.

**Recommendation**: For serverless-like experience with better performance, use **Cloud Run** (GCP) or **Fargate** (AWS) with auto-scaling.

---

## Cost Optimization

### LLM Provider Costs

| Provider | Cost per 1M tokens | Notes |
|----------|-------------------|-------|
| OpenAI GPT-4o-mini | $0.15/$0.60 | Input/Output |
| AWS Bedrock Claude | $3.00/$15.00 | Input/Output |
| Azure OpenAI | $0.15/$0.60 | Similar to OpenAI |
| vLLM (EC2) | ~$0.50/hour | g5.xlarge instance |
| Ollama (EC2) | ~$0.20/hour | t3.large instance |

### Optimization Strategies

1. **Use caching**: Enable Redis caching for repeated queries
2. **Batch requests**: Process multiple documents together
3. **Use smaller models**: 8B models are often sufficient
4. **Reserved instances**: For vLLM/Ollama on EC2, use reserved instances
5. **Auto-scaling**: Scale down during low traffic
6. **Spot instances**: Use spot instances for vLLM (with fault tolerance)

### Cost Estimation Example

**Scenario**: 1000 documents/month, average 10 pages each

- **OpenAI**: ~$50-100/month
- **Bedrock**: ~$200-300/month
- **vLLM on EC2**: ~$150/month (g5.xlarge, 24/7)
- **Ollama on EC2**: ~$50/month (t3.large, 24/7)

---

## Next Steps

- [On-Premise Ollama Guide](../deployment/on-premise-ollama.md)
- [On-Premise vLLM Guide](../deployment/on-premise-vllm.md)
- [API Documentation](../../README.md#api-reference)








