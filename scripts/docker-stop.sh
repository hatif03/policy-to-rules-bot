#!/bin/bash
# Policy-to-Rules Generator - Docker Stop Script
# Usage: ./scripts/docker-stop.sh [--volumes]

set -e

echo "🛑 Stopping Policy-to-Rules Generator..."

if [ "$1" = "--volumes" ]; then
    echo "⚠️  Removing containers AND volumes (all data will be lost)..."
    docker-compose -f docker-compose.yml -f docker-compose.dev.yml down -v
    echo "✅ Containers and volumes removed"
else
    docker-compose -f docker-compose.yml -f docker-compose.dev.yml down
    echo "✅ Containers stopped (volumes preserved)"
fi

