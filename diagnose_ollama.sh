#!/bin/bash
# Ollama Health Diagnostic Script
# Run this to diagnose Ollama health issues

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}=========================================="
echo "Ollama Health Diagnostic Tool"
echo "==========================================${NC}\n"

# Check if docker-compose is available
if ! command -v docker-compose &> /dev/null; then
    echo -e "${RED}Error: docker-compose not found${NC}"
    exit 1
fi

# Check if we're in the right directory
if [ ! -f "docker-compose.yml" ]; then
    echo -e "${RED}Error: docker-compose.yml not found. Run this script from the project root.${NC}"
    exit 1
fi

echo -e "${GREEN}[1/8] Checking Docker and Docker Compose...${NC}"
docker --version
docker-compose --version
echo ""

echo -e "${GREEN}[2/8] Checking Ollama container status...${NC}"
if docker-compose ps ollama | grep -q "Up"; then
    echo -e "${GREEN}✓ Ollama container is running${NC}"
    CONTAINER_STATUS=$(docker-compose ps ollama | grep ollama | awk '{print $4}')
    echo "  Status: $CONTAINER_STATUS"
else
    echo -e "${RED}✗ Ollama container is NOT running${NC}"
    echo -e "${YELLOW}Attempting to start Ollama...${NC}"
    docker-compose up -d ollama
    sleep 5
fi
echo ""

echo -e "${GREEN}[3/8] Checking Ollama container health...${NC}"
HEALTH_STATUS=$(docker inspect policy-rules-ollama 2>/dev/null | grep -A 5 '"Health"' | grep '"Status"' | cut -d'"' -f4 || echo "unknown")
if [ "$HEALTH_STATUS" = "healthy" ]; then
    echo -e "${GREEN}✓ Container health: $HEALTH_STATUS${NC}"
elif [ "$HEALTH_STATUS" = "starting" ]; then
    echo -e "${YELLOW}⚠ Container health: $HEALTH_STATUS (may still be initializing)${NC}"
else
    echo -e "${RED}✗ Container health: $HEALTH_STATUS${NC}"
fi
echo ""

echo -e "${GREEN}[4/8] Checking Ollama logs (last 20 lines)...${NC}"
docker-compose logs --tail 20 ollama
echo ""

echo -e "${GREEN}[5/8] Testing Ollama API connectivity...${NC}"
if docker-compose exec -T ollama curl -s http://localhost:11434/api/tags > /dev/null 2>&1; then
    echo -e "${GREEN}✓ Ollama API is responding${NC}"
else
    echo -e "${RED}✗ Ollama API is NOT responding${NC}"
    echo -e "${YELLOW}Checking if Ollama service is running inside container...${NC}"
    docker-compose exec ollama ps aux | grep ollama || echo "Ollama process not found"
fi
echo ""

echo -e "${GREEN}[6/8] Checking available models...${NC}"
MODEL_LIST=$(docker-compose exec -T ollama ollama list 2>/dev/null || echo "")
if echo "$MODEL_LIST" | grep -q "mistral:7b"; then
    echo -e "${GREEN}✓ Model 'mistral:7b' is available${NC}"
    echo "$MODEL_LIST"
else
    echo -e "${RED}✗ Model 'mistral:7b' is NOT available${NC}"
    echo -e "${YELLOW}Available models:${NC}"
    echo "$MODEL_LIST" || echo "No models found or error listing models"
    echo ""
    echo -e "${YELLOW}Attempting to pull model...${NC}"
    docker-compose exec ollama ollama pull mistral:7b || echo -e "${RED}Failed to pull model${NC}"
fi
echo ""

echo -e "${GREEN}[7/8] Testing model availability from app container...${NC}"
if docker-compose exec -T app curl -s http://ollama:11434/api/tags > /dev/null 2>&1; then
    echo -e "${GREEN}✓ App can connect to Ollama${NC}"
else
    echo -e "${RED}✗ App cannot connect to Ollama${NC}"
    echo -e "${YELLOW}Checking network connectivity...${NC}"
    docker-compose exec app ping -c 2 ollama || echo "Network test failed"
fi
echo ""

echo -e "${GREEN}[8/8] Checking system resources...${NC}"
echo "Memory usage:"
free -h | grep -E "Mem|Swap"
echo ""
echo "Disk usage:"
df -h | grep -E "Filesystem|/$"
echo ""
echo "Docker disk usage:"
docker system df 2>/dev/null || echo "Could not check Docker disk usage"
echo ""

echo -e "${BLUE}=========================================="
echo "Diagnostic Complete"
echo "==========================================${NC}\n"

# Summary and recommendations
echo -e "${YELLOW}Summary and Recommendations:${NC}\n"

if [ "$HEALTH_STATUS" = "healthy" ] && echo "$MODEL_LIST" | grep -q "mistral:7b"; then
    echo -e "${GREEN}✓ Ollama appears to be healthy!${NC}"
    echo "  - Container is running"
    echo "  - Health check passed"
    echo "  - Model is available"
elif [ "$HEALTH_STATUS" = "starting" ]; then
    echo -e "${YELLOW}⚠ Ollama is still initializing...${NC}"
    echo "  - Wait a few more minutes"
    echo "  - Monitor logs: docker-compose logs -f ollama"
    echo "  - First-time model download can take 10-20 minutes"
else
    echo -e "${RED}✗ Ollama has issues that need attention${NC}\n"
    echo "Recommended actions:"
    echo "  1. Check logs: docker-compose logs ollama"
    echo "  2. Restart Ollama: docker-compose restart ollama"
    echo "  3. If model missing, pull it: docker-compose exec ollama ollama pull mistral:7b"
    echo "  4. Check resources: free -h && df -h"
    echo "  5. See TROUBLESHOOTING_OLLAMA.md for detailed solutions"
fi

echo ""

