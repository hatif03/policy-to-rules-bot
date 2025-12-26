# Policy-to-Rules Generator Backend

AI-powered backend for converting policy documents (PDF, DOCX, HTML) into executable decision logic (DMN & Drools) using local LLMs.

## Features

- **Document Processing**: Parse PDF, DOCX, and HTML documents with structure extraction
- **Security Scanning**: Malware detection (ClamAV) and PII detection (Presidio)
- **AI Rule Extraction**: Extract business rules using LangGraph-based agents with structured output
- **Ambiguity Detection**: Identify and flag ambiguous policy statements for human review
- **Code Generation**: Generate DMN XML and Drools DRL files
- **Simulation**: Test generated rules with custom test scenarios
- **Performance**: Caching, rate limiting, and token tracking

---

## Supported LLM Providers

The application supports **7 LLM providers** through a unified abstraction layer. Switch providers by changing a single environment variable.

### Provider Comparison

| Provider | Type | Speed | Cost | Best For |
|----------|------|-------|------|----------|
| **vLLM** | Local | ⚡⚡⚡ | Free | Production with GPU |
| **Ollama** | Local | ⚡⚡ | Free | Development |
| **OpenAI** | Cloud | ⚡⚡ | $$ | General purpose |
| **Azure OpenAI** | Cloud | ⚡⚡ | $$ | Enterprise/Compliance |
| **AWS Bedrock** | Cloud | ⚡⚡ | $$ | AWS ecosystem |
| **Google Gemini** | Cloud | ⚡⚡ | $ | Long context windows |
| **Groq** | Cloud | ⚡⚡⚡⚡ | $ | Ultra-fast inference |

### Recommended Models by Provider

| Provider | Model | Size | Notes |
|----------|-------|------|-------|
| **vLLM** | `meta-llama/Llama-3.1-8B-Instruct` | 8B | Balanced performance |
| **vLLM** | `meta-llama/Llama-3.1-70B-Instruct` | 70B | Higher accuracy |
| **Ollama** | `llama3.1:8b` | 8B | Easy local setup |
| **Ollama** | `mistral:7b` | 7B | Good alternative |
| **OpenAI** | `gpt-4o` | - | Best quality |
| **OpenAI** | `gpt-4o-mini` | - | Cost-effective |
| **Azure** | `gpt-4o` (deployment) | - | Enterprise compliance |
| **Bedrock** | `anthropic.claude-3-5-sonnet-*` | - | Best for reasoning |
| **Bedrock** | `meta.llama3-1-70b-instruct-v1:0` | 70B | Open source on AWS |
| **Gemini** | `gemini-1.5-pro` | - | 1M token context |
| **Gemini** | `gemini-1.5-flash` | - | Fast & cheap |
| **Groq** | `llama-3.1-70b-versatile` | 70B | Fastest inference |
| **Groq** | `llama-3.1-8b-instant` | 8B | Ultra-low latency |

---

## Quick Start

### Prerequisites

- **Python 3.11+**
- **PostgreSQL 15+** with pgvector extension
- **MinIO** or S3-compatible storage
- **LLM Runtime**: vLLM, Ollama, or OpenAI API key
- **ClamAV daemon** (optional, for malware scanning)

### Installation

1. **Clone the repository:**
   ```bash
   git clone <repository-url>
   cd policy-to-rules-bot
   ```

2. **Create virtual environment:**
   ```bash
   python -m venv venv
   
   # On Windows:
   venv\Scripts\activate
   
   # On Linux/macOS:
   source venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment:**
   ```bash
   cp env.example .env
   # Edit .env with your configuration (see Environment Setup below)
   ```

5. **Run database migrations:**
   ```bash
   alembic upgrade head
   ```

6. **Start the application:**
   ```bash
   python main.py
   
   # Or with uvicorn for development:
   uvicorn main:app --reload --host 0.0.0.0 --port 8000
   ```

### Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run only unit tests
pytest tests/unit/ -v

# Run with coverage
pytest tests/ -v --cov=. --cov-report=html
```

---

## Docker Deployment

### Quick Start with Docker (Ollama - Recommended)

The easiest way to get started is using Docker Compose with Ollama:

```bash
# Start all services (includes Ollama, PostgreSQL, MinIO, Redis, ClamAV)
docker-compose -f docker-compose.ollama.yml up -d

# View logs
docker-compose -f docker-compose.ollama.yml logs -f

# Initialize database
docker-compose -f docker-compose.ollama.yml exec app python run_migrations.py
docker-compose -f docker-compose.ollama.yml exec app python create_vector_table.py

# Access API
curl http://localhost:8000/api/v1/health
```

