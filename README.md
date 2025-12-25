# Policy-to-Rules Generator Backend

AI-powered backend for converting policy documents (PDF, DOCX, HTML) into executable decision logic (DMN & Drools).

## Features

- **Document Processing**: Parse PDF, DOCX, and HTML documents with structure extraction
- **Security Scanning**: Malware detection (ClamAV) and PII detection (Presidio)
- **AI Rule Extraction**: Extract inputs, outputs, and calculations using LLM
- **Ambiguity Detection**: Identify and flag ambiguous policy statements
- **Code Generation**: Generate DMN XML and Drools DRL files
- **Simulation**: Test generated rules with custom scenarios
- **Authentication**: OIDC and SAML SSO support with RBAC

## Tech Stack

- **Framework**: FastAPI (Python 3.11+)
- **AI/LLM**: LangChain + LangGraph
- **Database**: PostgreSQL + pgvector
- **Storage**: MinIO (S3-compatible)
- **LLM Runtime**: vLLM (with provider abstraction)

## Quick Start

### Prerequisites

- Python 3.11+
- PostgreSQL 15+ with pgvector extension
- MinIO or S3-compatible storage
- vLLM or Ollama for LLM inference
- ClamAV daemon (for malware scanning)

### Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd policy-to-rules-bot/agent-challenge-main
```

2. Create virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Configure environment:
```bash
cp env.example .env
# Edit .env with your configuration
```

5. Run the application:
```bash
python main.py
# Or with uvicorn:
uvicorn main:app --reload
```

### Running Tests

```bash
pytest tests/ -v
```

## API Endpoints

### Health Check
- `GET /api/v1/health` - Comprehensive health check
- `GET /api/v1/health/live` - Liveness probe
- `GET /api/v1/health/ready` - Readiness probe

### Documents (Coming in Increment 3)
- `POST /api/v1/documents` - Upload document
- `GET /api/v1/documents/{id}` - Get document

### Extraction (Coming in Increment 11)
- `POST /api/v1/documents/{id}/extract` - Extract rules
- `GET /api/v1/documents/{id}/rules` - Get extracted rules

### Generation (Coming in Increment 14-15)
- `POST /api/v1/rules/{id}/generate-dmn` - Generate DMN
- `POST /api/v1/rules/{id}/generate-drools` - Generate Drools

## Development

### Project Structure

```
agent-challenge-main/
├── api/                    # FastAPI routes and middleware
│   ├── routes/            # Route handlers
│   ├── exceptions.py      # Custom exceptions
│   └── middleware.py      # Request middleware
├── config/                # Configuration management
│   ├── settings.py        # Pydantic settings
│   └── logging.py         # Structured logging
├── database/              # Database models and migrations
├── models/                # Pydantic schemas
├── services/              # Business logic
│   ├── document/          # Document parsing
│   ├── extraction/        # Rule extraction
│   ├── generation/        # DMN/Drools generation
│   ├── llm/               # LLM provider abstraction
│   ├── security/          # Security scanning
│   └── storage/           # File storage
├── tests/                 # Test suite
├── main.py               # Application entry point
└── requirements.txt      # Dependencies
```

### Incremental Development

This project is developed incrementally with 20 testable increments:

1. ✅ Project Foundation & Configuration
2. ⬜ Database Setup & Models
3. ⬜ Document Upload & Storage
4. ⬜ Security - Malware Detection
5. ⬜ Security - PII Detection
6. ⬜ Document Parsing - PDF
7. ⬜ Document Parsing - DOCX & HTML
8. ⬜ Document Chunking & Anchoring
9. ⬜ Vector Store (pgvector)
10. ⬜ LLM Provider Abstraction
11. ⬜ Basic Rule Extraction
12. ⬜ LangGraph Extraction Agent
13. ⬜ Ambiguity Detection
14. ⬜ DMN Generation
15. ⬜ Drools Generation
16. ⬜ Simulation & Testing
17. ⬜ Authentication - OIDC
18. ⬜ Authentication - SAML
19. ⬜ RBAC & Authorization
20. ⬜ Performance Optimization

## License

Proprietary - Internal Use Only

