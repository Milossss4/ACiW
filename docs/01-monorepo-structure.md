# 1. Struktura Monorepo i Architektura Repozytorium

Dokument opisuje projekt struktury monorepo dla **Społecznościowego Systemu Planowania i Śledzenia Treningów**, zaprojektowany pod kątem:
- **2-osobowego zespołu** (czytelny podział domen i minimalizacja konfliktów w Gicie),
- **dwóch środowisk docelowych** — lokalnego klastra Kubernetes w **Docker Desktop** (niskie zużycie RAM/CPU) oraz klastra produkcyjnego w chmurze (**DOKS / AKS**) z wykorzystaniem Helm,
- spójnego stosu technologicznego (**Python 3.12+ / FastAPI**, **React + TypeScript**, **PostgreSQL**, **Apache Kafka KRaft**, **Valkey**, **Keycloak**, **Prometheus + Grafana**).

---

## 1.1. Drzewo katalogów monorepo

```text
workout-platform/
├── .github/
│   └── workflows/
│       ├── ci-backend.yml              # Lint (ruff), testy (pytest) per zmieniony serwis
│       ├── ci-frontend.yml             # Typecheck, lint, build React SPA
│       ├── cd-build-push.yml           # Multi-stage Docker build + push obrazów do GHCR
│       └── ci-helm.yml                 # helm lint + walidacja manifestów K8s
│
├── docs/                               # Dokumentacja projektowa i architektoniczna
│   ├── 01-monorepo-structure.md        # Ten dokument
│   ├── 02-database-schemas.md          # Schematy ERD i wzorce bazodanowe
│   ├── 03-api-and-kafka-contracts.md   # Kontrakty REST + zdarzenia Kafka (etap 3)
│   └── adr/                            # Architecture Decision Records (opcjonalnie)
│
├── contracts/                          # Maszynowo czytelne kontrakty (Single Source of Truth)
│   ├── openapi/                        # Wygenerowane/współdzielone specyfikacje OpenAPI 3.1
│   │   ├── api-gateway.yaml
│   │   ├── user-service.yaml
│   │   ├── workout-plan-service.yaml
│   │   ├── training-log-service.yaml
│   │   ├── body-metrics-service.yaml
│   │   └── social-feed-service.yaml
│   └── events/                         # Schematy JSON Schema / AsyncAPI dla topików Kafki
│       ├── asyncapi.yaml
│       ├── user.registered.v1.json
│       ├── user.profile-updated.v1.json
│       ├── user.follow-changed.v1.json
│       ├── plan.published.v1.json
│       ├── plan.updated.v1.json
│       ├── workout.completed.v1.json
│       └── post.interacted.v1.json
│
├── libs/
│   └── shared/                         # Współdzielony pakiet Pythona (instalowany w serwisach)
│       ├── pyproject.toml
│       └── shared/
│           ├── __init__.py
│           ├── config.py               # Bazowa konfiguracja Pydantic Settings
│           ├── auth.py                 # Weryfikacja JWT (Keycloak JWKS) + dependency get_current_user
│           ├── health.py               # Wspólny router /health/live oraz /health/ready
│           ├── logging.py              # Strukturalne logi JSON + correlation_id
│           ├── metrics.py              # Instrumentacja Prometheus (/metrics)
│           ├── pagination.py           # Wspólne modele paginacji (cursor / limit-offset)
│           └── events/
│               ├── envelope.py         # Standardowa koperta zdarzenia Kafka (event_id, timestamp, payload)
│               ├── producer.py         # Wrapper na aiokafka AIOKafkaProducer
│               └── consumer.py         # Wrapper na aiokafka AIOKafkaConsumer + obsługa błędów
│
├── services/                           # Niezależne mikroserwisy backendowe (FastAPI)
│   ├── api-gateway/                    # Routing, weryfikacja JWT, CORS, Rate Limiting (Valkey)
│   ├── user-service/                   # Profile użytkowników, bio, relacje follow/unfollow
│   ├── workout-plan-service/           # Słownik ćwiczeń, CRUD planów, widoczność, klonowanie
│   ├── training-log-service/           # Sesje treningowe, serie/ciężary, historia, PR
│   ├── body-metrics-service/           # Waga, obwody ciała, agregacje trendów
│   ├── social-feed-service/            # Wall (plany + treningi), lajki, komentarze, cache Valkey
│   └── notification-service/           # [Etap 2 / opcjonalny] Powiadomienia ze zdarzeń Kafki
│
├── frontend/                           # Aplikacja SPA (React + TypeScript + Vite + Tailwind)
│   ├── Dockerfile                      # Multi-stage: node:22-alpine (build) -> nginx:alpine (serve)
│   ├── nginx.conf                      # Obsługa routingu SPA (try_files) + cache statyków
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── index.html
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── api/                        # Klient HTTP (Axios/Fetch) z interceptorami JWT
│       ├── auth/                       # Integracja keycloak-js + AuthProvider + ProtectedRoute
│       ├── components/                 # Wspólne komponenty UI (Layout, Navbar, Modal, Toast)
│       ├── features/                   # Moduły odpowiadające domenom mikroserwisów
│       │   ├── feed/                   # Wall, filtry, lajki, komentarze
│       │   ├── plans/                  # Kreator planów, słownik ćwiczeń, klonowanie
│       │   ├── workout-logger/         # Aktywna sesja, zapis serii, podgląd historii i PR
│       │   ├── body-metrics/           # Formularz pomiarów, tabela, wykresy (Recharts)
│       │   ├── profile/                # Profil użytkownika, obserwujący/obserwowani
│       │   └── notifications/          # [Etap 2] Lista powiadomień
│       ├── hooks/
│       ├── types/
│       └── utils/
│
├── infra/                              # Infrastruktura jako kod (K8s, Helm, Keycloak, Monitoring)
│   ├── helm/
│   │   ├── workout-platform/           # Główny Umbrella Chart aplikacji
│   │   │   ├── Chart.yaml
│   │   │   ├── values.yaml             # Wartości domyślne (wspólne)
│   │   │   ├── values-local.yaml       # Nadpisania dla Docker Desktop K8s (niskie limity CPU/RAM)
│   │   │   ├── values-cloud.yaml       # Nadpisania dla chmury (DOKS/AKS, TLS, HPA, managed DB)
│   │   │   └── templates/
│   │   │       ├── _helpers.tpl
│   │   │       ├── namespace.yaml
│   │   │       ├── ingress.yaml        # NGINX Ingress: / -> frontend, /api -> api-gateway, /auth -> keycloak
│   │   │       ├── configmap-common.yaml
│   │   │       ├── secrets.yaml        # Szablon sekretów (lokalnie z values, w chmurze ref/sealed)
│   │   │       ├── services/           # Szablony Deployment, Service, HPA per mikroserwis
│   │   │       │   ├── api-gateway.yaml
│   │   │       │   ├── user-service.yaml
│   │   │       │   ├── workout-plan-service.yaml
│   │   │       │   ├── training-log-service.yaml
│   │   │       │   ├── body-metrics-service.yaml
│   │   │       │   ├── social-feed-service.yaml
│   │   │       │   ├── notification-service.yaml
│   │   │       │   └── frontend.yaml
│   │   │       └── hpa/
│   │   │           ├── social-feed-hpa.yaml
│   │   │           └── training-log-hpa.yaml
│   │   │
│   │   └── dependencies/               # Konfiguracje zewnętrznych chartów (infra bazowa)
│   │       ├── postgres/
│   │       │   ├── values-local.yaml   # PostgreSQL z init-scriptem tworzącym osobne bazy/użytkowników
│   │       │   └── init-databases.sql  # Skrypt tworzący bazy i role per mikroserwis
│   │       ├── kafka/
│   │       │   ├── values-local.yaml   # Kafka KRaft (1 broker, bez Zookeepera, ~512Mi RAM)
│   │       │   └── topics-job.yaml     # K8s Job tworzący topiki przy starcie klastra
│   │       ├── valkey/
│   │       │   └── values-local.yaml   # Valkey standalone dla cache + rate limiting
│   │       ├── keycloak/
│   │       │   ├── values-local.yaml   # Keycloak w trybie start-dev/start z importem Realmu
│   │       │   └── values-cloud.yaml
│   │       └── monitoring/
│   │           ├── values-local.yaml   # Prometheus + Grafana (kube-prometheus-stack, tryb lekki)
│   │           └── dashboards/         # Eksportowane dashboardy JSON (K8s, FastAPI, Kafka)
│   │
│   └── keycloak/
│       └── realm-export.json           # Wersjonowana konfiguracja Realmu (klienci, role, testowi userzy)
│
├── tests/
│   ├── e2e/                            # Testy end-to-end (przepływ: login -> plan -> trening -> feed)
│   └── load/                           # Testy obciążeniowe k6 do demonstracji HPA
│       ├── feed-load-test.js
│       └── training-log-load-test.js
│
├── scripts/                            # Skrypty pomocnicze dla lokalnego devu
│   ├── setup-local-k8s.ps1             # Instalacja infra (Ingress, Postgres, Kafka, Valkey, Keycloak)
│   ├── build-local-images.ps1          # Budowanie obrazów Dockerowych pod Docker Desktop K8s
│   ├── deploy-local.ps1                # helm upgrade --install z values-local.yaml
│   └── seed-dev-data.py                # Seed słownika ćwiczeń i przykładowych danych
│
├── .gitignore
├── .dockerignore
├── .editorconfig
├── Makefile                            # Skróty komend (build, test, lint, deploy-local)
└── README.md                           # Instrukcja uruchomienia lokalnego i chmurowego
```

