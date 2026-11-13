$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$dockerfile = Join-Path $raiz "docker\quality-gate"

Write-Host "Construyendo zeraime-quality..."
docker build -t zeraime-quality:latest $dockerfile

Write-Host "Descargando validador HTML y Semgrep..."
docker pull ghcr.io/validator/validator:latest
docker pull semgrep/semgrep

Write-Host "Quality Gate instalado."
