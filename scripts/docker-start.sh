#!/bin/bash
# Policy-to-Rules Generator - Docker Start Script
# Usage: ./scripts/docker-start.sh [dev|prod] [--ollama]

set -e

MODE="prod"
WITH_OLLAMA=false

# Parse arguments
for arg in "$@"; do
    case $arg in
        dev)
            MODE="dev"
            ;;
        prod)
            MODE="prod"
            ;;
        --ollama)
            WITH_OLLAMA=true
            ;;
    esac
done

PROJECT_NAME="policy-rules"
COMPOSE_FILES="-f docker-compose.yml"

if [ "$MODE" = "dev" ]; then
    COMPOSE_FILES="$COMPOSE_FILES -f docker-compose.dev.yml"
fi

if [ "$WITH_OLLAMA" = true ]; then
    echo "🤖 Including Ollama local LLM..."
    COMPOSE_FILES="$COMPOSE_FILES -f docker-compose.ollama.yml"
fi

echo "🚀 Starting Policy-to-Rules Generator in $MODE mode..."

if [ "$MODE" = "dev" ]; then
    echo "📦 Starting development environment with hot-reload..."
    docker-compose $COMPOSE_FILES up -d
    echo ""
    echo "✅ Development environment started!"
    echo ""
    echo "📊 Services:"
    echo "   - App:      http://localhost:8000"
    echo "   - API Docs: http://localhost:8000/docs"
    echo "   - pgAdmin:  http://localhost:5050 (admin@local.dev / admin)"
    echo "   - MinIO:    http://localhost:9001 (minioadmin / minioadmin)"
    if [ "$WITH_OLLAMA" = true ]; then
        echo "   - Ollama:   http://localhost:11434"
    fi
    echo ""
    echo "📝 View logs: docker-compose logs -f app"
else
    echo "📦 Starting production environment..."
    docker-compose $COMPOSE_FILES up -d
    echo ""
    echo "✅ Production environment started!"
    echo ""
    echo "📊 Services:"
    echo "   - App:      http://localhost:8000"
    echo "   - API Docs: http://localhost:8000/docs"
    echo "   - MinIO:    http://localhost:9001"
    if [ "$WITH_OLLAMA" = true ]; then
        echo "   - Ollama:   http://localhost:11434"
    fi
    echo ""
    echo "📝 View logs: docker-compose logs -f app"
fi

echo ""
echo "⏳ Waiting for services to be healthy..."
sleep 10

echo ""
echo "🔍 Service status:"
docker-compose $COMPOSE_FILES ps
