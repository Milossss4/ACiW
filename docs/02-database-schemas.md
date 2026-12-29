# 2. Szczegółowe Schematy Baz Danych (ERD)

Dokument definiuje modele danych dla wszystkich mikroserwisów zgodnie ze wzorcem **Database per Service**.

## Zasady przekrojowe (obowiązujące we wszystkich bazach)

1. **Brak kluczy obcych pomiędzy bazami mikroserwisów:** Relacje między domenami są wyłącznie **referencjami logicznymi** po identyfikatorach UUID (np. `user_id` = `sub` z tokena JWT Keycloaka).
2. **Klucze główne UUIDv4 (lub UUIDv7):** Wszystkie encje domenowe używają typu `UUID`, co ułatwia generowanie ID po stronie aplikacji i korelację w zdarzeniach Kafki.
3. **Znaczniki czasu z strefą czasową:** Wszystkie kolumny daty/czasu używają `TIMESTAMPTZ` (przechowywane w UTC).
4. **Spójność stosu:** Dla wszystkich mikroserwisów (w tym `Workout Plan Service` i `Notification Service`) wybrano **PostgreSQL 16** (z wykorzystaniem `JSONB` tam, gdzie dane są półstrukturalne — np. payload postów w feedzie lub metadane powiadomień). Upraszcza to infrastrukturę lokalną, migracje (`Alembic`) oraz utrzymanie przez 2-osobowy zespół.
5. **Idempotentność konsumpcji Kafki:** Serwisy konsumujące zdarzenia z Kafki (`social_feed_db`, `notification_db`, `workout_plan_db`, `user_db`) posiadają lekką tabelę `processed_events`, chroniącą przed duplikacją przy dostarczeniu *at-least-once*.

---

## 2.1. `user_db` — User Service (PostgreSQL)

Odpowiada za profile użytkowników (synchronizowane z Keycloakiem po `sub`) oraz graf relacji społecznościowych (*follow / unfollow*).

```mermaid
erDiagram
    users {
        uuid id PK "Keycloak sub (UUID)"
        varchar username UK "VARCHAR(50), NOT NULL"
        varchar email UK "VARCHAR(255), NOT NULL"
        varchar display_name "VARCHAR(100), NOT NULL"
        text avatar_url "NULL"
        varchar bio "VARCHAR(500), NULL"
        int followers_count "DEFAULT 0, NOT NULL"
        int following_count "DEFAULT 0, NOT NULL"
        timestamptz created_at "NOT NULL"
        timestamptz updated_at "NOT NULL"
    }

    user_follows {
        uuid follower_id PK,FK "-> users.id"
        uuid followee_id PK,FK "-> users.id"
        timestamptz created_at "NOT NULL"
    }

    processed_events {
        uuid event_id PK "ID zdarzenia Kafka"
        varchar topic "VARCHAR(100), NOT NULL"
        timestamptz processed_at "NOT NULL"
    }

    users ||--o{ user_follows : "follower_id (obserwuje)"
    users ||--o{ user_follows : "followee_id (obserwowany)"
```

### Szczegóły tabel, ograniczeń i indeksów

| Tabela | Ograniczenia (Constraints) | Indeksy |
| :--- | :--- | :--- |
| `users` | `PK (id)`, `UNIQUE (username)`, `UNIQUE (email)`, `CHECK (followers_count >= 0)`, `CHECK (following_count >= 0)` | `idx_users_username_lower` na `LOWER(username)` (wyszukiwanie profili) |
| `user_follows` | `PK (follower_id, followee_id)`, `FK follower_id -> users(id) ON DELETE CASCADE`, `FK followee_id -> users(id) ON DELETE CASCADE`, `CHECK (follower_id <> followee_id)` | `idx_user_follows_followee` na `(followee_id, created_at DESC)`, `idx_user_follows_follower` na `(follower_id, created_at DESC)` |
| `processed_events` | `PK (event_id)` | `idx_processed_events_at` na `(processed_at)` (do okresowego czyszczenia) |

