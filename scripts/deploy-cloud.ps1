<#
.SYNOPSIS
  Uniwersalny skrypt wdrożenia Workout Platform na dowolnym klastrze Kubernetes w chmurze
  (DigitalOcean DOKS / Azure AKS / GCP GKE / AWS EKS).

.EXAMPLE
  .\scripts\deploy-cloud.ps1 `
    -Domain "workout.123.45.67.89.nip.io" `
    -Email "twoj@email.pl" `
    -KeycloakAdminPassword "SilneHasloAdmin123!" `
    -PostgresAdminPassword "SilneHasloPg123!" `
    -InstallMonitoring
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$Domain,

    [Parameter(Mandatory = $true)]
    [string]$Email,

    [Parameter(Mandatory = $true)]
    [string]$KeycloakAdminPassword,

    [string]$PostgresAdminPassword = "",
    [string]$KeycloakDbUrl = "jdbc:postgresql://postgres:5432/keycloak_db",
    [string]$KeycloakDbUser = "keycloak_user",
    [string]$KeycloakDbPassword = "keycloak_local_pw",
    [string]$ImageTag = "latest",
    [string]$SecretsValuesFile = "infra/helm/workout-platform/values-secrets.yaml",
    [switch]$UseManagedDb,
    [switch]$InstallMonitoring
)

$ErrorActionPreference = "Stop"
$ns = "workout-platform"

Write-Host "==> 1. Tworzenie namespace $ns..." -ForegroundColor Cyan
kubectl create namespace $ns --dry-run=client -o yaml | kubectl apply -f -

Write-Host "==> 2. Sprawdzanie NGINX Ingress Controller..." -ForegroundColor Cyan
if (-not (kubectl get ingressclass nginx --ignore-not-found)) {
    helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
    helm repo update
    helm upgrade --install ingress-nginx ingress-nginx/ingress-nginx `
        -n ingress-nginx --create-namespace
}

Write-Host "==> 3. Sprawdzanie cert-manager (Let's Encrypt HTTPS)..." -ForegroundColor Cyan
if (-not (kubectl get crd clusterissuers.cert-manager.io --ignore-not-found)) {
    helm repo add jetstack https://charts.jetstack.io
    helm repo update
    helm upgrade --install cert-manager jetstack/cert-manager `
        -n cert-manager --create-namespace `
        --set crds.enabled=true
}

if (-not $UseManagedDb) {
    if (-not $PostgresAdminPassword) {
        throw "Podaj -PostgresAdminPassword lub użyj -UseManagedDb dla zewnętrznej bazy zarządzanej."
    }
    Write-Host "==> 4. Wdrażanie PostgreSQL (StatefulSet + 10Gi PVC)..." -ForegroundColor Cyan
    kubectl create secret generic postgres-admin-secret `
        --from-literal=POSTGRES_USER=postgres `
        --from-literal=POSTGRES_PASSWORD=$PostgresAdminPassword `
        -n $ns --dry-run=client -o yaml | kubectl apply -f -

    kubectl create configmap postgres-init-sql `
        --from-file=init-databases.sql=infra/helm/dependencies/postgres/init-databases.sql `
        -n $ns --dry-run=client -o yaml | kubectl apply -f -

    kubectl apply -f infra/helm/dependencies/postgres/postgres-cloud.yaml
    kubectl rollout status statefulset/postgres -n $ns --timeout=180s
} else {
    Write-Host "==> 4. Pomijam lokalny PostgreSQL (-UseManagedDb)." -ForegroundColor Yellow
}

Write-Host "==> 5. Wdrażanie Valkey oraz Apache Kafka KRaft (z 5Gi PVC)..." -ForegroundColor Cyan
kubectl apply -f infra/helm/dependencies/valkey/valkey-local.yaml
kubectl apply -f infra/helm/dependencies/kafka/kafka-kraft-cloud.yaml

Write-Host "==> 6. Konfiguracja i wdrożenie Keycloak (tryb produkcyjny HTTPS)..." -ForegroundColor Cyan
$realmJson = Get-Content -Raw infra/keycloak/realm-export.json | ConvertFrom-Json
$spaClient = $realmJson.clients | Where-Object { $_.clientId -eq "workout-frontend" }
$spaClient.rootUrl = "https://$Domain"
$spaClient.redirectUris = @("https://$Domain/*", "http://localhost:8090/*", "http://localhost:5173/*")
$spaClient.webOrigins = @("https://$Domain", "+")
$spaClient.attributes.'post.logout.redirect.uris' = "https://$Domain/*"
$tmpRealm = Join-Path $env:TEMP "realm-export-cloud.json"
$realmJson | ConvertTo-Json -Depth 20 | Set-Content -Path $tmpRealm -Encoding utf8

kubectl create configmap keycloak-realm-config `
    --from-file=realm-export.json=$tmpRealm `
    -n $ns --dry-run=client -o yaml | kubectl apply -f -
Remove-Item $tmpRealm -Force

kubectl create configmap keycloak-cloud-config `
    --from-literal=KC_HOSTNAME="https://$Domain/auth" `
    -n $ns --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret generic keycloak-secret `
    --from-literal=KC_BOOTSTRAP_ADMIN_USERNAME=admin `
    --from-literal=KC_BOOTSTRAP_ADMIN_PASSWORD=$KeycloakAdminPassword `
    --from-literal=KC_DB_URL=$KeycloakDbUrl `
    --from-literal=KC_DB_USERNAME=$KeycloakDbUser `
    --from-literal=KC_DB_PASSWORD=$KeycloakDbPassword `
    -n $ns --dry-run=client -o yaml | kubectl apply -f -

kubectl apply -f infra/helm/dependencies/keycloak/keycloak-cloud.yaml

$enableServiceMonitor = "false"
if ($InstallMonitoring) {
    Write-Host "==> 7. Instalacja Prometheus + Grafana (kube-prometheus-stack)..." -ForegroundColor Cyan
    helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
    helm repo update
    helm upgrade --install monitoring prometheus-community/kube-prometheus-stack `
        -n monitoring --create-namespace `
        -f infra/helm/dependencies/monitoring/values-cloud.yaml
    $enableServiceMonitor = "true"
}

Write-Host "==> 8. Wdrażanie aplikacji Workout Platform przez Helm..." -ForegroundColor Cyan
$helmArgs = @(
    "upgrade", "--install", "workout-platform", "infra/helm/workout-platform",
    "-n", $ns, "--create-namespace",
    "-f", "infra/helm/workout-platform/values.yaml",
    "-f", "infra/helm/workout-platform/values-cloud.yaml",
    "--set", "global.imageTag=$ImageTag",
    "--set", "ingress.host=$Domain",
    "--set", "certManager.createClusterIssuer=true",
    "--set", "certManager.email=$Email",
    "--set", "commonEnv.KEYCLOAK_ISSUER=https://$Domain/auth/realms/workout-platform",
    "--set", "commonEnv.CORS_ORIGINS=https://$Domain",
    "--set", "monitoring.serviceMonitor.enabled=$enableServiceMonitor"
)

if (Test-Path $SecretsValuesFile) {
    $helmArgs += @("-f", $SecretsValuesFile)
}

& helm @helmArgs

Write-Host ""
Write-Host "==> Wdrożenie zakończone! Sprawdź status:" -ForegroundColor Green
Write-Host "    kubectl get pods,ingress,certificate,hpa -n $ns"
Write-Host "    Aplikacja: https://$Domain"
Write-Host "    Swagger:   https://$Domain/api/docs"
Write-Host "    Keycloak:  https://$Domain/auth/admin/"
