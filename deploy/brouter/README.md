# BRouter — Routing-Engine für automatische Quest-Routen (§10.2)

Selbst gehostetes [BRouter](https://github.com/abrensch/brouter) auf dem Pi. Es
verwandelt die vom reinen Kern (`core/routes.py`) gewählten **Via-Punkte** in eine
**wege-folgende** Route + Länge/Fahrzeit; der Adapter (`adapters/brouter.py`)
spricht es an. BRouter *memory-mapped* die Segmentdaten — nur die von einer Route
berührten Kacheln landen im RAM, darum trägt der Pi 3 B+ auch die Weltdaten.

**Bewusst getrennt vom Auto-Deploy:** einmal von Hand starten, läuft dann eigen­
ständig. Der Haupt-Stack spricht BRouter nur über `SADDLEQUEST_BROUTER_URL` an —
ist die Variable leer, ist das Feature schlicht aus.

## Einrichtung (auf dem Pi, im Repo-Klon)

### 1. Segmentdaten laden

Weltweit (~18 GB), einmalig, fortsetzbar:

```sh
sh deploy/brouter/download-segments.sh --dir /home/pi/brouter-segments
```

Oder klein anfangen (nur Brandenburg/Berlin) und später erweitern:

```sh
sh deploy/brouter/download-segments.sh --dir /home/pi/brouter-segments E10_N50
```

Die Kachel-Namen sind 5°×5°-Blöcke (`E<lon>_N<lat>`, Südwest-Ecke). Deutschland =
`E5_N45 E10_N45 E5_N50 E10_N50`.

### 2. Netzname des Ziel-Stacks finden

```sh
docker network ls | grep saddlequest
# Dev-Instanz: saddlequest-dev_default   ·   Stable: saddlequest_default
```

### 3. BRouter starten

```sh
BROUTER_SEGMENTS_DIR=/home/pi/brouter-segments \
BROUTER_NETWORK=saddlequest-dev_default \
docker compose -f deploy/brouter/docker-compose.brouter.yml up -d --build
```

Kurz testen (eine Route quer durch Potsdam):

```sh
curl "http://127.0.0.1:17777/brouter?lonlats=13.06,52.40|13.10,52.41&profile=trekking&alternativeidx=0&format=geojson" | head -c 300
```

Kommt GeoJSON mit `track-length` → läuft. Kommt „no segment" → die passende
Kachel fehlt (Schritt 1 erweitern).

### 4. Feature im Haupt-Stack anschalten

In der `.env` des Ziel-Stacks (z. B. `~/Saddlequest-dev/.env`):

```
SADDLEQUEST_BROUTER_URL=http://brouter:17777/brouter
```

Dann Backend neu starten (der nächste Auto-Deploy oder von Hand
`docker compose … up -d backend`). Ab jetzt kann die App Quest-Routen vorschlagen.

## Wartung

- **Kacheln nachlegen:** Schritt 1 mit weiteren Namen erneut laufen lassen — kein
  Neustart nötig, BRouter liest neue `.rd5` beim nächsten Request.
- **BRouter aktualisieren:** `BROUTER_VERSION` (Compose/Dockerfile) anpassen und
  `up -d --build` erneut.
- **Abschalten:** `SADDLEQUEST_BROUTER_URL` leeren → Feature aus, der Dienst darf
  laufen bleiben oder `docker compose -f …/docker-compose.brouter.yml down`.
