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

# Zustand liegt in .git/ (nie im Arbeitsbaum, nie committet, übersteht Pulls):
#   sq-deployed-rev  Commit, der zuletzt ERFOLGREICH gebaut und gestartet wurde.
#   sq-failed-rev    "<commit> <unix-zeit>" des letzten gescheiterten Builds.
# Früher galt „HEAD == Freigabe" als „schon deployt". Weil der Merge VOR dem
# Build passiert, hielt sich das Skript nach einem gescheiterten Build (z. B.
# PyPI-Timeout, 17.11.2026) für fertig und versuchte es nie wieder.
DEPLOYED_FILE="$REPO/.git/sq-deployed-rev"
FAILED_FILE="$REPO/.git/sq-failed-rev"
# Nach einem Fehlschlag so lange warten, bevor derselbe Commit erneut gebaut
# wird — sonst baut der Pi bei einem dauerhaften Fehler alle 2 Minuten.
RETRY_AFTER_S="${RETRY_AFTER_S:-900}"

if ! git fetch --quiet origin "$DEPLOY_REF" 2>/dev/null; then
    echo "Noch keine Freigabe (origin/${DEPLOY_REF} fehlt) — nichts zu tun."
    exit 0
fi
local_rev="$(git rev-parse HEAD)"
remote_rev="$(git rev-parse FETCH_HEAD)"
deployed_rev="$(cat "$DEPLOYED_FILE" 2>/dev/null || true)"

# Diese Freigabe läuft bereits.
if [ "$deployed_rev" = "$remote_rev" ]; then
    exit 0
fi
# Liegt die Freigabe HINTER dem lokalen Stand (Pi manuell vorgezogen), nichts tun.
if [ "$local_rev" != "$remote_rev" ] && git merge-base --is-ancestor "$remote_rev" "$local_rev"; then
    exit 0
fi
# Derselbe Commit ist eben erst gescheitert → Pause abwarten.
if [ -f "$FAILED_FILE" ]; then
    read -r failed_rev failed_at < "$FAILED_FILE" || true
    if [ "${failed_rev:-}" = "$remote_rev" ] && [ $(( $(date +%s) - ${failed_at:-0} )) -lt "$RETRY_AFTER_S" ]; then
        exit 0
    fi
fi

if [ "$local_rev" != "$remote_rev" ]; then
    echo "Freigabe gefunden (CI grün): ${local_rev:0:7} -> ${remote_rev:0:7}"
    # --ff-only: lieber hart scheitern als auf dem Server mergen.
    git merge --ff-only "$remote_rev"
else
    echo "Erneuter Versuch für ${remote_rev:0:7} (noch nicht erfolgreich deployt)"
fi

# Commit + Build-Zeit ins Image brennen (fuer /api/version, §21). Compose reicht
# sie als Build-Args weiter (docker-compose*.yml -> Dockerfile ARG). Der Commit
# ist der gerade ausgecheckte HEAD, die Zeit der Deploy-Moment in UTC.
export GIT_COMMIT="$(git rev-parse HEAD)"
export BUILD_TIME="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

# Baut nur, was sich geaendert hat (Layer-Cache): ohne Frontend-Aenderung
# laeuft npm gar nicht erst. Die Version-ENV steht ganz unten im Dockerfile,
# damit nur ihre Schicht neu gebaut wird, nicht der teure pip-Layer.
# Scheitert der Build, läuft die alte Version unverändert weiter.
if ! docker compose up -d --build; then
    echo "$remote_rev $(date +%s)" > "$FAILED_FILE"
    echo "Deploy FEHLGESCHLAGEN: ${remote_rev:0:7} — neuer Versuch in $(( RETRY_AFTER_S / 60 )) min" >&2
    exit 1
fi
echo "$remote_rev" > "$DEPLOYED_FILE"
rm -f "$FAILED_FILE"

# Alte Layer wegraeumen — die SD-Karte ist klein.
docker image prune -f

echo "Deploy fertig: $(git rev-parse --short HEAD)"
