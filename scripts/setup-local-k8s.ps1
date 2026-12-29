# Skrypt uruchamiający bazową infrastrukturę lokalną w klastrze Kubernetes (Docker Desktop)
$ErrorActionPreference = "Stop"

Write-Host "==> 1. Tworzenie namespace workout-platform..." -ForegroundColor Cyan
kubectl create namespace workout-platform --dry-run=client -o yaml | kubectl apply -f -

Write-Host "==> 2. Konfiguracja NGINX Ingress Controller (port 8090, aby uniknąć kolizji z IIS na 80)..." -ForegroundColor Cyan
$hasNginx = kubectl get ingressclass nginx --ignore-not-found
if (-not $hasNginx) {
  kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.12.0/deploy/static/provider/cloud/deploy.yaml
}
kubectl patch svc ingress-nginx-controller -n ingress-nginx --type='json' `
  -p='[{"op":"replace","path":"/spec/ports/0/port","value":8090}]'

Write-Host "==> 3. Konfiguracja PostgreSQL (6 odizolowanych baz)..." -ForegroundColor Cyan
kubectl create configmap postgres-init-sql `
  --from-file=init-databases.sql=infra/helm/dependencies/postgres/init-databases.sql `
  -n workout-platform --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f infra/helm/dependencies/postgres/postgres-local.yaml

Write-Host "==> 4. Wdrażanie Valkey..." -ForegroundColor Cyan
kubectl apply -f infra/helm/dependencies/valkey/valkey-local.yaml

Write-Host "==> 5. Wdrażanie Apache Kafka (KRaft) + tworzenie topików..." -ForegroundColor Cyan
kubectl apply -f infra/helm/dependencies/kafka/kafka-kraft-local.yaml

Write-Host "==> 6. Konfiguracja i wdrażanie Keycloak z realm-export.json..." -ForegroundColor Cyan
kubectl create configmap keycloak-realm-config `
  --from-file=realm-export.json=infra/keycloak/realm-export.json `
  -n workout-platform --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f infra/helm/dependencies/keycloak/keycloak-local.yaml

Write-Host "==> Gotowe! Sprawdź status podów: kubectl get pods -n workout-platform" -ForegroundColor Green
