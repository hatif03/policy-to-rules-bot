#!/bin/bash
# Policy-to-Rules Generator - Docker Start Script
# Usage: ./scripts/docker-start.sh [dev|prod]

set -e

MODE=${1:-prod}
PROJECT_NAME="policy-rules"

echo "🚀 Starting Policy-to-Rules Generator in $MODE mode..."

if [ "$MODE" = "dev" ]; then
    echo "📦 Starting development environment with hot-reload..."
    docker-compose -f docker-compose.yml -f docker-compose.dev.yml up -d
    echo ""
    echo "✅ Development environment started!"
    echo ""
    echo "📊 Services:"
    echo "   - App:      http://localhost:8000"
    echo "   - API Docs: http://localhost:8000/docs"
    echo "   - pgAdmin:  http://localhost:5050 (admin@local.dev / admin)"
    echo "   - MinIO:    http://localhost:9001 (minioadmin / minioadmin)"
    echo ""
    echo "📝 View logs: docker-compose logs -f app"
else
    echo "📦 Starting production environment..."
    docker-compose up -d
    echo ""
    echo "✅ Production environment started!"
    echo ""
    echo "📊 Services:"
    echo "   - App:      http://localhost:8000"
    echo "   - API Docs: http://localhost:8000/docs"
    echo "   - MinIO:    http://localhost:9001"
    echo ""
    echo "📝 View logs: docker-compose logs -f app"
fi

echo ""
echo "⏳ Waiting for services to be healthy..."
sleep 10

echo ""
echo "🔍 Service status:"
docker-compose ps

