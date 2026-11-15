# Die Instanz auf dem Raspberry Pi

Es gibt **eine** Instanz: **https://saddlequest.de** (Cloudflare Tunnel,
[CLOUDFLARE-TUNNEL.md](CLOUDFLARE-TUNNEL.md)). Der Dateiname „DEV" und die
Namen `docker-compose.dev.yml` / `saddlequest-dev` sind historisch: Bis
11.11.2026 lief daneben eine Stable-Instanz mit Postgres (Forgejo-Klon,
Port 8080). Sie ist entfernt — Abbau-Anleitung unten. Die Namen bleiben, weil
die systemd-Units und die Docker-Volumes (`saddlequest-dev_dbdata` …) daran
hängen; Umbenennen hieße Daten umziehen.

| | |
|---|---|
| Quelle | **GitHub** `main` |
| Klon | `/home/pi/Saddlequest-dev` |
| Port (nur `127.0.0.1`) | **8090** |
| Datenbank | **SQLite** (Volume `saddlequest-dev_dbdata`) |
| Compose-File / -Projekt | `docker-compose.dev.yml` / `saddlequest-dev` |
| Auto-Deploy-Unit | `saddlequest-dev-deploy` (alle 2 min) |
| Backup / Cleanup | `saddlequest-dev-backup`, `saddlequest-dev-cleanup` ([DB-BACKUP.md](DB-BACKUP.md)) |

---

## Einrichtung (einmalig, auf dem Pi)

```bash
git clone https://github.com/NotAnEarthling/SaddleQuest.git /home/pi/Saddlequest-dev
cd /home/pi/Saddlequest-dev
git checkout main
chmod +x deploy/autodeploy.sh

# Erststart von Hand
COMPOSE_PROJECT_NAME=saddlequest-dev docker compose -f docker-compose.dev.yml up -d --build
docker compose -f docker-compose.dev.yml -p saddlequest-dev ps
curl -s localhost:8090/api/version

# Auto-Deploy
sudo cp deploy/saddlequest-dev-deploy.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now saddlequest-dev-deploy.timer
```

Passt der Pi-User oder der Pfad nicht (`pi` / `/home/pi/...`), vorher in
`saddlequest-dev-deploy.service` anpassen.

> Hinweis 1-GB-Pi: Der Frontend-Build braucht echten Disk-Swap (zram allein
> genügt nicht — siehe CLAUDE.md).

## Betrieb

```bash
systemctl list-timers 'saddlequest*'                    # Timer aktiv?
journalctl -u saddlequest-dev-deploy -f --no-pager      # Deploy-Logs
cd /home/pi/Saddlequest-dev
docker compose -f docker-compose.dev.yml -p saddlequest-dev logs -f backend   # App-Logs
docker compose -f docker-compose.dev.yml -p saddlequest-dev logs migrate      # Migrations-Log
```

Workflow: nach GitHub `main` pushen → binnen ≤ 2 min neu gebaut, migriert
(SQLite), Backend startet nur bei erfolgreicher Migration.

## Anhalten

```bash
cd /home/pi/Saddlequest-dev
docker compose -f docker-compose.dev.yml -p saddlequest-dev down    # Volumes bleiben
sudo systemctl disable --now saddlequest-dev-deploy.timer           # Auto-Deploy pausieren
```

---

## Einmalig: alte Stable-Instanz (Postgres, :8080) abbauen

Berührt die öffentliche Instanz nicht (eigenes Compose-Projekt, eigene Volumes).

```bash
# 1. Auto-Deploy der Stable-Instanz stoppen und entfernen
sudo systemctl disable --now saddlequest-deploy.timer
sudo rm -f /etc/systemd/system/saddlequest-deploy.{service,timer}
sudo systemctl daemon-reload

# 2. Optional: Postgres-Daten vorher sichern (falls dort noch etwas wichtig ist)
cd /home/pi/Saddlequest
docker compose exec -T db pg_dump -U saddlequest saddlequest > ~/stable-postgres-$(date +%F).sql

# 3. Container stoppen (ohne -v: Volumes bleiben vorerst als Rückfallebene)
docker compose down

# 4. Wenn alles passt: Volumes, Images und Klon endgültig löschen
docker volume ls | grep '^local *saddlequest_'      # prüfen: NUR saddlequest_*, nicht saddlequest-dev_*
docker volume rm saddlequest_pgdata saddlequest_osmcache saddlequest_photos
docker image rm saddlequest-backend postgres:16-alpine 2>/dev/null || true
rm -rf /home/pi/Saddlequest
```
