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

# Datenbank ist SQLite (Standardbibliothek) — kein DB-Treiber nötig.
RUN pip install --no-cache-dir .

# Eigener, unprivilegierter Nutzer: Das Backend läuft NICHT als root. Eine
# Lücke im App-Code gibt damit nur die Rechte dieses Nutzers her.
# Die Verzeichnisse, in die die App schreibt (OSM-Cache, Trophäen-Fotos,
# SQLite-Datei), gehören ihm. Bestehende Docker-Volumes, die noch root gehören,
# richtet der migrate-Service bei jedem Deploy (docker-compose.dev.yml).
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app/cache/overpass /app/photos /data \
    && chown -R app:app /app/cache /app/photos /data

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

USER app

# create_app() liest die DB-URL aus SADDLEQUEST_DATABASE_URL (db/session.py).
CMD ["uvicorn", "--factory", "saddlequest.api:create_app", \
     "--host", "0.0.0.0", "--port", "8000"]