---

## 1.2. Wewnętrzna struktura pojedynczego mikroserwisu FastAPI

Każdy mikroserwis w `services/<nazwa-serwisu>/` zachowuje **identyczną konwencję katalogów**, co ułatwia nawigację obu osobom w zespole i automatyzację CI/CD:

```text
services/workout-plan-service/
├── Dockerfile                          # Multi-stage build (python:3.12-slim), non-root user
├── pyproject.toml                      # Zależności serwisu (uv / pip) + konfiguracja ruff/pytest
├── alembic.ini                         # Konfiguracja migracji schematu DB
├── alembic/
│   ├── env.py                          # Asynchroniczny runner Alembic (asyncpg)
│   └── versions/                       # Pliki migracji SQL/Python
├── app/
│   ├── __init__.py
│   ├── main.py                         # Tworzenie instancji FastAPI, lifespan (DB, Kafka, Valkey)
│   ├── config.py                       # Ustawienia z ENV (rozszerza shared.config)
│   ├── db/
│   │   ├── session.py                  # AsyncEngine, async_sessionmaker
│   │   └── models.py                   # Modele SQLAlchemy 2.0 (DeclarativeBase)
│   ├── schemas/                        # Modele Pydantic v2 (request/response DTO)
│   │   ├── exercise.py
│   │   └── plan.py
│   ├── repositories/                   # Warstwa dostępu do danych (zapytania SQLAlchemy)
│   │   ├── exercise_repo.py
│   │   └── plan_repo.py
│   ├── services/                       # Logika biznesowa (np. klonowanie planu, publikacja)
│   │   ├── exercise_service.py
│   │   └── plan_service.py
│   ├── api/
│   │   ├── deps.py                     # FastAPI dependencies (DB session, current user)
│   │   └── v1/
│   │       ├── router.py               # Agregacja routerów v1
│   │       ├── exercises.py
│   │       └── plans.py
│   └── messaging/                      # Komunikacja asynchroniczna (Apache Kafka)
│       ├── producer.py                 # Publikowanie zdarzeń domenowych
│       └── consumer.py                 # Konsumpcja zdarzeń (w tle w lifespan lub osobny worker)
└── tests/
    ├── conftest.py                     # Testowe fixtures (test DB / mock Kafka)
    ├── unit/
    └── integration/
```

