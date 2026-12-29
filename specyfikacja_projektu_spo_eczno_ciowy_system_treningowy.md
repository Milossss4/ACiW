# Specyfikacja Projektu: Społecznościowy System Planowania i Śledzenia Treningów

> **Kontekst dla Agenta AI:** Ten dokument stanowi główną specyfikację wymagań (PRD + Architektura) dla projektu akademickiego z przedmiotu *Architektura chmur i wirtualizacja* (studia magisterskie, informatyka). Zespół składa się z 2 osób. Na podstawie tego dokumentu będziemy wspólnie rozwijać szczegółową dokumentację techniczną (schematy baz danych, kontrakty API, manifesty K8s), a następnie implementować system krok po kroku.

## 1. Cel i założenia projektu

Celem projektu jest stworzenie skalowalnej, rozproszonej aplikacji webowej działającej w architekturze mikroserwisowej. Aplikacja łączy w sobie funkcje zaawansowanego dziennika treningowego, kreatora planów, dziennika pomiarów ciała oraz platformy społecznościowej (wall/feed) dla osób trenujących (np. na siłowni).

### Kluczowe założenia projektowe (wymagania przedmiotu):

* **Architektura mikroserwisowa** na backendzie z zachowaniem wzorca *Database per Service*.

* **Komunikacja asynchroniczna (Event-Driven)** oparta o **Apache Kafka**.

* **Orkiestracja kontenerów** za pomocą **Kubernetes (K8s)**.

* **Środowisko deweloperskie:** pełne uruchomienie lokalne na klastrze Kubernetes w **Docker Desktop**.

* **Środowisko produkcyjne:** finalne wdrożenie i udostępnienie aplikacji w chmurze (np. DigitalOcean DOKS / Azure AKS + ewentualne usługi zarządzane dla zaoszczędzenia zasobów).

* **Frontend:** aplikacja typu SPA napisana w **React**.

## 2. Wymagania funkcjonalne

### 2.1. Konta użytkowników i autoryzacja (IAM)

* Rejestracja i logowanie użytkowników obsługiwane przez zewnętrzny system tożsamości (**Keycloak** – OAuth2 / OpenID Connect, tokeny JWT).

* Zarządzanie profilem użytkownika: nazwa wyświetlana, avatar, krótki opis (bio).

* Relacje społecznościowe: możliwość obserwowania (*follow / unfollow*) innych użytkowników.

### 2.2. Kreator i zarządzanie planami treningowymi

* Tworzenie wielodniowych planów treningowych (np. *Push/Pull/Legs*, *FBW 3x/tydzień*).

* Każdy dzień treningowy składa się z listy ćwiczeń (wybieranych ze słownika ćwiczeń lub dodawanych własnych) wraz z docelową liczbą serii, zakresem powtórzeń oraz sugerowanym czasem przerwy.

* Kontrola widoczności planu: **Prywatny** lub **Publiczny**.

* **Klonowanie planów:** użytkownik może zapisać (sklonować) publiczny plan innego użytkownika na swoje konto i dowolnie go edytować bez wpływu na oryginał.

### 2.3. Dziennik treningowy (Workout Logger)

* Uruchomienie aktywnej sesji treningowej na podstawie wybranego dnia z planu treningowego (lub jako trening dowolny).

* Rejestrowanie w czasie rzeczywistym faktycznie wykonanych serii: liczba powtórzeń, użyty ciężar (kg), opcjonalnie notatka.

* Podgląd historii danego ćwiczenia (wyniki z poprzednich sesji) w trakcie trwania treningu.

* Podsumowanie treningu po jego zakończeniu (całkowita objętość treningowa, czas trwania, informacja o ewentualnych nowych rekordach życiowych – PR).

### 2.4. Część społecznościowa (Wall / Feed)

Wall agreguje dwa główne typy treści udostępnianych przez użytkowników:

1. **Publiczne plany treningowe:** prezentacja struktury planu i liczby dni treningowych z przyciskiem szybkiego zapisania/sklonowania planu.

