# 3. Kontrakty REST API oraz Zdarzenia Apache Kafka

Dokument definiuje kontrakty komunikacji synchronicznej (REST / HTTP przez `api-gateway`) oraz asynchronicznej (topiki i payloady JSON w Apache Kafka). Każdy mikroserwis FastAPI automatycznie wystawia również żywą specyfikację OpenAPI 3.1 pod `/openapi.json` i `/docs`.

---

## 3.1. Zasady wspólne REST API

- **Punkt wejścia:** Wszystkie żądania z frontendu trafiają pod prefiks `/api/v1/...` kierowany do `api-gateway`.
- **Autoryzacja:** Nagłówek `Authorization: Bearer <JWT>` (token z Keycloaka). Po walidacji podpisu JWKS `api-gateway` wstrzykuje zaufane nagłówki wewnętrzne do mikroserwisów:
  - `X-User-Id` (`sub` — UUID użytkownika)
  - `X-User-Username` (`preferred_username`)
  - `X-User-Email` (`email`)
  - `X-User-Name` (`name`)
  - `X-Correlation-Id` (UUID żądania do śledzenia w logach)
- **Endpointy publiczne (bez JWT):**
  - `GET /api/v1/feed` (widok publicznego walla w trybie tylko do odczytu)
  - `GET /api/v1/plans/public` oraz `GET /api/v1/plans/{plan_id}` (jeśli `visibility == PUBLIC`)
  - `GET /health/live`, `GET /health/ready`, `GET /metrics`
- **Format błędów:** Standardowy format RFC/FastAPI JSON:
  ```json
  { "detail": "Workout plan not found", "code": "PLAN_NOT_FOUND", "correlation_id": "..." }
  ```

---

## 3.2. Routing i Endpointy REST per Mikroserwis

### A. User Service (`/api/v1/users`)
| Metoda | Ścieżka | Autoryzacja | Opis |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/users/me` | JWT | Pobierz własny profil (z automatycznym fallbackiem utworzenia profilu przy pierwszym wywołaniu) |
| `PATCH` | `/api/v1/users/me` | JWT | Aktualizacja `display_name`, `avatar_url`, `bio` (publikuje `user.profile-updated`) |
| `GET` | `/api/v1/users/{user_id}` | Opcjonalnie JWT | Pobierz publiczny profil użytkownika (w tym flagę `is_followed_by_me`) |
| `GET` | `/api/v1/users?q=&limit=&offset=` | Opcjonalnie JWT | Wyszukiwanie użytkowników po `username` / `display_name` |
| `POST` | `/api/v1/users/{user_id}/follow` | JWT | Zaobserwuj użytkownika (publikuje `user.follow-changed`) |
| `DELETE` | `/api/v1/users/{user_id}/follow` | JWT | Przestań obserwować użytkownika (publikuje `user.follow-changed`) |
| `GET` | `/api/v1/users/{user_id}/followers` | Opcjonalnie JWT | Lista obserwujących |
| `GET` | `/api/v1/users/{user_id}/following` | Opcjonalnie JWT | Lista obserwowanych |

### B. Workout Plan Service (`/api/v1/exercises`, `/api/v1/plans`)
| Metoda | Ścieżka | Autoryzacja | Opis |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/exercises?muscle_group=&q=` | JWT | Lista ćwiczeń systemowych + własnych zalogowanego użytkownika |
| `POST` | `/api/v1/exercises` | JWT | Dodanie własnego ćwiczenia do słownika |
| `DELETE` | `/api/v1/exercises/{exercise_id}` | JWT | Usunięcie własnego ćwiczenia (jeśli nieużywane w planach) |
| `GET` | `/api/v1/plans` | JWT | Lista własnych planów treningowych użytkownika |
| `GET` | `/api/v1/plans/public` | Publiczny | Lista publicznych planów (paginacja) |
| `POST` | `/api/v1/plans` | JWT | Utworzenie wielodniowego planu (jeśli `PUBLIC` -> publikuje `plan.published`) |
| `GET` | `/api/v1/plans/{plan_id}` | Opcjonalnie JWT | Szczegóły planu z dniami i ćwiczeniami (prywatny tylko dla autora) |
| `PUT` | `/api/v1/plans/{plan_id}` | JWT | Pełna aktualizacja planu i jego dni (publikuje `plan.published` / `plan.updated`) |
| `PATCH` | `/api/v1/plans/{plan_id}/visibility` | JWT | Zmiana widoczności `PRIVATE` <-> `PUBLIC` (publikuje `plan.published` / `plan.updated`) |
| `DELETE` | `/api/v1/plans/{plan_id}` | JWT | Usunięcie planu (jeśli był publiczny -> `plan.updated` z `visibility: PRIVATE`) |
| `POST` | `/api/v1/plans/{plan_id}/clone` | JWT | Głębokie sklonowanie publicznego planu na konto użytkownika (publikuje `post.interacted` z `PLAN_CLONED`) |

