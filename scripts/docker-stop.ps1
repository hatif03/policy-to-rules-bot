# Policy-to-Rules Generator - Docker Stop Script (Windows)
# Usage: .\scripts\docker-stop.ps1 [-RemoveVolumes]

param(
    [switch]$RemoveVolumes
)

$ErrorActionPreference = "Stop"

Write-Host "🛑 Stopping Policy-to-Rules Generator..." -ForegroundColor Cyan

if ($RemoveVolumes) {
    Write-Host "⚠️  Removing containers AND volumes (all data will be lost)..." -ForegroundColor Red
    docker-compose -f docker-compose.yml -f docker-compose.dev.yml down -v
    Write-Host "✅ Containers and volumes removed" -ForegroundColor Green
}
else {
    docker-compose -f docker-compose.yml -f docker-compose.dev.yml down
    Write-Host "✅ Containers stopped (volumes preserved)" -ForegroundColor Green
}

