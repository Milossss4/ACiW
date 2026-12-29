FROM python:3.12-slim AS builder

WORKDIR /build
RUN pip install --no-cache-dir uv

COPY libs/shared /build/libs/shared
COPY services/api-gateway/pyproject.toml /build/services/api-gateway/pyproject.toml

RUN uv venv /opt/venv && \
    uv pip install --python /opt/venv/bin/python --no-cache /build/libs/shared && \
    uv pip install --python /opt/venv/bin/python --no-cache -r /build/services/api-gateway/pyproject.toml

FROM python:3.12-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN groupadd -r app && useradd -r -g app app
WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY services/api-gateway/app /app/app

USER app
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
