# Saddlequest-Backend (FastAPI). Läuft auf ARM64 (Raspberry Pi) wie auf x86.
# Gebaut wird über docker-compose.yml; Start via App-Factory create_app().
FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# 1) Abhängigkeiten EXAKT aus uv.lock (Versionen + Hashes), ohne dev-Extras.
#    uv dient nur als Werkzeug zum Lesen des Lockfiles: von PyPI geholt (Wheels
#    auch für arm64), Version fest wie in CI, und in DERSELBEN Schicht wieder
#    entfernt — im Image bleibt davon nichts.
#    Eigene Schicht vor den Quellen: Ändert sich nur Code, bleibt dieser teure
#    Schritt gecacht — auf dem Pi spürbar schneller. --frozen: uv.lock wird nur
#    gelesen, nie neu aufgelöst; passt es nicht zu pyproject.toml, fängt das
#    schon die CI (uv sync --locked).
#    PIP_DEFAULT_TIMEOUT/PIP_RETRIES: pip gibt sonst nach 15 s ohne Daten auf —
#    auf dem Pi riss so am 17.11.2026 ein Download von PyPI ab und der Deploy
#    scheiterte. Gilt nur in dieser Build-Schicht, nicht zur Laufzeit.
COPY pyproject.toml uv.lock ./
RUN export PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=10 \
    && pip install --no-cache-dir uv==0.11.32 \
    && uv export --frozen --no-dev --no-emit-project --format requirements-txt -o /tmp/requirements.txt \
    && pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt \
    && pip uninstall -y uv \
    && rm /tmp/requirements.txt

# 2) Das Projekt selbst, ohne erneute Auflösung (--no-deps). setuptools findet
#    die Pakete unter src/ (pyproject: [tool.setuptools.packages.find]).
#    Datenbank ist SQLite (Standardbibliothek) — kein DB-Treiber nötig.
COPY src/ ./src/
RUN pip install --no-cache-dir --no-deps .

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
# Abhängigkeits-Layer gecacht — nur diese eine billige Schicht wird neu gebaut.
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
