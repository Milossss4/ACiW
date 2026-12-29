# Społecznościowy System Planowania i Śledzenia Treningów (Workout Platform)

Rozproszona aplikacja webowa w architekturze mikroserwisowej (projekt z przedmiotu *Architektura chmur i wirtualizacja*).

## Architektura i Dokumentacja

- [Specyfikacja projektu](specyfikacja_projektu_spo_eczno_ciowy_system_treningowy.md)
- [1. Struktura monorepo](docs/01-monorepo-structure.md)
- [2. Schematy baz danych (ERD)](docs/02-database-schemas.md)
- [3. Kontrakty REST API i zdarzenia Apache Kafka](docs/03-api-and-kafka-contracts.md)
- [4. Przewodnik wdrożenia w chmurze (DOKS / AKS / GKE / EKS)](docs/04-cloud-deployment.md)

## Mikroserwisy

| Serwis | Port | Baza danych | Odpowiedzialność |
| :--- | :---: | :--- | :--- |
| `api-gateway` | `8000` | Valkey (rate limit) | Routing, weryfikacja JWT (Keycloak JWKS), CORS, Rate Limiting, emisja `user.registered` |
| `user-service` | `8001` | `user_db` (PostgreSQL) | Profile użytkowników, bio, relacje *follow/unfollow* |
| `workout-plan-service` | `8002` | `workout_plan_db` (PostgreSQL) | Słownik ćwiczeń, CRUD planów, widoczność, klonowanie |
| `training-log-service` | `8003` | `training_log_db` (PostgreSQL) | Sesje treningowe, serie/ciężary, historia ćwiczeń, detekcja PR |
| `body-metrics-service` | `8004` | `body_metrics_db` (PostgreSQL) | Pomiary masy i obwodów ciała, serie czasowe pod wykresy |
| `social-feed-service` | `8005` | `social_feed_db` + Valkey | Wall (plany + treningi), lajki, komentarze, cache feedu |
| `frontend` | `80` (NGINX) | — | React + TypeScript + Tailwind CSS + Recharts + `keycloak-js` |

## Wymagania wstępne (lokalne środowisko)

- **Docker Desktop** z włączonym klastrem **Kubernetes**
- **kubectl** oraz **Helm 3** (`winget install Helm.Helm` na Windows)
- **Python 3.12+** + `uv` (opcjonalnie do uruchamiania testów lokalnie)
- **Node.js 20+** (do lokalnego devu frontendu)

## Szybki start w lokalnym Kubernetes (Docker Desktop)

1. Zainstaluj bazową infrastrukturę (NGINX Ingress, PostgreSQL z 6 bazami, Apache Kafka KRaft, Valkey, Keycloak z gotowym Realmem, Prometheus + Grafana):
   ```powershell
   .\scripts\setup-local-k8s.ps1
   ```
2. Zbuduj lokalne obrazy Dockerowe wszystkich mikroserwisów i frontendu:
   ```powershell
   .\scripts\build-local-images.ps1
   ```
3. Wdróż aplikację przez Helm (`values-local.yaml`):
   ```powershell
   .\scripts\deploy-local.ps1
   ```
4. Otwórz aplikację w przeglądarce (port `8090`, aby uniknąć kolizji z Windows IIS na porcie `80`):
   - **Aplikacja (SPA):** `http://localhost:8090`
   - **API Gateway / Docs:** `http://localhost:8090/api/docs`
   - **Keycloak Admin:** `http://localhost:8090/auth` (domyślne konta testowe w `infra/keycloak/realm-export.json`: `jan.kowalski` / `demo1234`, `anna.nowak` / `demo1234`)

## Wdrożenie chmurowe (DOKS / AKS)

```bash
helm upgrade --install workout-platform infra/helm/workout-platform \
  -n workout-platform --create-namespace \
  -f infra/helm/workout-platform/values.yaml \
  -f infra/helm/workout-platform/values-cloud.yaml
```

## Testy obciążeniowe i demonstracja HPA (`k6`)

```bash
k6 run tests/load/feed-load-test.js
kubectl get hpa -n workout-platform -w
```
