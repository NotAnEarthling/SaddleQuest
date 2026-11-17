#!/usr/bin/env bash
# Nächtliches Backup der DEV-Instanz: SQLite-Datenbank + Trophäen-Fotos.
#
# Warum so: Die SD-Karte im Pi ist sterblich (PROJECT.md §21). Ein Ausfall darf
# nicht alle Fahrten mitnehmen. Das Backup läuft REIN ÜBER DOCKER — es liest die
# beiden benannten Volumes (dbdata, photos) und schreibt in ein Zielverzeichnis.
# Zwei Gründe:
#   * Konsistenz: Die SQLite-Online-Backup-API zieht einen sauberen Snapshot,
#     auch WÄHREND der Server schreibt — ein nacktes `cp` könnte einen halben
#     Schreibvorgang erwischen.
#   * Rechte: Die Volume-Dateien gehören root (der Backend-Container läuft als
#     root). Alle Dateioperationen laufen darum in Containern, nicht auf dem Host
#     — so gibt es keine Permission-Stolperfallen.
#
# SOFORT nutzbar (schreibt per Default auf die SD-Karte). Für ein zweites,
# überlebendes Ziel (USB-Stick, Tailnet-Share) einfach BACKUP_DIR setzen:
#   BACKUP_DIR=/mnt/stick/saddlequest ~/Saddlequest-dev/deploy/backup.sh
#
# Einrichten als nächtlicher Timer (auf dem Pi):
#   sudo cp ~/Saddlequest-dev/deploy/saddlequest-dev-backup.{service,timer} /etc/systemd/system/
#   sudo systemctl enable --now saddlequest-dev-backup.timer
# Prüfen:
#   systemctl list-timers saddlequest-dev-backup
#   journalctl -u saddlequest-dev-backup -f
set -euo pipefail

# --- Konfiguration (per Env überschreibbar) ----------------------------------
PROJECT="${COMPOSE_PROJECT_NAME:-saddlequest-dev}"
IMAGE="${BACKUP_IMAGE:-saddlequest-backend-dev}"
BACKUP_DIR="${BACKUP_DIR:-$HOME/saddlequest-backups}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
# Pfad der SQLite-Datei IM Volume (docker-compose.dev.yml: sqlite:////data/…).
DB_IN_VOLUME="${BACKUP_DB_PATH:-/data/saddlequest.db}"

DB_VOLUME="${PROJECT}_dbdata"
PHOTOS_VOLUME="${PROJECT}_photos"

stamp="$(date -u +%Y%m%d-%H%M%S)"
db_out="db-${stamp}.db"
photos_out="photos-${stamp}.tar.gz"

mkdir -p "$BACKUP_DIR" 2>/dev/null || true

echo "Backup nach ${BACKUP_DIR} (Projekt ${PROJECT}) …"

# Alle Hilfscontainer laufen bewusst als root (--user 0:0): Das Image läuft
# sonst als „app“ (uid 10001) und dürfte nicht in ~/saddlequest-backups schreiben.

# --- 1) SQLite konsistent sichern (Online-Backup-API) ------------------------
# `python -` liest das Skript von stdin; die Pfade danach landen in argv[1..].
docker run --rm -i --user 0:0 \
    -v "${DB_VOLUME}:/data" \
    -v "${BACKUP_DIR}:/out" \
    --entrypoint python \
    "$IMAGE" - "$DB_IN_VOLUME" "/out/${db_out}" <<'PY'
import sqlite3
import sys

source, target = sys.argv[1], sys.argv[2]
src = sqlite3.connect(source)
dst = sqlite3.connect(target)
try:
    with dst:
        src.backup(dst)  # konsistenter Snapshot, auch unter Schreiblast
finally:
    dst.close()
    src.close()
PY

# Sanity: eine leere Datei wäre ein stilles Scheitern (§3: lieber laut).
if [ ! -s "${BACKUP_DIR}/${db_out}" ]; then
    echo "FEHLER: DB-Backup ${db_out} ist leer/fehlt." >&2
    exit 1
fi

# --- 2) Trophäen-Fotos der POI-Entdeckungen mitsichern (§10.1) ---------------
# Nutzerdaten, die NICHT in der DB liegen. Fehlt das Volume/ist es leer, ist der
# Tarball eben klein — kein Grund zum Abbruch.
docker run --rm --user 0:0 \
    -v "${PHOTOS_VOLUME}:/photos:ro" \
    -v "${BACKUP_DIR}:/out" \
    --entrypoint tar \
    "$IMAGE" -czf "/out/${photos_out}" -C /photos . || \
    echo "Hinweis: Foto-Backup übersprungen (Volume leer oder fehlt)."

# --- 3) Rotation: alte Backups wegräumen (im Container, wegen root-Rechten) ---
docker run --rm --user 0:0 \
    -v "${BACKUP_DIR}:/out" \
    --entrypoint find \
    "$IMAGE" /out -maxdepth 1 -type f \
    \( -name 'db-*.db' -o -name 'photos-*.tar.gz' \) \
    -mtime "+${KEEP_DAYS}" -delete

echo "Backup fertig: ${db_out} (+ Fotos), älter als ${KEEP_DAYS} Tage entfernt."