> **Uwaga projektowa:** Liczniki `followers_count` i `following_count` aktualizowane są atomowo w tej samej transakcji co `INSERT`/`DELETE` w `user_follows`. Po zmianie relacji lub profilu serwis publikuje zdarzenie (`user.follow-changed` / `user.profile-updated`), aby `Social & Feed Service` mógł odświeżyć swoją lokalną projekcję.

---

## 2.2. `workout_plan_db` — Workout Plan Service (PostgreSQL)

Odpowiada za słownik ćwiczeń (systemowych i własnych), wielodniowe plany treningowe, widoczność (`PRIVATE` / `PUBLIC`) oraz logikę klonowania planów.

```mermaid
erDiagram
    exercises {
        uuid id PK
        uuid created_by_user_id "NULL = systemowe, UUID = własne"
        varchar name "VARCHAR(120), NOT NULL"
        varchar muscle_group "VARCHAR(50), NOT NULL"
        varchar equipment "VARCHAR(50), NULL"
        text description "NULL"
        boolean is_system "DEFAULT FALSE, NOT NULL"
        timestamptz created_at "NOT NULL"
    }

    workout_plans {
        uuid id PK
        uuid author_id "Ref logiczna -> user.id, NOT NULL"
        varchar title "VARCHAR(150), NOT NULL"
        text description "NULL"
        varchar difficulty "beginner|intermediate|advanced, NULL"
        varchar visibility "PRIVATE|PUBLIC, DEFAULT PRIVATE"
        uuid source_plan_id FK "NULL, self-ref przy klonowaniu"
        int clone_count "DEFAULT 0, NOT NULL"
        int version "DEFAULT 1, NOT NULL"
        timestamptz published_at "NULL"
        timestamptz created_at "NOT NULL"
        timestamptz updated_at "NOT NULL"
    }

    plan_days {
        uuid id PK
        uuid plan_id FK "NOT NULL"
        smallint day_order "NOT NULL, >= 1"
        varchar name "VARCHAR(100), NOT NULL"
        text notes "NULL"
    }

    plan_day_exercises {
        uuid id PK
        uuid plan_day_id FK "NOT NULL"
        uuid exercise_id FK "NOT NULL"
        smallint exercise_order "NOT NULL, >= 1"
        smallint target_sets "NOT NULL, > 0"
        smallint target_reps_min "NOT NULL, > 0"
        smallint target_reps_max "NOT NULL, >= min"
        smallint rest_seconds "NULL, >= 0"
        varchar notes "VARCHAR(300), NULL"
    }

    processed_events {
        uuid event_id PK
        varchar topic "VARCHAR(100), NOT NULL"
        timestamptz processed_at "NOT NULL"
    }

    workout_plans ||--o{ workout_plans : "source_plan_id (sklonowany z)"
    workout_plans ||--|{ plan_days : "zawiera dni"
    plan_days ||--o{ plan_day_exercises : "zawiera ćwiczenia"
    exercises ||--o{ plan_day_exercises : "użyte w"
```

### Szczegóły tabel, ograniczeń i indeksów

