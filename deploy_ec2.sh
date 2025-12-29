#!/bin/bash
# EC2 Deployment Script for Policy-to-Rules Bot
# Run this script on a fresh Ubuntu 22.04 EC2 instance

set -e  # Exit on error

echo "=========================================="
echo "Policy-to-Rules Bot EC2 Deployment Script"
echo "=========================================="

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if running as root
if [ "$EUID" -eq 0 ]; then 
   echo -e "${RED}Please do not run as root. Use a regular user with sudo privileges.${NC}"
   exit 1
fi

# Step 1: Update system
echo -e "\n${GREEN}[1/8] Updating system packages...${NC}"
sudo apt-get update
sudo apt-get upgrade -y

# Step 2: Install dependencies
echo -e "\n${GREEN}[2/8] Installing dependencies...${NC}"
sudo apt-get install -y \
    curl \
    wget \
    git \
    python3 \
    python3-pip \
    python3-venv \
    build-essential \
    libpq-dev \
    pkg-config \
    ca-certificates \
    gnupg \
    lsb-release

# Step 3: Install Docker
echo -e "\n${GREEN}[3/8] Installing Docker...${NC}"
if ! command -v docker &> /dev/null; then
    curl -fsSL https://get.docker.com -o get-docker.sh
    sudo sh get-docker.sh
    rm get-docker.sh
    echo -e "${YELLOW}Docker installed. You may need to logout/login for group changes.${NC}"
else
    echo "Docker already installed"
fi

# Step 4: Add user to docker group
echo -e "\n${GREEN}[4/8] Adding user to docker group...${NC}"
sudo usermod -aG docker $USER
echo -e "${YELLOW}Note: You may need to logout and login again for this to take effect.${NC}"

# Step 5: Install Docker Compose
echo -e "\n${GREEN}[5/8] Installing Docker Compose...${NC}"
if ! command -v docker-compose &> /dev/null; then
    DOCKER_COMPOSE_VERSION=$(curl -s https://api.github.com/repos/docker/compose/releases/latest | grep 'tag_name' | cut -d\" -f4)
    sudo curl -L "https://github.com/docker/compose/releases/download/${DOCKER_COMPOSE_VERSION}/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
    sudo chmod +x /usr/local/bin/docker-compose
    echo "Docker Compose installed"
else
    echo "Docker Compose already installed"
fi

# Step 6: Verify installations
echo -e "\n${GREEN}[6/8] Verifying installations...${NC}"
docker --version
docker-compose --version

# Step 7: Create .env file if it doesn't exist
echo -e "\n${GREEN}[7/8] Setting up environment...${NC}"
if [ ! -f .env ]; then
    echo -e "${YELLOW}Creating .env file from template...${NC}"
    cat > .env << 'ENVEOF'
# Application Settings
APP_ENV=production
DEBUG=false
LOG_LEVEL=INFO

# Database Settings
DATABASE_HOST=postgres
DATABASE_PORT=5432
DATABASE_NAME=policy_rules_db
DATABASE_USER=postgres
DATABASE_PASSWORD=CHANGE_THIS_PASSWORD

# MinIO Settings
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=CHANGE_THIS_SECRET_KEY
MINIO_SECURE=false

# Redis Settings
REDIS_HOST=redis
REDIS_PORT=6379
REDIS_ENABLED=true

# LLM Provider Settings
LLM_PROVIDER=ollama
OLLAMA_API_URL=http://ollama:11434
OLLAMA_MODEL_NAME=mistral:7b

# RAG Pipeline Settings
RAG_USE_SEMANTIC_CHUNKING=true
RAG_USE_RERANKING=true
RAG_USE_COMPRESSION=true
RERANKER_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2

# API Settings
API_HOST=0.0.0.0
API_PORT=8000
API_PREFIX=/api/v1
ENVEOF
    chmod 600 .env
    echo -e "${RED}IMPORTANT: Edit .env file and change all passwords!${NC}"
else
    echo ".env file already exists"
fi

# Step 8: Build and start services
echo -e "\n${GREEN}[8/8] Building Docker images...${NC}"
echo -e "${YELLOW}This may take several minutes...${NC}"
docker-compose build

echo -e "\n${GREEN}Starting services...${NC}"
docker-compose up -d

echo -e "\n${GREEN}Waiting for services to initialize...${NC}"
sleep 10

# Check service status
echo -e "\n${GREEN}Service Status:${NC}"
docker-compose ps

echo -e "\n${GREEN}=========================================="
echo "Deployment Complete!"
echo "==========================================${NC}"
echo ""
echo "Next steps:"
echo "1. Edit .env file and change all passwords:"
echo "   nano .env"
echo ""
echo "2. Check service logs:"
echo "   docker-compose logs -f"
echo ""
echo "3. Wait for Ollama to download model (first time only):"
echo "   docker-compose logs -f ollama"
echo ""
echo "4. Test API:"
echo "   curl http://localhost:8000/health"
echo ""
echo "5. Access API docs:"
echo "   http://your-ec2-ip:8000/docs"
echo ""
echo -e "${YELLOW}Note: If docker commands fail, you may need to logout and login again.${NC}"
echo ""


