# Saddlequest-Backend (FastAPI). Läuft auf ARM64 (Raspberry Pi) wie auf x86.
# Gebaut wird über docker-compose.yml; Start via App-Factory create_app().
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# Metadaten + Quellen zuerst: setuptools findet die Pakete unter src/
# (pyproject: [tool.setuptools.packages.find] where = ["src"]).
COPY pyproject.toml ./
COPY src/ ./src/

# [postgres] zieht psycopg — Wheels existieren für aarch64, kein Compiler nötig.
RUN pip install --no-cache-dir ".[postgres]"

# adapters/overpass.py legt seinen OSM-Cache hierhin (im Compose als Volume).
RUN mkdir -p /app/cache/overpass

EXPOSE 8000

# create_app() liest die DB-URL aus SADDLEQUEST_DATABASE_URL (db/session.py).
CMD ["uvicorn", "--factory", "saddlequest.api:create_app", \
     "--host", "0.0.0.0", "--port", "8000"]
