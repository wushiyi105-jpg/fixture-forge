FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FIXTURE_FORGE_DB=/app/data/fixture-forge.db

WORKDIR /app

RUN pip install --no-cache-dir "uv>=0.6,<1"

COPY pyproject.toml uv.lock README.md ./
COPY fixture_forge ./fixture_forge
COPY templates ./templates
COPY static ./static
COPY migrations ./migrations
COPY alembic.ini ./
COPY data/seed.json ./data/seed.json

RUN uv sync --locked --no-dev

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import json, urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:8000/health'))['status'])"

CMD ["sh", "-c", "uv run alembic upgrade head && uv run python -m fixture_forge seed && uv run python -m fixture_forge web --host 0.0.0.0 --port 8000"]
