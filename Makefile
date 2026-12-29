.PHONY: help build-local deploy-local setup-infra lint-backend test-backend frontend-build

REGISTRY ?= workout-platform
TAG ?= dev
SERVICES = api-gateway user-service workout-plan-service training-log-service body-metrics-service social-feed-service

help:
	@echo "Dostępne cele:"
	@echo "  make setup-infra     - Instalacja bazowej infrastruktury w lokalnym K8s"
	@echo "  make build-local     - Zbudowanie obrazów Dockerowych wszystkich serwisów i frontendu"
	@echo "  make deploy-local    - Wdrożenie chartu Helm (values-local.yaml)"
	@echo "  make lint-backend    - Sprawdzenie stylu kodu (ruff) dla libs/shared i serwisów"
	@echo "  make test-backend    - Uruchomienie testów jednostkowych backendu (pytest)"
	@echo "  make frontend-build  - Build produkcyjny frontendu (React + Vite)"

build-local:
	@for svc in $(SERVICES); do \
		echo "Building $$svc..."; \
		docker build -f services/$$svc/Dockerfile -t $(REGISTRY)/$$svc:$(TAG) . ; \
	done
	docker build -f frontend/Dockerfile -t $(REGISTRY)/frontend:$(TAG) ./frontend

deploy-local:
	helm upgrade --install workout-platform infra/helm/workout-platform \
		-n workout-platform --create-namespace \
		-f infra/helm/workout-platform/values.yaml \
		-f infra/helm/workout-platform/values-local.yaml

lint-backend:
	uv run ruff check libs/shared services/

test-backend:
	@for svc in $(SERVICES); do \
		echo "Testing $$svc..."; \
		(cd services/$$svc && uv run pytest) ; \
	done

frontend-build:
	cd frontend && npm ci && npm run build
