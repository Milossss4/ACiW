# 4. Przewodnik Wdrożenia w Chmurze (Cloud-Agnostic: DOKS / AKS / GKE / EKS)

Projekt jest zaprojektowany jako **niezależny od dostawcy chmury** — jedyne wymagania to działający klaster Kubernetes (min. 2 węzły po 2 vCPU / 4 GB RAM, łącznie ~4 vCPU / 8 GB RAM), domyślny `StorageClass` oraz `LoadBalancer`.

Obrazy Dockerowe wszystkich 6 mikroserwisów i frontendu są automatycznie budowane przez GitHub Actions ([cd-build-push.yml](../.github/workflows/cd-build-push.yml)) i publikowane w GitHub Container Registry:
- `ghcr.io/milossss4/workout-platform/api-gateway:latest`
- `ghcr.io/milossss4/workout-platform/user-service:latest`
- `ghcr.io/milossss4/workout-platform/workout-plan-service:latest`
- `ghcr.io/milossss4/workout-platform/training-log-service:latest`
- `ghcr.io/milossss4/workout-platform/body-metrics-service:latest`
- `ghcr.io/milossss4/workout-platform/social-feed-service:latest`
- `ghcr.io/milossss4/workout-platform/frontend:latest`

---

## Krok 1: Utwórz klaster Kubernetes i podepnij `kubectl`

### Opcja A: DigitalOcean Kubernetes (DOKS)
```bash
doctl kubernetes cluster create workout-cluster \
  --region fra1 \
  --node-pool "name=workers;size=s-2vcpu-4gb;count=2"
doctl kubernetes cluster kubeconfig save workout-cluster
```

### Opcja B: Azure Kubernetes Service (AKS)
```bash
az group create --name rg-workout --location polandcentral
az aks create --resource-group rg-workout --name aks-workout \
  --node-count 2 --node-vm-size Standard_B2ms --generate-ssh-keys
az aks get-credentials --resource-group rg-workout --name aks-workout
```

Sprawdź, czy `kubectl` wskazuje na nowy klaster chmurowy:
```powershell
kubectl config current-context
kubectl get nodes
```

---

## Krok 2: Uprawnienia do obrazów GHCR

Masz dwie opcje:
1. **Najprostsza (dla projektu uczelnianego):** w GitHub → *Packages* ustaw widoczność wszystkich 7 pakietów `workout-platform/*` na **Public**. Wtedy klaster pobierze obrazy bez żadnego sekretu.
2. **Dla pakietów prywatnych:** utwórz `imagePullSecret` w namespace `workout-platform`:
   ```powershell
   kubectl create namespace workout-platform
   kubectl create secret docker-registry ghcr-pull-secret `
     --docker-server=ghcr.io `
     --docker-username=Milossss4 `
     --docker-password=<GITHUB_PAT_Z_READ_PACKAGES> `
     -n workout-platform
   ```
   i odkomentuj `global.imagePullSecrets` w [values-cloud.yaml](../infra/helm/workout-platform/values-cloud.yaml).

---

## Krok 3: Przygotuj domenę (własną lub darmowe `nip.io`)

Przeglądarki wymagają **HTTPS** do działania `keycloak-js` (Web Crypto / PKCE `S256`) na każdym adresie poza `localhost`.

1. Zainstaluj NGINX Ingress Controller (jeśli klaster jeszcze go nie ma), aby otrzymać publiczne IP LoadBalancera:
   ```powershell
   helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
   helm repo update
   helm upgrade --install ingress-nginx ingress-nginx/ingress-nginx -n ingress-nginx --create-namespace
   kubectl get svc ingress-nginx-controller -n ingress-nginx -w
   ```
2. Skopiuj `EXTERNAL-IP` (np. `164.92.100.55`):
   - **Bez kupowania domeny:** użyj darmowego wildcard DNS **`workout.164.92.100.55.nip.io`** — działa od ręki z Let's Encrypt!
   - **Z własną domeną:** utwórz rekord DNS `A` wskazujący na `EXTERNAL-IP`.

---

## Krok 4: Ustaw produkcyjne hasła (poza Gitem)

Skopiuj szablon sekretów:
```powershell
Copy-Item infra/helm/workout-platform/values-secrets.example.yaml infra/helm/workout-platform/values-secrets.yaml
```
Plik `values-secrets.yaml` jest w `.gitignore` — uzupełnij w nim silne hasła (albo adresy do **Managed PostgreSQL** z DigitalOcean / Azure, jeśli nie chcesz trzymać PostgreSQL w klastrze).

---

## Krok 5: Jedno polecenie wdrażające cały system

Uruchom [deploy-cloud.ps1](../scripts/deploy-cloud.ps1):

```powershell
.\scripts\deploy-cloud.ps1 `
  -Domain "workout.<TWOJE-IP>.nip.io" `
  -Email "twoj@email.pl" `
  -KeycloakAdminPassword "SilneHasloAdmin123!" `
  -PostgresAdminPassword "SilneHasloPg123!" `
  -InstallMonitoring
```

Skrypt automatycznie:
1. zainstaluje `cert-manager` i wygeneruje certyfikat SSL **Let's Encrypt** (`ClusterIssuer`),
2. wdroży PostgreSQL (10Gi PVC), Valkey, Apache Kafka KRaft (5Gi PVC + 7 topików) oraz Keycloak w trybie produkcyjnym (`start`) z automatycznie zaktualizowaną domeną HTTPS w `realm-export.json`,
3. zainstaluje **Prometheus + Grafana** (`kube-prometheus-stack`) i włączy `ServiceMonitor` zbierający `/metrics` ze wszystkich 6 mikroserwisów,
4. wdroży aplikację przez Helm z `HPA` oraz `PodDisruptionBudget`.

> Jeśli korzystasz z **Managed PostgreSQL**, wykonaj najpierw skrypt [init-databases.sql](../infra/helm/dependencies/postgres/init-databases.sql) (ze zmienionymi hasłami) na bazie zarządzanej i uruchom `deploy-cloud.ps1` z flagą `-UseManagedDb` oraz `-KeycloakDbUrl`.

---

## Krok 6: Weryfikacja, Grafana i demonstracja HPA (`k6`)

1. Sprawdź pody, certyfikat HTTPS i HPA:
   ```powershell
   kubectl get pods,certificate,ingress,hpa -n workout-platform
   ```
   Gdy `certificate` ma `READY = True`, aplikacja jest dostępna pod `https://<DOMENA>`.

2. Otwórz **Grafanę** przez `port-forward` i zaimportuj gotowy dashboard [workout-platform-dashboard.json](../infra/helm/dependencies/monitoring/dashboards/workout-platform-dashboard.json):
   ```powershell
   kubectl get secret monitoring-grafana -n monitoring -o jsonpath="{.data.admin-password}" | ForEach-Object { [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($_)) }
   kubectl port-forward svc/monitoring-grafana 3000:80 -n monitoring
   # Otwórz http://localhost:3000 (login: admin) -> Dashboards -> Import
   ```

3. Przeprowadź test obciążeniowy **k6** przeciwko chmurze i obserwuj autoskalowanie HPA na żywo w Grafanie oraz terminalu:
   ```powershell
   k6 run -e BASE_URL=https://<DOMENA> tests/load/feed-load-test.js
   kubectl get hpa -n workout-platform -w
   ```