| Tabela | Ograniczenia (Constraints) | Indeksy |
| :--- | :--- | :--- |
| `exercises` | `PK (id)`, `CHECK ((is_system = TRUE AND created_by_user_id IS NULL) OR (is_system = FALSE AND created_by_user_id IS NOT NULL))` | `uq_exercises_system_name` UNIQUE na `(LOWER(name)) WHERE is_system = TRUE`; `uq_exercises_user_name` UNIQUE na `(created_by_user_id, LOWER(name)) WHERE is_system = FALSE`; `idx_exercises_muscle_group` na `(muscle_group)` |
| `workout_plans` | `PK (id)`, `FK source_plan_id -> workout_plans(id) ON DELETE SET NULL`, `CHECK (visibility IN ('PRIVATE', 'PUBLIC'))`, `CHECK (difficulty IN ('beginner', 'intermediate', 'advanced'))`, `CHECK (clone_count >= 0)` | `idx_plans_author` na `(author_id, updated_at DESC)`, `idx_plans_public` na `(published_at DESC) WHERE visibility = 'PUBLIC'` |
| `plan_days` | `PK (id)`, `FK plan_id -> workout_plans(id) ON DELETE CASCADE`, `UNIQUE (plan_id, day_order)`, `CHECK (day_order >= 1)` | `idx_plan_days_plan` na `(plan_id, day_order)` |
| `plan_day_exercises` | `PK (id)`, `FK plan_day_id -> plan_days(id) ON DELETE CASCADE`, `FK exercise_id -> exercises(id) ON DELETE RESTRICT`, `UNIQUE (plan_day_id, exercise_order)`, `CHECK (target_sets > 0)`, `CHECK (target_reps_min > 0 AND target_reps_max >= target_reps_min)`, `CHECK (rest_seconds IS NULL OR rest_seconds >= 0)` | `idx_pde_day` na `(plan_day_id, exercise_order)` |

### Zasady logiki domenowej w bazie
- **Klonowanie planu (`POST /plans/{id}/clone`):** Tworzy głęboką kopię rekordów `workout_plans` (z ustawionym `source_plan_id = oryginał.id`, `visibility = 'PRIVATE'`, `author_id = klonujący`), `plan_days` i `plan_day_exercises`. Jeśli plan zawierał **własne** ćwiczenia autora (`is_system = FALSE`), tworzone są ich kopie dla klonującego użytkownika (lub dopinane istniejące o tej samej nazwie), dzięki czemu późniejsza edycja/usunięcie po stronie autora nie ma żadnego wpływu na klon.
- **Pole `version`:** Inkrementowane przy każdej aktualizacji planu — pozwala konsumentom Kafki (`Social & Feed Service`) bezpiecznie odrzucać przestarzałe zdarzenia `plan.updated`.

---

## 2.3. `training_log_db` — Training Log Service (PostgreSQL)

Odpowiada za aktywne i zakończone sesje treningowe, zapis serii/ciężarów, szybki podgląd historii ćwiczenia podczas treningu oraz wykrywanie i przechowywanie rekordów życiowych (PR).

```mermaid
erDiagram
    workout_sessions {
        uuid id PK
        uuid user_id "Ref logiczna -> user.id, NOT NULL"
        uuid plan_id "Ref logiczna -> plan.id, NULL"
        uuid plan_day_id "Ref logiczna -> plan_day.id, NULL"
        varchar title "VARCHAR(150), NOT NULL"
        varchar status "IN_PROGRESS|COMPLETED|CANCELLED"
        timestamptz started_at "NOT NULL"
        timestamptz completed_at "NULL"
        int duration_seconds "NULL"
        numeric total_volume_kg "NUMERIC(12,2), DEFAULT 0"
        smallint total_sets "DEFAULT 0, NOT NULL"
        smallint pr_count "DEFAULT 0, NOT NULL"
        boolean is_public "DEFAULT FALSE, NOT NULL"
        text notes "NULL"
        timestamptz created_at "NOT NULL"
        timestamptz updated_at "NOT NULL"
    }

    session_exercises {
        uuid id PK
        uuid session_id FK "NOT NULL"
        uuid exercise_id "Ref logiczna -> exercise.id, NOT NULL"
        varchar exercise_name_snapshot "VARCHAR(120), NOT NULL"
        varchar muscle_group_snapshot "VARCHAR(50), NULL"
        smallint exercise_order "NOT NULL, >= 1"
        text notes "NULL"
    }

    workout_sets {
        uuid id PK
        uuid session_exercise_id FK "NOT NULL"
        smallint set_number "NOT NULL, >= 1"
        varchar set_type "WARMUP|WORKING|DROPSET|FAILURE"
        smallint reps "NOT NULL, >= 0"
        numeric weight_kg "NUMERIC(6,2), NOT NULL, >= 0"
        numeric rpe "NUMERIC(3,1), NULL"
        boolean is_completed "DEFAULT TRUE, NOT NULL"
        boolean is_pr "DEFAULT FALSE, NOT NULL"
        varchar notes "VARCHAR(300), NULL"
        timestamptz logged_at "NOT NULL"
    }

    personal_records {
        uuid id PK
        uuid user_id "NOT NULL"
        uuid exercise_id "Ref logiczna -> exercise.id, NOT NULL"
        varchar record_type "MAX_WEIGHT|ESTIMATED_1RM|MAX_SET_VOLUME"
        numeric value "NUMERIC(10,2), NOT NULL"
        numeric weight_kg "NUMERIC(6,2), NOT NULL"
        smallint reps "NOT NULL"
        uuid workout_set_id FK "NOT NULL"
        uuid session_id FK "NOT NULL"
        timestamptz achieved_at "NOT NULL"
        boolean is_current "DEFAULT TRUE, NOT NULL"
    }

    workout_sessions ||--o{ session_exercises : "zawiera"
    session_exercises ||--o{ workout_sets : "serie"
    workout_sessions ||--o{ personal_records : "osiągnięte w sesji"
    workout_sets ||--o{ personal_records : "ustanowione serią"
```