### C. Training Log Service (`/api/v1/workouts`)
| Metoda | Ścieżka | Autoryzacja | Opis |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/v1/workouts/sessions` | JWT | Rozpoczęcie aktywnej sesji (na podstawie `plan_id` + `plan_day_id` lub dowolny trening) |
| `GET` | `/api/v1/workouts/sessions/active` | JWT | Pobranie bieżącej aktywnej sesji (`IN_PROGRESS`) |
| `GET` | `/api/v1/workouts/sessions` | JWT | Historia ukończonych sesji treningowych (paginacja) |
| `GET` | `/api/v1/workouts/sessions/{session_id}` | JWT | Szczegóły sesji (ćwiczenia, serie, PR, objętość) |
| `POST` | `/api/v1/workouts/sessions/{session_id}/exercises` | JWT | Dodanie ćwiczenia do aktywnej sesji |
| `POST` | `/api/v1/workouts/sessions/{session_id}/exercises/{se_id}/sets` | JWT | Zapis wykonanej serii (`reps`, `weight_kg`, `set_type`, `rpe`, `notes`) |
| `DELETE` | `/api/v1/workouts/sessions/{session_id}/sets/{set_id}` | JWT | Usunięcie błędnie wpisanej serii w aktywnej sesji |
| `POST` | `/api/v1/workouts/sessions/{session_id}/complete` | JWT | Zakończenie treningu: wyliczenie objętości, czasu, detekcja PR, opcjonalne `is_public: true` + `notes` (publikuje `workout.completed`) |
| `POST` | `/api/v1/workouts/sessions/{session_id}/cancel` | JWT | Anulowanie aktywnej sesji |
| `GET` | `/api/v1/workouts/exercises/{exercise_id}/history` | JWT | Podgląd poprzednich wyników dla danego ćwiczenia (w trakcie treningu) |
| `GET` | `/api/v1/workouts/prs` | JWT | Lista aktualnych rekordów życiowych użytkownika |

### D. Body Metrics Service (`/api/v1/body-metrics`)
| Metoda | Ścieżka | Autoryzacja | Opis |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/body-metrics?from=&to=&limit=&offset=` | JWT | Historia pomiarów ciała (tabela) |
| `POST` | `/api/v1/body-metrics` | JWT | Dodanie lub nadpisanie (upsert) pomiaru dla wybranej daty (`measured_at`) |
| `DELETE` | `/api/v1/body-metrics/{measurement_id}` | JWT | Usunięcie pomiaru |
| `GET` | `/api/v1/body-metrics/trends?range=90d` | JWT | Zagregowane serie czasowe i delty (waga vs pas/klatka/biceps/udo/łydka) pod wykresy |

### E. Social & Feed Service (`/api/v1/feed`)
| Metoda | Ścieżka | Autoryzacja | Opis |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/feed?scope=all\|following&type=all\|plan\|workout&cursor=&limit=` | Opcjonalnie JWT | Pobranie walla (z obsługą cache Valkey, filtrów oraz flagi `is_liked_by_me`) |
| `GET` | `/api/v1/feed/posts/{post_id}` | Opcjonalnie JWT | Szczegóły pojedynczego posta |
| `POST` | `/api/v1/feed/posts/{post_id}/like` | JWT | Polubienie posta (publikuje `post.interacted`) |
| `DELETE` | `/api/v1/feed/posts/{post_id}/like` | JWT | Cofnięcie polubienia |
| `GET` | `/api/v1/feed/posts/{post_id}/comments` | Opcjonalnie JWT | Lista komentarzy pod postem |
| `POST` | `/api/v1/feed/posts/{post_id}/comments` | JWT | Dodanie komentarza (publikuje `post.interacted`) |
| `DELETE` | `/api/v1/feed/posts/{post_id}/comments/{comment_id}` | JWT | Usunięcie własnego komentarza |

---

## 3.3. Zdarzenia Apache Kafka

### Wspólna koperta zdarzenia (`EventEnvelope`)
Każda wiadomość trafiająca na topik Kafki ma ustandaryzowaną strukturę (klucz partycji = `aggregate_id`, co gwarantuje zachowanie kolejności zdarzeń dla tego samego obiektu):

```json
{
  "event_id": "a6f2a6c4-9b70-4c9b-94d8-303fa96d1a2e",
  "event_type": "workout.completed",
  "event_version": 1,
  "occurred_at": "2026-12-29T13:10:00Z",
  "producer": "training-log-service",
  "correlation_id": "8e31d55e-0b6d-4b2c-90d4-b78c7371e80b",
  "payload": {}
}
```

### Matryca topików, producentów i konsumentów

| Topik | Klucz partycji | Producent | Konsumenci | Schemat JSON |
| :--- | :--- | :--- | :--- | :--- |
| `user.registered` | `user_id` | `api-gateway` (pierwsze logowanie) | `user-service`, `social-feed-service` | [user.registered.v1.json](../contracts/events/user.registered.v1.json) |
| `user.profile-updated` | `user_id` | `user-service` | `social-feed-service` | [user.profile-updated.v1.json](../contracts/events/user.profile-updated.v1.json) |
| `user.follow-changed` | `follower_id` | `user-service` | `social-feed-service`, `notification-service` | [user.follow-changed.v1.json](../contracts/events/user.follow-changed.v1.json) |
| `plan.published` | `plan_id` | `workout-plan-service` | `social-feed-service` | [plan.published.v1.json](../contracts/events/plan.published.v1.json) |
| `plan.updated` | `plan_id` | `workout-plan-service` | `social-feed-service` | [plan.updated.v1.json](../contracts/events/plan.updated.v1.json) |
| `workout.completed` | `session_id` | `training-log-service` | `social-feed-service`, `notification-service` | [workout.completed.v1.json](../contracts/events/workout.completed.v1.json) |
| `post.interacted` | `target_id` | `social-feed-service`, `workout-plan-service` | `notification-service`, `social-feed-service` | [post.interacted.v1.json](../contracts/events/post.interacted.v1.json) |
