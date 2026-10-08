#!/usr/bin/env bash
# Löscht unbestätigte Neu-Konten nach Ablauf der Gnadenfrist (§17, Pflicht-
# Verifizierung ab 08.10.2026, s. db/cleanup.py).
#
# Läuft als `docker compose exec` IN den bereits laufenden backend-Container —
# anders als backup.sh braucht das keine eigenen Volume-Mounts: der Container
# hat die richtige SADDLEQUEST_DATABASE_URL schon über die Compose-Umgebung.
#
# Einrichten als täglicher Timer (auf dem Pi, pro Instanz mit passendem
# COMPOSE_FILE/COMPOSE_PROJECT_NAME in der jeweiligen .service-Datei):
#   sudo cp ~/Saddlequest-dev/deploy/saddlequest-dev-cleanup.{service,timer} /etc/systemd/system/
#   sudo systemctl enable --now saddlequest-dev-cleanup.timer
# Prüfen:
#   systemctl list-timers saddlequest-dev-cleanup
#   journalctl -u saddlequest-dev-cleanup -f
set -euo pipefail

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.dev.yml}"
COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-saddlequest-dev}"

export COMPOSE_FILE COMPOSE_PROJECT_NAME

docker compose exec -T backend python -m saddlequest.db.cleanup