### Szczegóły tabel, ograniczeń i indeksów

| Tabela | Ograniczenia (Constraints) | Indeksy |
| :--- | :--- | :--- |
| `workout_sessions` | `PK (id)`, `CHECK (status IN ('IN_PROGRESS', 'COMPLETED', 'CANCELLED'))`, `CHECK (total_volume_kg >= 0)`, `CHECK (duration_seconds IS NULL OR duration_seconds >= 0)` | `idx_sessions_user_completed` na `(user_id, completed_at DESC) WHERE status = 'COMPLETED'`; `uq_sessions_active_user` UNIQUE na `(user_id) WHERE status = 'IN_PROGRESS'` (max 1 aktywny trening naraz) |
| `session_exercises` | `PK (id)`, `FK session_id -> workout_sessions(id) ON DELETE CASCADE`, `UNIQUE (session_id, exercise_order)` | `idx_se_exercise_session` na `(exercise_id, session_id)` (szybki lookup historii ćwiczenia!) |
| `workout_sets` | `PK (id)`, `FK session_exercise_id -> session_exercises(id) ON DELETE CASCADE`, `UNIQUE (session_exercise_id, set_number)`, `CHECK (set_type IN ('WARMUP', 'WORKING', 'DROPSET', 'FAILURE'))`, `CHECK (reps >= 0 AND weight_kg >= 0)`, `CHECK (rpe IS NULL OR (rpe >= 1.0 AND rpe <= 10.0))` | `idx_sets_se` na `(session_exercise_id, set_number)` |
| `personal_records` | `PK (id)`, `FK workout_set_id -> workout_sets(id) ON DELETE CASCADE`, `FK session_id -> workout_sessions(id) ON DELETE CASCADE`, `CHECK (record_type IN ('MAX_WEIGHT', 'ESTIMATED_1RM', 'MAX_SET_VOLUME'))` | `uq_pr_current` UNIQUE na `(user_id, exercise_id, record_type) WHERE is_current = TRUE`; `idx_pr_user_history` na `(user_id, exercise_id, achieved_at DESC)` |

### Zasady logiki domenowej w bazie
- **Snapshot nazwy ćwiczenia (`exercise_name_snapshot`):** Zapisywany w momencie startu sesji/dodania ćwiczenia. Dzięki temu `Training Log Service` nie musi odpytywać `Workout Plan Service` przy wyświetlaniu historii ani przy generowaniu zdarzenia `workout.completed`.
- **Wykrywanie rekordów (PR):** Przy zamykaniu sesji (`COMPLETED`) serwis porównuje ukończone serie robocze (`set_type <> 'WARMUP'`) z aktualnym rekordem (`is_current = TRUE`) w `personal_records`:
  - `MAX_WEIGHT`: największy podniesiony ciężar dla `reps >= 1`,
  - `ESTIMATED_1RM`: estymowane 1RM ze wzoru Epleya: `weight_kg * (1 + reps / 30.0)`,
  - `MAX_SET_VOLUME`: maksymalna objętość pojedynczej serii `weight_kg * reps`.
  - Pobity rekord przestawia poprzedni na `is_current = FALSE`, wstawia nowy rekord z `is_current = TRUE`, oznacza serię flagą `is_pr = TRUE` i inkrementuje `workout_sessions.pr_count`.
