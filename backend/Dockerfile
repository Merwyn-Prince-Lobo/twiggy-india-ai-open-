FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    PORT=8000

WORKDIR /srv/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN pip install --no-cache-dir uv \
    && uv sync --frozen --no-dev --no-install-project

WORKDIR /srv
COPY backend/app /srv/backend/app
COPY data /srv/data

WORKDIR /srv/backend
EXPOSE 8000
CMD ["sh", "-c", "uv run --no-sync python -m app.db.seed && exec uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\""]
