FROM python:3.11-slim

WORKDIR /app/backend

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY route_engine /app/route_engine
COPY backend/pyproject.toml ./pyproject.toml
RUN pip install --upgrade pip && pip install -e .

COPY backend .

EXPOSE 8000

# Aplica as migrações do Alembic e sobe a API na porta definida pela
# plataforma ($PORT no Render; 8000 como fallback local).
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