- **Całkowita objętość (`total_volume_kg`):** Suma `reps * weight_kg` dla wszystkich ukończonych serii roboczych w sesji.

---

## 2.4. `body_metrics_db` — Body Metrics Service (PostgreSQL)

Odpowiada za rejestrowanie wagi oraz obwodów ciała w czasie oraz dostarczanie serii czasowych pod tabelę historii i wykresy trendów.

```mermaid
erDiagram
    body_measurements {
        uuid id PK
        uuid user_id "Ref logiczna -> user.id, NOT NULL"
        date measured_at "DATE, NOT NULL"
        numeric weight_kg "NUMERIC(5,2), NULL"
        numeric chest_cm "NUMERIC(5,2), NULL"
        numeric biceps_cm "NUMERIC(5,2), NULL"
        numeric waist_cm "NUMERIC(5,2), NULL"
        numeric thigh_cm "NUMERIC(5,2), NULL"
        numeric calf_cm "NUMERIC(5,2), NULL"
        varchar notes "VARCHAR(500), NULL"
        timestamptz created_at "NOT NULL"
        timestamptz updated_at "NOT NULL"
    }
```

### Szczegóły tabel, ograniczeń i indeksów

| Tabela | Ograniczenia (Constraints) | Indeksy |
| :--- | :--- | :--- |
| `body_measurements` | `PK (id)`, `UNIQUE (user_id, measured_at)` (jeden wpis dziennie — ułatwia upsert i czytelne wykresy), `CHECK` zapewniający wartości dodatnie (`> 0`) dla każdego niepustego pola oraz `CHECK (COALESCE(weight_kg, chest_cm, biceps_cm, waist_cm, thigh_cm, calf_cm) IS NOT NULL)` (wymagany min. 1 pomiar) | `idx_body_metrics_user_date` na `(user_id, measured_at DESC)` — obsługuje zarówno paginowaną tabelę, jak i agregacje przedziałów czasowych (np. ostatnie 30/90/365 dni, średnie tygodniowe `date_trunc('week', measured_at)`) |

---

## 2.5. `social_feed_db` + Valkey — Social & Feed Service

`Social & Feed Service` realizuje wzorzec **CQRS (Read Model)** — przechowuje zdenormalizowaną projekcję postów (publicznych planów oraz udostępnionych treningów), relacji follow oraz profili autorów, utrzymywaną asynchronicznie poprzez zdarzenia z Apache Kafka. Dzięki temu generowanie walla odbywa się **bez synchronicznych zapytań sieciowych** do pozostałych mikroserwisów.

### 2.5.1. Schemat PostgreSQL (`social_feed_db`)

