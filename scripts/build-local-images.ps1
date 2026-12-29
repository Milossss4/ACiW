# Buduje lokalne obrazy Dockerowe wszystkich mikroserwisów i frontendu pod Docker Desktop K8s
$ErrorActionPreference = "Stop"

$registry = "workout-platform"
$tag = "dev"
$services = @(
    "api-gateway",
    "user-service",
    "workout-plan-service",
    "training-log-service",
    "body-metrics-service",
    "social-feed-service"
)

foreach ($svc in $services) {
    Write-Host "==> Building $svc..." -ForegroundColor Cyan
    docker build -f "services/$svc/Dockerfile" -t "${registry}/${svc}:${tag}" .
}

Write-Host "==> Building frontend..." -ForegroundColor Cyan
docker build -f "frontend/Dockerfile" -t "${registry}/frontend:${tag}" ./frontend

Write-Host "==> Wszystkie obrazy zbudowane pomyślnie!" -ForegroundColor Green