### Docker Setup Options

| Setup | Dockerfile | Compose File | Best For |
|-------|------------|--------------|----------|
| **Ollama** (Default) | `Dockerfile.ollama` | `docker-compose.ollama.yml` | Development, small-medium production |
| **vLLM** | `Dockerfile.vllm` | `docker-compose.vllm.yml` | High-performance production |
| **Development** | `Dockerfile.dev` | `docker-compose.yml` | Local development |

### Using vLLM Setup

If you have a vLLM server running separately:

```bash
# Start application stack (vLLM server runs separately)
docker-compose -f docker-compose.vllm.yml up -d

# Configure vLLM URL in .env
VLLM_API_URL=http://your-vllm-server:8080/v1
```

### Docker Compose Files

- **`docker-compose.ollama.yml`**: Full stack with Ollama LLM provider
- **`docker-compose.vllm.yml`**: Application stack (vLLM server runs separately)
- **`docker-compose.yml`**: Original compose file (uses Ollama by default)

### Dockerfiles

- **`Dockerfile`**: Base Dockerfile (uses Ollama, same as Dockerfile.ollama)
- **`Dockerfile.ollama`**: Optimized for Ollama deployments
- **`Dockerfile.vllm`**: Optimized for vLLM deployments
- **`Dockerfile.dev`**: Development Dockerfile with hot-reload

---

## Deployment Guides

For detailed deployment instructions, see:

### On-Premise Deployment

- **[Ollama Setup](docs/deployment/on-premise-ollama.md)** - Deploy with Ollama (recommended for most users)
- **[vLLM Setup](docs/deployment/on-premise-vllm.md)** - Deploy with vLLM for high performance

### Cloud Deployment

- **[Cloud Deployment Guide](docs/deployment/cloud.md)** - AWS, Azure, GCP, Kubernetes

### Quick Reference