> **Uwaga dotycząca `api-gateway`:** Nie posiada katalogów `alembic/`, `db/` ani `repositories/` (jest bezstanowy, korzysta wyłącznie z Valkey do rate limitingu oraz JWKS z Keycloaka do weryfikacji tokenów JWT).

---

## 1.3. Kluczowe decyzje architektoniczne dla monorepo

### 1. Kontekst budowania obrazów Docker (`libs/shared`)
Ponieważ mikroserwisy korzystają ze wspólnego pakietu `libs/shared`, budowanie obrazu odbywa się z **katalogu głównego repozytorium** jako Docker build context:
```bash
docker build -f services/workout-plan-service/Dockerfile -t ghcr.io/<org>/workout-plan-service:dev .
```
Dzięki temu `Dockerfile` w etapie *builder* instaluje zarówno `libs/shared`, jak i zależności konkretnego serwisu, a do finalnego obrazu `python:3.12-slim` kopiowane jest wyłącznie gotowe środowisko wirtualne (`.venv`) i kod serwisu. Każdy obraz pozostaje lekki (~120–160 MB) i niezależny.

### 2. Bazy danych: *Database per Service* (Lokalnie vs Chmura)
Zgodnie z wymaganiami przedmiotu każdy mikroserwis ma własną, odizolowaną bazę danych bez żadnych kluczy obcych pomiędzy serwisami:
- **Środowisko lokalne (Docker Desktop K8s):** Dla oszczędności RAM-u uruchamiamy **jeden** StatefulSet PostgreSQL, ale ze skryptem `init-databases.sql`, który tworzy **6 całkowicie odizolowanych baz logicznych** (`user_db`, `workout_plan_db`, `training_log_db`, `body_metrics_db`, `social_feed_db`, `notification_db`) oraz **osobnego użytkownika i hasło dla każdego mikroserwisu** (serwis fizycznie nie ma uprawnień `CONNECT` do cudzej bazy).
- **Środowisko chmurowe (DOKS / AKS):** Dzięki wstrzykiwaniu `DATABASE_URL` przez `Secret` w Helm (`values-cloud.yaml`), bez zmiany choćby jednej linii kodu możemy podpiąć zarządzanego PostgreSQL (np. DigitalOcean Managed Postgres z osobnymi bazami/rolami) lub osobne klastry per serwis.

