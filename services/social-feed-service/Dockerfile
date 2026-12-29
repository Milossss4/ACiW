FROM python:3.12-slim AS builder

WORKDIR /build
RUN pip install --no-cache-dir uv

COPY libs/shared /build/libs/shared
COPY services/social-feed-service/pyproject.toml /build/services/social-feed-service/pyproject.toml

RUN uv venv /opt/venv && \
    uv pip install --python /opt/venv/bin/python --no-cache /build/libs/shared && \
    uv pip install --python /opt/venv/bin/python --no-cache -r /build/services/social-feed-service/pyproject.toml

FROM python:3.12-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN groupadd -r app && useradd -r -g app app
WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY services/social-feed-service/app /app/app
COPY services/social-feed-service/alembic.ini /app/alembic.ini
COPY services/social-feed-service/alembic /app/alembic

USER app
EXPOSE 8005

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8005"]
