#!/bin/bash
# Run database migrations inside Docker
# Usage: ./scripts/run-migrations.sh

set -e

echo "🔄 Running database migrations..."
docker-compose exec app alembic upgrade head
echo "✅ Migrations completed!"