### 3. API Gateway + NGINX Ingress Controller
W Kubernetesie rozdzielamy odpowiedzialności na dwie czytelne warstwy:
- **NGINX Ingress Controller:** Edge klastra — terminacja TLS, routing ścieżek (`/`, `/api/*`, `/auth/*`), podstawowe limity połączeń.
- **`api-gateway` (FastAPI + `httpx` + `PyJWT` + `valkey`):** Bramka aplikacyjna — weryfikacja tokenów JWT z Keycloaka (cache kluczy publicznych JWKS), obsługa CORS, rate limiting per użytkownik/IP w Valkey, propagacja nagłówków tożsamości (`X-User-Id`, `X-User-Username`, `X-User-Email`, `X-Correlation-Id`) oraz opcjonalna detekcja pierwszego logowania do emisji zdarzenia `user.registered`.
  - *Dodatkowa zaleta:* Prosty kod w tym samym stosie Python/FastAPI, brak konieczności pisania wtyczek w Javie do Keycloaka (Event Listener SPI), pełna kontrola podczas obrony projektu.

### 4. Proponowany podział prac w zespole 2-osobowym
Struktura monorepo pozwala na niemal bezkonfliktową pracę równoległą:
- **Osoba A (Domena treningowa + dane osobowe):** `workout-plan-service`, `training-log-service`, `body-metrics-service` + odpowiadające im moduły w `frontend/src/features/` (`plans`, `workout-logger`, `body-metrics`).
- **Osoba B (Tożsamość + społeczność + platforma):** `api-gateway`, `user-service`, `social-feed-service`, `notification-service`, konfiguracja `Keycloak` + `Kafka` + `Valkey` + `Helm/Monitoring` + moduły `frontend/src/features/` (`auth`, `feed`, `profile`).
- **Wspólnie:** `libs/shared`, `contracts/`, CI/CD (`.github/workflows/`), testy obciążeniowe `k6`.