```mermaid
erDiagram
    author_profiles_projection {
        uuid user_id PK "Ref logiczna -> user.id"
        varchar username "VARCHAR(50), NOT NULL"
        varchar display_name "VARCHAR(100), NOT NULL"
        text avatar_url "NULL"
        timestamptz updated_at "NOT NULL"
    }

    follow_edges_projection {
        uuid follower_id PK "Ref logiczna -> user.id"
        uuid followee_id PK "Ref logiczna -> user.id"
        timestamptz created_at "NOT NULL"
    }

    feed_posts {
        uuid id PK
        varchar post_type "WORKOUT_PLAN|WORKOUT_SESSION"
        uuid source_id "plan_id lub session_id, NOT NULL"
        uuid author_id FK "-> author_profiles_projection.user_id"
        varchar title "VARCHAR(150), NOT NULL"
        text caption "NULL"
        jsonb payload "Struktura planu lub podsumowanie treningu"
        int source_version "DEFAULT 1, NOT NULL"
        int likes_count "DEFAULT 0, NOT NULL"
        int comments_count "DEFAULT 0, NOT NULL"
        boolean is_visible "DEFAULT TRUE, NOT NULL"
        timestamptz published_at "NOT NULL"
        timestamptz updated_at "NOT NULL"
    }

    post_likes {
        uuid post_id PK,FK "-> feed_posts.id"
        uuid user_id PK "Ref logiczna -> user.id"
        timestamptz created_at "NOT NULL"
    }

    post_comments {
        uuid id PK
        uuid post_id FK "NOT NULL"
        uuid author_id FK "-> author_profiles_projection.user_id"
        varchar content "VARCHAR(1000), NOT NULL"
        timestamptz created_at "NOT NULL"
        timestamptz updated_at "NOT NULL"
    }

    processed_events {
        uuid event_id PK
        varchar topic "VARCHAR(100), NOT NULL"
        timestamptz processed_at "NOT NULL"
    }

    author_profiles_projection ||--o{ feed_posts : "jest autorem"
    author_profiles_projection ||--o{ post_comments : "komentuje"
    feed_posts ||--o{ post_likes : "polubienia"
    feed_posts ||--o{ post_comments : "komentarze"
```

### Szczegóły tabel, ograniczeń i indeksów

| Tabela | Ograniczenia (Constraints) | Indeksy |
| :--- | :--- | :--- |
| `author_profiles_projection` | `PK (user_id)` | `idx_author_proj_username` na `(username)` |
| `follow_edges_projection` | `PK (follower_id, followee_id)` | `idx_follow_proj_follower` na `(follower_id)` (do filtra „tylko obserwowani”) |
| `feed_posts` | `PK (id)`, `UNIQUE (post_type, source_id)` (idempotentność dla aktualizacji planu/treningu), `CHECK (post_type IN ('WORKOUT_PLAN', 'WORKOUT_SESSION'))`, `CHECK (likes_count >= 0 AND comments_count >= 0)` | `idx_feed_global` na `(published_at DESC, id DESC) WHERE is_visible = TRUE`; `idx_feed_type` na `(post_type, published_at DESC, id DESC) WHERE is_visible = TRUE`; `idx_feed_author` na `(author_id, published_at DESC) WHERE is_visible = TRUE` |
| `post_likes` | `PK (post_id, user_id)`, `FK post_id -> feed_posts(id) ON DELETE CASCADE` | `idx_post_likes_user` na `(user_id, post_id)` (szybkie sprawdzenie `is_liked_by_me`) |
| `post_comments` | `PK (id)`, `FK post_id -> feed_posts(id) ON DELETE CASCADE` | `idx_post_comments_post` na `(post_id, created_at ASC)` |

### Struktura kolumny `feed_posts.payload` (JSONB)

- **Dla `post_type = 'WORKOUT_PLAN'`:**
  ```json
  {
    "difficulty": "intermediate",
    "days_count": 3,
    "clone_count": 14,
    "days": [
      { "day_order": 1, "name": "Push", "exercises_count": 6 },
      { "day_order": 2, "name": "Pull", "exercises_count": 6 },
      { "day_order": 3, "name": "Legs", "exercises_count": 5 }
    ]
  }
  ```
- **Dla `post_type = 'WORKOUT_SESSION'`:**
  ```json
  {
    "duration_seconds": 3720,
    "total_volume_kg": 12450.5,
    "total_sets": 18,
    "pr_count": 2,
    "prs": [
      { "exercise_name": "Bench Press", "record_type": "MAX_WEIGHT", "weight_kg": 105.0, "reps": 5 }
    ],
    "exercises": [
      {
        "exercise_name": "Bench Press",
        "sets": [
          { "reps": 5, "weight_kg": 100.0, "is_pr": false },
          { "reps": 5, "weight_kg": 105.0, "is_pr": true }
        ]
      }
    ]
  }
  ```

