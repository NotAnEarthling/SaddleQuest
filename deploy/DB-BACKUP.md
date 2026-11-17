# Backups der DEV-Instanz (SQLite + Fotos)

Die SD-Karte im Pi ist sterblich (PROJECT.md §21). `deploy/backup.sh` sichert
nächtlich die **SQLite-Datenbank** (alle Fahrten, Konten, Kampagnen) und die
**Trophäen-Fotos** der POI-Entdeckungen (§10.1) — rein über Docker, konsistent
per SQLite-Online-Backup-API.

## Einrichten (auf dem Pi)

```bash
sudo cp ~/Saddlequest-dev/deploy/saddlequest-dev-backup.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now saddlequest-dev-backup.timer
```

Prüfen / sofort testen:

```bash
systemctl list-timers saddlequest-dev-backup      # nächster Lauf
sudo systemctl start saddlequest-dev-backup       # jetzt einmal ausführen
journalctl -u saddlequest-dev-backup -n 30 --no-pager
ls -lh ~/saddlequest-backups                      # die Sicherungen
```

Default: nächtlich 03:30, 14 Tage Aufbewahrung, Ziel `~/saddlequest-backups`
(auf der SD-Karte). Das schützt schon gegen ein kaputtes DB-Volume oder einen
Fehlgriff — aber **nicht** gegen den Tod der SD-Karte selbst. Dafür braucht es
ein zweites, physisch getrenntes Ziel.

## Zweites Ziel: USB-Stick (überlebt den SD-Tod)

1. Stick einstecken, Gerät finden (`lsblk`), dauerhaft mounten (fstab), z. B.
   nach `/mnt/stick`.
2. In `saddlequest-dev-backup.service` das Ziel umbiegen:
   ```
   Environment=BACKUP_DIR=/mnt/stick/saddlequest
   ```
   Dann `sudo systemctl daemon-reload`. Das war's — der Rest bleibt gleich.

> Tipp: Ist der Stick beim Backup nicht gemountet, schlägt der Lauf hörbar fehl
> (im Journal), statt still ins Leere zu sichern. Ein per fstab fest
> gemounteter Stick vermeidet das.

Tailnet-Ziel statt Stick? Denselben Weg: `BACKUP_DIR` auf einen gemounteten
Netz-Share zeigen lassen.

## Wiederherstellen

Aus einer Sicherung `db-<stamp>.db` (+ optional `photos-<stamp>.tar.gz`):

```bash
cd ~/Saddlequest-dev
export COMPOSE_FILE=docker-compose.dev.yml COMPOSE_PROJECT_NAME=saddlequest-dev
BK=~/saddlequest-backups            # bzw. /mnt/stick/saddlequest
STAMP=20260806-032000               # gewünschte Sicherung

# 1) Backend anhalten, damit niemand in die DB schreibt
docker compose stop backend

# 2) DB zurückspielen (in das dbdata-Volume, als saddlequest.db)
docker run --rm --user 0:0 -v saddlequest-dev_dbdata:/data -v "$BK":/in \
    --entrypoint cp saddlequest-backend-dev "/in/db-${STAMP}.db" /data/saddlequest.db

# 3) Fotos zurückspielen (optional)
docker run --rm --user 0:0 -v saddlequest-dev_photos:/photos -v "$BK":/in \
    --entrypoint sh saddlequest-backend-dev -c \
    "rm -rf /photos/* && tar -xzf /in/photos-${STAMP}.tar.gz -C /photos"

# 4) Wieder hochfahren (migrate gibt die Dateien dabei wieder dem App-Nutzer)
docker compose up -d
```

Die zurückgespielte DB muss nicht migriert werden, wenn sie vom selben oder
einem älteren Schema stammt — der `migrate`-Service fährt beim Start ohnehin
`alembic upgrade head` (idempotent). Aus einer NEUEREN DB (anderes Schema) in
einen älteren Stand zurückzuspielen wird nicht unterstützt (Alembic kennt kein
Auto-Downgrade der Daten).

## Ab und zu einen Restore testen

Ein Backup ist erst dann eins, wenn es sich zurückspielen lässt. Am einfachsten:
eine Sicherung mit `sqlite3 db-<stamp>.db "PRAGMA integrity_check;"` prüfen
(erwartet `ok`) oder gelegentlich in ein Wegwerf-Volume zurückspielen.