2. **Posty z ukończonych treningów (Workout Posts):** po zakończeniu sesji treningowej użytkownik może zdecydować się na jej upublicznienie na wallu. Post zawiera podsumowanie wyników (wykonane ćwiczenia, serie, powtórzenia, podniesione ciężary, całkowitą objętość, ewentualne pobite rekordy oraz opcjonalny opis/komentarz autora).

**Interakcje na wallu:**

* Lajkowanie postów (zarówno planów, jak i ukończonych treningów).

* Komentowanie postów.

* Filtrowanie walla (np. wszystkie publiczne / tylko obserwowani użytkownicy / tylko plany / tylko ukończone treningi).

### 2.5. Dziennik pomiarów ciała (Body Metrics)

* Regularne wprowadzanie pomiarów z datą: masa ciała (kg) oraz obwody (klatka piersiowa, biceps, pas/brzuch, udo, łydka).

* Historia pomiarów w formie tabeli.

* Wykresy trendów w czasie (np. zmiana wagi w kolejnych tygodniach zestawiona ze zmianą obwodu pasa).

## 3. Architektura mikroserwisowa

System podzielony jest na niezależne mikroserwisy, z których każdy odpowiada za konkretną domenę biznesową i posiada własną bazę danych (lub odizolowany schemat).

| Mikroserwis | Zakres odpowiedzialności | Sugerowana baza danych | 
| ----- | ----- | ----- | 
| **API Gateway** | Pojedynczy punkt wejścia dla frontendu. Routing zapytań, weryfikacja tokenów JWT z Keycloaka, CORS, Rate Limiting. | Brak | 
| **User Service** | Przechowywanie profili użytkowników (synchronizowanych z Keycloakiem), bio oraz relacji *follow/unfollow*. | PostgreSQL | 
| **Workout Plan Service** | Słownik ćwiczeń, CRUD planów treningowych, zarządzanie widocznością (publiczny/prywatny), logika klonowania planów. | PostgreSQL (lub MongoDB) | 
| **Training Log Service** | Obsługa sesji treningowych, zapisywanie serii/ciężarów, historia ćwiczeń oraz wykrywanie rekordów (PR). | PostgreSQL | 
| **Body Metrics Service** | Rejestrowanie i pobieranie historii wagi oraz obwodów ciała, agregacje do wykresów. | PostgreSQL | 
| **Social & Feed Service** | Agregacja walla (publiczne plany + posty z ukończonych treningów), obsługa lajków i komentarzy, cache'owanie feedu. | PostgreSQL + **Valkey** (cache) | 
| **Notification Service** *(opcjonalny / etap 2)* | Generowanie powiadomień dla użytkowników (np. o nowym lajku, komentarzu, sklonowaniu planu lub nowym rekordzie). | PostgreSQL / MongoDB | 

## 4. Komunikacja między serwisami i Apache Kafka

* **Komunikacja synchroniczna (REST / HTTP):** Frontend komunikuje się z mikroserwisami wyłącznie poprzez **API Gateway**.

* **Komunikacja asynchroniczna (Apache Kafka):** Wykorzystywana do rozprzęgania mikroserwisów i propagacji zdarzeń domenowych w architekturze Event-Driven.

### Główne topiki i zdarzenia w Kafce:

1. `user.registered`

   * **Producent:** Keycloak (przez Event Listener) lub bramka po pierwszym logowaniu.

   * **Konsument:** `User Service` (tworzy rekord profilu).

2. `plan.published` / `plan.updated`

   * **Producent:** `Workout Plan Service`

   * **Konsument:** `Social & Feed Service` (dodaje/aktualizuje wpis planu na wallu).

3. `workout.completed`

   * **Producent:** `Training Log Service` (gdy użytkownik kończy trening).

   * **Konsumenci:**

     * `Social & Feed Service` (jeśli w payloadzie flaga `isPublic: true`, tworzy post z wynikami treningu na wallu).

     * `Notification Service` (np. gratulacje z okazji pobicia rekordu życiowego).