### 2.5.2. Struktury cache w Valkey (`Social & Feed Service` + `API Gateway`)

| Wzorzec klucza | Typ Valkey | TTL | Zastosowanie i unieważnianie |
| :--- | :--- | :--- | :--- |
| `feed:public:{type}:v{ver}:cursor:{c}` | `STRING` (JSON) | `45s` | Cache stron globalnego walla (`type` = `all` \| `plan` \| `workout`). Unieważniany inkrementacją klucza `feed:public:version` przy publikacji nowego posta. |
| `feed:following:{user_id}:{type}:cursor:{c}` | `STRING` (JSON) | `30s` | Cache spersonalizowanego feedu obserwowanych użytkowników. |
| `post:{post_id}:counters` | `HASH` (`likes`, `comments`) | `120s` | Szybkie liczniki dla popularnych postów, aktualizowane atomowo (`HINCRBY`) przy lajku/komentarzu. |
| `ratelimit:{scope}:{id}:{window}` | `STRING` (counter) | `60s` | Rate limiting po stronie `api-gateway` (`INCR` + `EXPIRE`). |

---

## 2.6. `notification_db` — Notification Service (PostgreSQL, Etap 2 / opcjonalny)

Serwis czysto reaktywny (konsument zdarzeń `workout.completed`, `post.interacted`, `user.follow-changed`).

```mermaid
erDiagram
    notifications {
        uuid id PK
        uuid recipient_id "Ref logiczna -> user.id, NOT NULL"
        uuid actor_id "NULL dla powiadomień systemowych (np. PR)"
        varchar type "POST_LIKED|POST_COMMENTED|PLAN_CLONED|NEW_FOLLOWER|PR_ACHIEVED"
        varchar entity_type "POST|PLAN|SESSION|USER, NULL"
        uuid entity_id "UUID docelowej encji, NULL"
        varchar message "VARCHAR(300), NOT NULL"
        jsonb metadata "DEFAULT '{}', NOT NULL"
        boolean is_read "DEFAULT FALSE, NOT NULL"
        timestamptz created_at "NOT NULL"
        timestamptz read_at "NULL"
    }

    processed_events {
        uuid event_id PK
        varchar topic "VARCHAR(100), NOT NULL"
        timestamptz processed_at "NOT NULL"
    }
```

### Szczegóły indeksów
- `idx_notifications_recipient_unread` na `(recipient_id, is_read, created_at DESC)` — błyskawiczne pobieranie listy nieprzeczytanych powiadomień i badge'a w navbarze.
- `idx_notifications_recipient_all` na `(recipient_id, created_at DESC)`.

---

## 2.7. Podsumowanie przepływu danych między bazami (Event-Driven)

```mermaid
flowchart LR
    KC["Keycloak / API Gateway"] -->|"user.registered"| US[("user_db")]
    US -->|"user.profile-updated / user.follow-changed"| SF[("social_feed_db + Valkey")]
    US -->|"user.follow-changed"| NS[("notification_db")]
    WP[("workout_plan_db")] -->|"plan.published / plan.updated"| SF
    WP -->|"post.interacted: PLAN_CLONED"| NS
    TL[("training_log_db")] -->|"workout.completed"| SF
    TL -->|"workout.completed: PR"| NS
    SF -->|"post.interacted: LIKE / COMMENT"| NS
    BM[("body_metrics_db")]
```

### Uwaga na temat spójności zapisu (Transactional Outbox — opcjonalnie)
W pierwszej iteracji (MVP) serwisy publikują zdarzenie do Kafki bezpośrednio po zatwierdzeniu transakcji bazodanowej (`commit` -> `producer.send_and_wait`). Jeśli zespół zechce podnieść niezawodność na potrzeby obrony projektu, do tabel producentów (`workout_plan_db`, `training_log_db`, `social_feed_db`, `user_db`) można dodać prostą tabelę `outbox_events(id, topic, key, payload, created_at, published_at)` i lekki background task wysyłający nieopublikowane rekordy.
