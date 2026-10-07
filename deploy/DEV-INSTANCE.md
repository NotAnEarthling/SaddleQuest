# Zweite (Development-) Instanz auf demselben Raspberry Pi

Ziel: **Stable** und **Development** gleichzeitig auf demselben Pi laufen lassen,
um beide Stände nebeneinander zeigen zu können.

| | Stable / Current | Development |
|---|---|---|
| Quelle | **Forgejo** `main` (unberührt) | **GitHub** `main` (hierhin pushen wir) |
| Klon | `/home/pi/Saddlequest` | `/home/pi/Saddlequest-dev` |
| Port (nur `127.0.0.1`) | **8080** | **8090** |
| Öffentlich | — | **https://saddlequest.de** (Cloudflare Tunnel, [CLOUDFLARE-TUNNEL.md](CLOUDFLARE-TUNNEL.md)) |
| Datenbank | Postgres | **SQLite** (schont den 1-GB-Pi) |
| Compose-File | `docker-compose.yml` | `docker-compose.dev.yml` |
| Compose-Projekt | `saddlequest` | `saddlequest-dev` |
| Image-Tag | `saddlequest-backend` | `saddlequest-backend-dev` |
| Auto-Deploy-Unit | `saddlequest-deploy` | `saddlequest-dev-deploy` |

Beide Instanzen sind durch **eigene Compose-Projektnamen** vollständig isoliert
(getrennte Container, Netzwerke und Volumes). Die Stable-Instanz wird bei der
Einrichtung **nicht angefasst**.

---

## Einrichtung (einmalig, auf dem Pi)

### 1. Development-Klon aus GitHub anlegen

```bash
# Aus GitHub klonen (NICHT aus Forgejo — das ist die Quelle der Stable-Instanz).
git clone https://github.com/NotAnEarthling/SaddleQuest.git /home/pi/Saddlequest-dev
cd /home/pi/Saddlequest-dev
# Sicherstellen, dass origin wirklich auf GitHub zeigt:
git remote -v            # origin -> https://github.com/NotAnEarthling/SaddleQuest.git
git checkout main
chmod +x deploy/autodeploy.sh
```

### 2. Erststart von Hand (prüfen, dass alles hochkommt)

```bash
cd /home/pi/Saddlequest-dev
COMPOSE_PROJECT_NAME=saddlequest-dev \
  docker compose -f docker-compose.dev.yml up -d --build
docker compose -f docker-compose.dev.yml -p saddlequest-dev ps
```

Danach öffentlich unter **https://saddlequest.de** (sobald der Cloudflare Tunnel
auf `localhost:8090` zeigt). Die Ports sind nur auf `127.0.0.1` gebunden — direkt
prüfen auf dem Pi mit `curl -s localhost:8090/api/version`, vom Rechner aus per
SSH-Tunnel (`ssh -L 8090:localhost:8090 pi@Saddlequest-PI` → http://localhost:8090).
Die Stable-Instanz auf `127.0.0.1:8080` läuft unverändert weiter.

> Hinweis 1-GB-Pi: Der Frontend-Build braucht echten Disk-Swap (zram allein
> genügt nicht — siehe CLAUDE.md). Falls du für die Stable-Instanz bereits Swap
> eingerichtet hast, gilt der auch hier; ein zweiter Build zur selben Zeit ist
> aber der Spitzenlast-Fall, den die versetzten Timer (siehe unten) vermeiden.

### 3. Auto-Deploy per systemd (pollt GitHub `main` alle 2 min)

```bash
sudo cp /home/pi/Saddlequest-dev/deploy/saddlequest-dev-deploy.{service,timer} \
        /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now saddlequest-dev-deploy.timer
```

Passt der Pi-User oder der Pfad nicht (`pi` / `/home/pi/...`), vorher in
`saddlequest-dev-deploy.service` anpassen — genau wie bei der Stable-Unit.

---

## Betrieb

```bash
# Läuft der Timer?
systemctl list-timers 'saddlequest*'

# Deploy-Logs (Development)
journalctl -u saddlequest-dev-deploy -f --no-pager

# App-Logs (Development)
cd /home/pi/Saddlequest-dev
docker compose -f docker-compose.dev.yml -p saddlequest-dev logs -f backend
```

## Workflow ab jetzt

1. Wir entwickeln und pushen nach **GitHub `main`**.
2. Der Timer sieht den neuen Commit binnen ≤ 2 min, baut neu, migriert (SQLite),
   startet das Backend nur bei erfolgreicher Migration.
3. **https://saddlequest.de** zeigt den neuen Stand; die Stable-Instanz (:8080) bleibt stabil.

## Zurückrollen / anhalten

```bash
# Development-Instanz stoppen (Stable bleibt unberührt)
cd /home/pi/Saddlequest-dev
docker compose -f docker-compose.dev.yml -p saddlequest-dev down

# Auto-Deploy pausieren
sudo systemctl disable --now saddlequest-dev-deploy.timer

# SQLite-Daten der Dev-Instanz komplett verwerfen (frischer Start)
docker volume rm saddlequest-dev_dbdata
```

## Optional: später doch Postgres statt SQLite

Wenn die Dev-Instanz irgendwann produktionsgleich testen soll, den `db`-Service
aus `docker-compose.yml` in `docker-compose.dev.yml` übernehmen (eigenes Volume,
Host-Port z. B. `127.0.0.1:5433:5432`) und die beiden
`SADDLEQUEST_DATABASE_URL` auf `postgresql+psycopg://…@db:5432/…` umstellen.
Auf 1 GB RAM aber erst nach einem Blick auf `docker stats`.