| Deployment Type | Guide | Complexity | Performance |
|----------------|-------|------------|-------------|
| **Local Development** | [Quick Start](#quick-start) | Easy | Low |
| **Docker (Ollama)** | [Docker Deployment](#docker-deployment) | Easy | Medium |
| **Docker (vLLM)** | [vLLM Setup](docs/deployment/on-premise-vllm.md) | Medium | High |
| **On-Premise (Ollama)** | [On-Premise Ollama](docs/deployment/on-premise-ollama.md) | Medium | Medium |
| **On-Premise (vLLM)** | [On-Premise vLLM](docs/deployment/on-premise-vllm.md) | Hard | High |
| **AWS** | [Cloud Deployment](docs/deployment/cloud.md#aws-deployment) | Medium | High |
| **Azure** | [Cloud Deployment](docs/deployment/cloud.md#azure-deployment) | Medium | High |
| **GCP** | [Cloud Deployment](docs/deployment/cloud.md#google-cloud-platform) | Medium | High |
| **Kubernetes** | [Cloud Deployment](docs/deployment/cloud.md#kubernetes-deployment) | Hard | High |

---

## Environment Setup

Create a `.env` file in the project root by copying `env.example`:

```bash
cp env.example .env
```

### Required Configuration

#### Application Settings
```env
APP_NAME=policy-to-rules-generator
APP_ENV=development          # development, staging, production
DEBUG=true
LOG_LEVEL=INFO               # DEBUG, INFO, WARNING, ERROR, CRITICAL
```

#### Database (PostgreSQL + pgvector)
```env
DATABASE_HOST=localhost
DATABASE_PORT=5432
DATABASE_NAME=policy_rules_db
DATABASE_USER=postgres
DATABASE_PASSWORD=your_secure_password
DATABASE_POOL_SIZE=5
DATABASE_MAX_OVERFLOW=10
```

> **Note:** Install pgvector extension in PostgreSQL:
> ```sql
> CREATE EXTENSION IF NOT EXISTS vector;
> ```

#### Object Storage (MinIO/S3)
```env
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin
MINIO_SECURE=false
MINIO_BUCKET_DOCUMENTS=documents
MINIO_BUCKET_ARTIFACTS=artifacts
```

#### LLM Provider

Choose ONE provider and configure it. Switch providers by changing `LLM_PROVIDER`.

**Common Parameters (all providers):**
```env
LLM_TEMPERATURE=0.1          # Lower = more deterministic (0.0-2.0)
LLM_MAX_TOKENS=4096          # Max output tokens
LLM_TOP_P=0.9                # Nucleus sampling
```

---

**Option 1: vLLM (Local - Recommended for Production)**
```env
LLM_PROVIDER=vllm
VLLM_API_URL=http://localhost:8080/v1
VLLM_MODEL_NAME=meta-llama/Llama-3.1-8B-Instruct
VLLM_API_KEY=                # Optional
```

Start vLLM server:
```bash
python -m vllm.entrypoints.openai.api_server \
  --model meta-llama/Llama-3.1-8B-Instruct \
  --host 0.0.0.0 --port 8080
```

---

**Option 2: Ollama (Local - Recommended for Development)**
```env
LLM_PROVIDER=ollama
OLLAMA_API_URL=http://localhost:11434
OLLAMA_MODEL_NAME=llama3.1:8b
```

Install and run:
```bash
# Install from https://ollama.ai
ollama pull llama3.1:8b
ollama serve
```

---

**Option 3: OpenAI**
```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL_NAME=gpt-4o-mini
```

Get API key: https://platform.openai.com/api-keys

---

**Option 4: Azure OpenAI**
```env
LLM_PROVIDER=azure
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com
AZURE_OPENAI_API_KEY=your-key
AZURE_OPENAI_DEPLOYMENT=your-deployment-name
AZURE_OPENAI_API_VERSION=2024-02-15-preview
```

Create resource: https://portal.azure.com → Azure OpenAI

---

**Option 5: AWS Bedrock**
```env
LLM_PROVIDER=bedrock
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20241022-v2:0
AWS_REGION=us-east-1
AWS_PROFILE=                 # Optional, uses default credentials if empty
```

Requires AWS credentials configured via:
- Environment variables (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`)
- AWS credentials file (`~/.aws/credentials`)
- IAM role (on EC2/ECS/Lambda)

Install boto3: `pip install boto3`

---

**Option 6: Google Gemini**
```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key
GEMINI_MODEL_NAME=gemini-1.5-flash
```

Get API key: https://aistudio.google.com/app/apikey

---

**Option 7: Groq (Ultra-Fast)**
```env
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_...
GROQ_MODEL_NAME=llama-3.1-70b-versatile
```

Get API key: https://console.groq.com/keys

### Optional Configuration

#### Security Scanning
```env
# ClamAV (malware detection)
CLAMAV_HOST=localhost
CLAMAV_PORT=3310
CLAMAV_TIMEOUT=30

# PII Detection
PII_DETECTION_ENABLED=true
PII_ENTITIES=PERSON,EMAIL_ADDRESS,PHONE_NUMBER,CREDIT_CARD,US_SSN,IP_ADDRESS
```

#### Redis (Optional Caching)
```env
REDIS_ENABLED=true
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=
```

---

## User Workflow

### 1. Upload Policy Document

Upload a PDF, DOCX, or HTML policy document for processing:

```bash
curl -X POST "http://localhost:8000/api/v1/documents" \
  -F "file=@policy.pdf"
```

**Response:**
```json
{
  "id": "doc_abc123",
  "filename": "policy.pdf",
  "format": "PDF",
  "status": "uploaded",
  "security_scan": {
    "malware_detected": false,
    "pii_detected": false
  }
}
```

### 2. Extract Business Rules

Extract rules from the uploaded document using AI:

```bash
# Simple extraction (single LLM call per chunk)
curl -X POST "http://localhost:8000/api/v1/extraction/simple" \
  -H "Content-Type: application/json" \
  -d '{"document_id": "doc_abc123"}'

# Agent-based extraction (multi-step reasoning with LangGraph)
curl -X POST "http://localhost:8000/api/v1/extraction/agent" \
  -H "Content-Type: application/json" \
  -d '{
    "document_id": "doc_abc123",
    "confidence_threshold": 0.7
  }'
```

**Response:**
```json
{
  "document_id": "doc_abc123",
  "rules": [
    {
      "id": "rule_001",
      "name": "Premium Calculation",
      "description": "Calculate insurance premium based on age and coverage",
      "inputs": [
        {"name": "age", "data_type": "integer"},
        {"name": "coverage_amount", "data_type": "decimal"}
      ],
      "outputs": [
        {"name": "premium", "data_type": "decimal"}
      ],
      "conditions": [...],
      "confidence_score": 0.92,
      "source_anchor": {
        "page": 3,
        "paragraph": 2
      }
    }
  ],
  "ambiguities": [
    {
      "text": "reasonable time period",
      "question": "What is the specific duration for 'reasonable time period'?",
      "suggestions": ["30 days", "60 days", "90 days"]
    }
  ]
}
```

### 3. Resolve Ambiguities

Review and resolve detected ambiguities:

```bash
# Get ambiguities for a document
curl "http://localhost:8000/api/v1/ambiguity/doc_abc123"

# Resolve an ambiguity
curl -X POST "http://localhost:8000/api/v1/ambiguity/amb_xyz789/resolve" \
  -H "Content-Type: application/json" \
  -d '{"resolution": "30 days"}'
```

### 4. Generate Decision Logic

Generate DMN or Drools code from extracted rules:

```bash
# Generate DMN (Decision Model and Notation)
curl -X POST "http://localhost:8000/api/v1/generation/dmn" \
  -H "Content-Type: application/json" \
  -d '{
    "document_id": "doc_abc123",
    "decision_name": "PremiumCalculation",
    "hit_policy": "UNIQUE"
  }'

# Generate Drools DRL
curl -X POST "http://localhost:8000/api/v1/generation/drools" \
  -H "Content-Type: application/json" \
  -d '{
    "document_id": "doc_abc123",
    "package_name": "com.insurance.rules"
  }'
```

**DMN Response:**
```xml
<?xml version="1.0" encoding="UTF-8"?>
<definitions xmlns="https://www.omg.org/spec/DMN/20191111/MODEL/">
  <decision id="PremiumCalculation" name="Premium Calculation">
    <decisionTable hitPolicy="UNIQUE">
      <input id="input_age" label="Age">
        <inputExpression typeRef="number">age</inputExpression>
      </input>
      <output id="output_premium" label="Premium" typeRef="number"/>
      <rule>
        <inputEntry><text>&lt; 25</text></inputEntry>
        <outputEntry><text>base_rate * 1.5</text></outputEntry>
      </rule>
    </decisionTable>
  </decision>
</definitions>
```

### 5. Simulate & Test Rules

Run test scenarios against generated rules:

```bash
curl -X POST "http://localhost:8000/api/v1/simulation/run" \
  -H "Content-Type: application/json" \
  -d '{
    "document_id": "doc_abc123",
    "test_cases": [
      {
        "name": "Young driver test",
        "inputs": {"age": 22, "coverage_amount": 50000},
        "expected_outputs": {"premium": 750.00}
      },
      {
        "name": "Senior driver test",
        "inputs": {"age": 65, "coverage_amount": 50000},
        "expected_outputs": {"premium": 600.00}
      }
    ]
  }'
```

**Response:**
```json
{
  "total_tests": 2,
  "passed": 2,
  "failed": 0,
  "results": [
    {
      "name": "Young driver test",
      "status": "passed",
      "actual_outputs": {"premium": 750.00}
    },
    {
      "name": "Senior driver test",
      "status": "passed",
      "actual_outputs": {"premium": 600.00}
    }
  ]
}
```

---

## API Reference

### Health & Status

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/health` | GET | Comprehensive health check |
| `/api/v1/health/live` | GET | Kubernetes liveness probe |
| `/api/v1/health/ready` | GET | Kubernetes readiness probe |

### Documents

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/documents` | POST | Upload document |
| `/api/v1/documents` | GET | List documents |
| `/api/v1/documents/{id}` | GET | Get document details |
| `/api/v1/documents/{id}` | DELETE | Delete document |

### Rule Extraction

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/extraction/simple` | POST | Simple LLM extraction |
| `/api/v1/extraction/agent` | POST | LangGraph agent extraction |

### Ambiguity Management

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/ambiguity/{document_id}` | GET | Get document ambiguities |
| `/api/v1/ambiguity/{id}/resolve` | POST | Resolve an ambiguity |

### Code Generation

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/generation/dmn` | POST | Generate DMN XML |
| `/api/v1/generation/drools` | POST | Generate Drools DRL |
| `/api/v1/generation/dmn/validate` | POST | Validate DMN |
| `/api/v1/generation/drools/validate` | POST | Validate Drools |

### Simulation

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/simulation/run` | POST | Run test simulation |
| `/api/v1/simulation/validate` | POST | Validate test cases |

---

## Project Structure

```
policy-to-rules-bot/
├── api/                        # FastAPI routes & middleware
│   ├── routes/                 # API route handlers
│   │   ├── documents.py       # Document management
│   │   ├── extraction.py      # Rule extraction
│   │   ├── generation.py      # DMN/Drools generation
│   │   └── simulation.py      # Test simulation
│   ├── exceptions.py          # Custom HTTP exceptions
│   └── middleware.py          # Request/response middleware
├── config/                     # Configuration
│   ├── settings.py            # Pydantic settings
│   └── logging.py             # Structured logging (structlog)
├── database/                   # Database layer
│   ├── models.py              # SQLAlchemy models
│   ├── connection.py          # Async session management
│   └── migrations/            # Alembic migrations
├── models/                     # Pydantic schemas
│   ├── document.py            # Document schemas
│   ├── rule.py                # Rule extraction schemas
│   ├── dmn.py                 # DMN models
│   └── drools.py              # Drools models
├── services/                   # Business logic
│   ├── document/              # Document parsing & chunking
│   ├── extraction/            # LangGraph extraction agent
│   ├── generation/            # DMN & Drools generators
│   ├── llm/                   # LLM provider abstraction
│   ├── performance/           # Caching, rate limiting
│   ├── security/              # Malware & PII scanning
│   ├── simulation/            # Test execution
│   └── storage/               # MinIO & vector store
├── tests/                      # Test suite
│   ├── unit/                  # Unit tests
│   └── integration/           # Integration tests
├── main.py                    # Application entry point
├── requirements.txt           # Python dependencies
├── alembic.ini               # Alembic configuration
└── env.example               # Environment template
```

---

## Docker Deployment

### Quick Start with Docker

```bash
# Clone and start everything
git clone <repository-url>
cd policy-to-rules-bot

# Create .env with your LLM provider settings
cp env.example .env
# Edit .env to configure your preferred LLM provider

# Start all services (production mode)
docker-compose up -d

# Or start in development mode with hot-reload
docker-compose -f docker-compose.yml -f docker-compose.dev.yml up -d
```

### Services Included

| Service | Port | Description |
|---------|------|-------------|
| **App** | 8000 | FastAPI application |
| **PostgreSQL** | 5432 | Database with pgvector |
| **MinIO** | 9000/9001 | S3-compatible storage |
| **Redis** | 6379 | Caching layer |
| **ClamAV** | 3310 | Malware scanning |

### Access Points

- **API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs
- **MinIO Console**: http://localhost:9001 (minioadmin/minioadmin)
- **pgAdmin** (dev mode): http://localhost:5050 (admin@local.dev/admin)

### Docker Commands

```bash
# Start services
docker-compose up -d

# View logs
docker-compose logs -f app

# Run database migrations
docker-compose exec app alembic upgrade head

# Stop services (keep data)
docker-compose down

# Stop services and delete data
docker-compose down -v

# Rebuild after code changes
docker-compose build app
docker-compose up -d app
```

### Windows PowerShell Scripts

```powershell
# Start in dev mode
.\scripts\docker-start.ps1 -Mode dev

# Start in production mode
.\scripts\docker-start.ps1

# Stop (preserve data)
.\scripts\docker-stop.ps1

# Stop and remove volumes
.\scripts\docker-stop.ps1 -RemoveVolumes
```

### Configuring LLM Providers with Docker

Create a `.env` file with your provider settings:

**Cloud Providers (OpenAI, Azure, Bedrock, Gemini, Groq):**
```bash
# .env file
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-your-key-here
OPENAI_MODEL_NAME=gpt-4o-mini

# Then start
docker-compose up -d
```

**Local vLLM (running on host machine):**
```bash
# .env file
LLM_PROVIDER=vllm
VLLM_API_URL=http://host.docker.internal:8080/v1
VLLM_MODEL_NAME=meta-llama/Llama-3.1-8B-Instruct
```

**Local Ollama (running on host machine):**
```bash
# .env file
LLM_PROVIDER=ollama
OLLAMA_API_URL=http://host.docker.internal:11434
OLLAMA_MODEL_NAME=llama3.1:8b
```

### Optional: Run Ollama in Docker

If you want to run Ollama as a Docker container alongside the app:

```bash
# Start with Ollama container included
docker-compose -f docker-compose.yml -f docker-compose.ollama.yml up -d
```

For GPU-accelerated Ollama, edit `docker-compose.ollama.yml` and uncomment:

```yaml
ollama:
  deploy:
    resources:
      reservations:
        devices:
          - driver: nvidia
            count: 1
            capabilities: [gpu]
```

Requires [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html).

---

## Troubleshooting

### Common Issues

**LLM Connection Failed**
```
Error: Connection refused to LLM provider
```
- Verify the LLM service is running (`vllm`, `ollama serve`)
- Check the API URL in `.env` matches the running service
- For vLLM, ensure the model is loaded: `curl http://localhost:8080/v1/models`

**Database Migration Errors**
```
Error: relation "documents" does not exist
```
- Run migrations: `alembic upgrade head`
- Verify PostgreSQL is running and credentials are correct
- Ensure pgvector extension is installed

**PII Detection Not Working**
```
Warning: Presidio analyzer not available
```
- Install spacy model: `python -m spacy download en_core_web_lg`
- Verify Presidio is installed: `pip install presidio-analyzer presidio-anonymizer`

---

## License

Proprietary - Internal Use Only
