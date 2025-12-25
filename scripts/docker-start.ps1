# Policy-to-Rules Generator - Docker Start Script (Windows)
# Usage: .\scripts\docker-start.ps1 [-Mode dev|prod] [-WithOllama]

param(
    [ValidateSet("dev", "prod")]
    [string]$Mode = "prod",
    
    [switch]$WithOllama
)

$ErrorActionPreference = "Stop"

Write-Host "🚀 Starting Policy-to-Rules Generator in $Mode mode..." -ForegroundColor Cyan

$composeFiles = @("-f", "docker-compose.yml")

if ($Mode -eq "dev") {
    $composeFiles += @("-f", "docker-compose.dev.yml")
}

if ($WithOllama) {
    Write-Host "🤖 Including Ollama local LLM..." -ForegroundColor Magenta
    $composeFiles += @("-f", "docker-compose.ollama.yml")
}

if ($Mode -eq "dev") {
    Write-Host "📦 Starting development environment with hot-reload..." -ForegroundColor Yellow
    docker-compose @composeFiles up -d
    
    Write-Host ""
    Write-Host "✅ Development environment started!" -ForegroundColor Green
    Write-Host ""
    Write-Host "📊 Services:" -ForegroundColor Cyan
    Write-Host "   - App:      http://localhost:8000"
    Write-Host "   - API Docs: http://localhost:8000/docs"
    Write-Host "   - pgAdmin:  http://localhost:5050 (admin@local.dev / admin)"
    Write-Host "   - MinIO:    http://localhost:9001 (minioadmin / minioadmin)"
    if ($WithOllama) {
        Write-Host "   - Ollama:   http://localhost:11434"
    }
}
else {
    Write-Host "📦 Starting production environment..." -ForegroundColor Yellow
    docker-compose @composeFiles up -d
    
    Write-Host ""
    Write-Host "✅ Production environment started!" -ForegroundColor Green
    Write-Host ""
    Write-Host "📊 Services:" -ForegroundColor Cyan
    Write-Host "   - App:      http://localhost:8000"
    Write-Host "   - API Docs: http://localhost:8000/docs"
    Write-Host "   - MinIO:    http://localhost:9001"
    if ($WithOllama) {
        Write-Host "   - Ollama:   http://localhost:11434"
    }
}

Write-Host ""
Write-Host "📝 View logs: docker-compose logs -f app" -ForegroundColor Yellow
Write-Host ""
Write-Host "⏳ Waiting for services to be healthy..." -ForegroundColor Yellow
Start-Sleep -Seconds 10

Write-Host ""
Write-Host "🔍 Service status:" -ForegroundColor Cyan
docker-compose @composeFiles ps
