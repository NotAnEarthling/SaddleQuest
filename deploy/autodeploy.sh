#!/usr/bin/env bash
# Pull-basiertes Continuous Deployment fuer den Raspberry Pi.
#
# Warum Polling statt Webhook: der Pi haengt hinter CGNAT — ein externer
# Dienst kann ihn NICHT erreichen. Hier baut nur der Pi Verbindungen nach
# aussen auf. Kein offener Port, kein Webhook-Secret, kein Dritt-Relay.
#
# Einrichten (auf dem Pi) — die einzige Instanz ist https://saddlequest.de:
#   chmod +x ~/Saddlequest-dev/deploy/autodeploy.sh
#   sudo cp ~/Saddlequest-dev/deploy/saddlequest-dev-deploy.{service,timer} /etc/systemd/system/
#   sudo systemctl enable --now saddlequest-dev-deploy.timer
# Pruefen:
#   systemctl list-timers saddlequest-dev-deploy
#   journalctl -u saddlequest-dev-deploy -f
set -euo pipefail

REPO="${REPO:-$HOME/Saddlequest-dev}"
BRANCH="${BRANCH:-main}"
# Defaults = die Werte aus saddlequest-dev-deploy.service. Ein nackter
# Aufruf trifft so dieselbe Instanz (es gibt keine docker-compose.yml mehr).
export COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.dev.yml}"
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-saddlequest-dev}"

# Deployt wird NICHT main, sondern der Branch, den die CI erst setzt, wenn
# Backend- und Frontend-Tests für diesen Commit grün sind
# (.github/workflows/ci.yml, Job „freigabe"). Rote Tests gehen so nie live.
# Lokal bleibt der Klon auf $BRANCH (main) ausgecheckt; deploy-ready ist immer
# ein Commit von main, darum genügt ein Fast-Forward.
DEPLOY_REF="${DEPLOY_REF:-deploy-ready}"

cd "$REPO"

if ! git fetch --quiet origin "$DEPLOY_REF" 2>/dev/null; then
    echo "Noch keine Freigabe (origin/${DEPLOY_REF} fehlt) — nichts zu tun."
    exit 0
fi
local_rev="$(git rev-parse HEAD)"
remote_rev="$(git rev-parse FETCH_HEAD)"

# Nichts tun, solange keine neue Freigabe da ist. Liegt die Freigabe HINTER
# dem lokalen Stand (z. B. Pi manuell vorgezogen), ebenfalls nichts tun.
if [ "$local_rev" = "$remote_rev" ] || git merge-base --is-ancestor "$remote_rev" "$local_rev"; then
    exit 0
fi

echo "Freigabe gefunden (CI grün): ${local_rev:0:7} -> ${remote_rev:0:7}"

# --ff-only: lieber hart scheitern als auf dem Server mergen.
git merge --ff-only "$remote_rev"

# Commit + Build-Zeit ins Image brennen (fuer /api/version, §21). Compose reicht
# sie als Build-Args weiter (docker-compose*.yml -> Dockerfile ARG). Der Commit
# ist der gerade ausgecheckte HEAD, die Zeit der Deploy-Moment in UTC.
export GIT_COMMIT="$(git rev-parse HEAD)"
export BUILD_TIME="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

# Baut nur, was sich geaendert hat (Layer-Cache): ohne Frontend-Aenderung
# laeuft npm gar nicht erst. Die Version-ENV steht ganz unten im Dockerfile,
# damit nur ihre Schicht neu gebaut wird, nicht der teure pip-Layer.
docker compose up -d --build

# Alte Layer wegraeumen — die SD-Karte ist klein.
docker image prune -f

echo "Deploy fertig: $(git rev-parse --short HEAD)"