4. `post.interacted` (lajki, komentarze, klonowanie planu)

   * **Producent:** `Social & Feed Service` / `Workout Plan Service`

   * **Konsument:** `Notification Service`, `Workout Plan Service` (aktualizacja licznika sklonowań).

## 5. Stos technologiczny i infrastruktura

* **Frontend:** React + TypeScript, Tailwind CSS, biblioteka wykresów (np. Recharts lub Chart.js – pod wykresy pomiarów ciała), klient HTTP (Axios/Fetch) z integracją `keycloak-js`.

* **Backend:** **Python 3.12+ z frameworkiem FastAPI** (lekki, asynchroniczny, automatycznie generujący dokumentację OpenAPI/Swagger).
  * *Kluczowe biblioteki:* `uvicorn` (serwer ASGI), `SQLAlchemy` (async) + `asyncpg` + `Alembic` (baza PostgreSQL i migracje), `aiokafka` (komunikacja z Apache Kafka), `valkey-py` / `redis` (klient cache), `PyJWT` / `python-jose` (weryfikacja tokenów JWT z Keycloaka).

* **Autoryzacja (IAM):** **Keycloak** (uruchamiany jako kontener w K8s, eksportowana konfiguracja Realmu dla łatwego odtwarzania środowiska).

* **API Gateway:** NGINX Ingress Controller, Kong lub dedykowany Gateway.

* **Broker wiadomości:** **Apache Kafka** (w trybie KRaft – bez Zookeepera, w celu ograniczenia zużycia RAM-u lokalnie; wdrażana np. przez Helm lub operatora Strimzi).

* **Cache:** **Valkey** (open-source'owy fork Redisa) używany przez `Social & Feed Service` do cache'owania walla.

* **Orkiestracja:** **Kubernetes** (manifesty YAML / **Helm Charts**).

* **Monitoring i obserwowalność:** **Prometheus + Grafana** (metryki klastrów, podów, zużycia CPU/RAM oraz metryki Kafki).

* **CI/CD:** GitHub Actions (automatyczne budowanie obrazów Dockerowych i publikacja w GitHub Container Registry – GHCR).

## 6. Wymagania chmurowe i niefunkcjonalne (kryteria oceny projektu)

1. **Konteneryzacja:** Każdy mikroserwis oraz frontend posiadają zoptymalizowany `Dockerfile` (multi-stage build, bazujący na lekkim obrazie `python:3.12-slim`).

2. **Konfiguracja i sekrety:** Brak zahardkodowanych haseł – wykorzystanie `ConfigMap` oraz `Secret` w Kubernetesie.

3. **Health Checks:** Każdy serwis wystawia endpointy `/health/live` oraz `/health/ready` skonfigurowane jako `livenessProbe` i `readinessProbe` w K8s.

4. **Autoskalowanie (HPA):** Skonfigurowany `HorizontalPodAutoscaler` dla wybranych serwisów (np. `Social & Feed Service` lub `Training Log Service`) w celu demonstracji skalowania pod obciążeniem (testy obciążeniowe np. w `k6`).

5. **Przenośność (Local -> Cloud):** Możliwość uruchomienia całego systemu lokalnie w Docker Desktop (z ograniczonymi limitami zasobów w manifestach) oraz łatwego przepięcia konfiguracji (np. przez różne pliki `values.yaml` w Helm) na środowisko chmurowe.

## 7. Oczekiwane kolejne kroki (dla Agenta AI)

Na podstawie powyższej specyfikacji, proszę o pomoc w realizacji następujących etapów:

1. Zaprojektowanie struktury monorepo (katalogi dla mikroserwisów FastAPI, frontendu, manifestów K8s/Helm oraz konfiguracji Keycloaka).

2. Zaprojektowanie szczegółowych schematów baz danych (ERD) dla każdego mikroserwisu.

3. Zdefiniowanie kontraktów REST API (OpenAPI/Swagger) oraz schematów JSON dla zdarzeń w Apache Kafka.

4. Wygenerowanie bazowej infrastruktury lokalnej (K8s manifesty dla Kafki, Keycloaka, Valkey, PostgreSQL) i stopniowa implementacja kolejnych mikroserwisów.