# Wdraża chart Helm aplikacji w lokalnym klastrze Kubernetes
$ErrorActionPreference = "Stop"

helm upgrade --install workout-platform infra/helm/workout-platform `
  -n workout-platform --create-namespace `
  -f infra/helm/workout-platform/values.yaml `
  -f infra/helm/workout-platform/values-local.yaml

Write-Host "==> Aplikacja wdrożona! Status: kubectl get pods,hpa,ingress -n workout-platform" -ForegroundColor Green
