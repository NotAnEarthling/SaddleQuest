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

# Version-/Build-Metadaten für /api/version (§21). BEWUSST ganz am Ende: Der
# Commit ändert sich bei jedem Deploy, und eine ARG/ENV-Schicht bricht den
# Layer-Cache aller nachfolgenden Schritte. Hier unten bleibt der teure
# pip-install-Layer gecacht — nur diese eine billige Schicht wird neu gebaut.
# Werte kommen als Build-Args vom Deploy (autodeploy.sh) über Compose; ohne sie
# (nackter `docker build`) bleibt es bei „unknown".
ARG GIT_COMMIT=unknown
ARG BUILD_TIME=unknown
ENV SADDLEQUEST_GIT_COMMIT=$GIT_COMMIT \
    SADDLEQUEST_BUILD_TIME=$BUILD_TIME

EXPOSE 8000

# create_app() liest die DB-URL aus SADDLEQUEST_DATABASE_URL (db/session.py).
CMD ["uvicorn", "--factory", "saddlequest.api:create_app", \
     "--host", "0.0.0.0", "--port", "8000"]
