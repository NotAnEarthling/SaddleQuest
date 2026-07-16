# Saddlequest — Hinweise für Claude Code

**Maßgebliche Referenz: [PROJECT.md](PROJECT.md)** — die Design-Bibel des Projekts.
Bei jeder Unsicherheit über *Was* und *Warum* gilt PROJECT.md; insbesondere die
eisernen Design-Prinzipien in §3 (nicht verhandelbar). Vor größeren Arbeiten die
relevanten Abschnitte lesen: §8 (Effort-Scoring/Physik), §17 (Architektur),
§19 (Bau-Reihenfolge).

## Architektur-Grundsatz

Der Domänen-Kern (`src/saddlequest/core/`) ist ein **reines Python-Modul**:
Fahrt rein → Zahlen raus. Er darf **nichts** von FastAPI, Datenbanken oder UI
wissen und muss der bestgetestete Teil des Codes sein (das ist der Moat).

## Umgebung & Befehle

- Entwicklung in **WSL2 (Ubuntu)**; Projektpfad dort: `/mnt/c/Users/enils/Desktop/Fahrrad RPG`
- Virtuelle Umgebung: `.venv/` (mit **uv** angelegt: `uv venv .venv --python 3.14`;
  uv liegt in `~/.local/bin`). Hinweis: uv-venvs enthalten kein pip.
- Installation: `uv pip install --python .venv/bin/python -e ".[dev]"`
- Tests: `.venv/bin/python -m pytest`
- API-Server (Dev): `.venv/bin/uvicorn --factory saddlequest.api:create_app --reload`
- Frontend (Dev, unter **Windows**, nicht WSL — Node läuft dort nativ):
  `cd frontend && npm install && npm run dev` → http://localhost:5173
  (Vite-Proxy leitet /api an die FastAPI in WSL weiter; beide Server parallel starten)
- Datenbank: `SADDLEQUEST_DATABASE_URL` (Default: SQLite `./saddlequest.db`).
  Postgres via `docker compose up -d db`, dann
  `SADDLEQUEST_DATABASE_URL=postgresql+psycopg://saddlequest:saddlequest@localhost:5432/saddlequest`
  (Extra installieren: `.[postgres]`). PostGIS bewusst vertagt — der Geo-Join
  Track↔OSM ist in core/surfaces.py in reinem Python gelöst; das Image ist
  darum schlichtes `postgres:16-alpine`. Der DB-Port ist nur auf `127.0.0.1`
  gebunden (lokal nutzbar, aus dem Netz/Tailnet nicht).

## Deployment (Raspberry Pi, ARM64)

Produktiv läuft alles in Docker auf einem Raspberry Pi 3 B+ (1 GB RAM),
erreichbar über Tailscale: **http://Saddlequest-PI:8080**

- Stack: `docker compose up -d --build` (Services: `db`, `backend`, `web`)
- **Single-Origin, kein CORS:** `web` (nginx) liefert das gebaute Frontend *und*
  proxyt `/api/*` ans Backend. Der Slash am Ende von `proxy_pass`
  (`frontend/nginx.conf`) **strippt das `/api`-Prefix** — der Router selbst hat
  bewusst keins. Das ist exakt das, was der Vite-Dev-Proxy per `rewrite` tut.
- Frontend wird zweistufig gebaut: Node nur in der Build-Stufe (Heap gedeckelt),
  zur Laufzeit läuft nur nginx. Auf 1 GB RAM braucht es **echten Disk-Swap**
  (zram allein genügt nicht — das ist nur komprimiertes RAM).
- **Continuous Deployment per Polling, nicht per Webhook:** Der Pi hängt hinter
  CGNAT, ein externer Forgejo kann ihn nicht erreichen. `deploy/autodeploy.sh`
  (systemd-Timer, alle 2 min) prüft `origin/main` und baut bei Änderung neu —
  nur ausgehende Verbindungen, kein offener Port, kein Dritt-Relay.
  Logs: `journalctl -u saddlequest-deploy -f --no-pager`
- Migrationen: aktuell `create_all` + `_ensure_new_columns` (db/session.py).
  **Alembic ist der nächste geplante Schritt**, bevor sich echte Daten ansammeln.

## Konventionen

- Tunebare Modell-Konstanten (Crr, CdA, ρ, g, …) liegen zentral in
  `src/saddlequest/core/constants.py` — klar benannt, mit Quelle/Begründung
  als Kommentar. Es sind fundierte Startwerte, keine Endwahrheiten (PROJECT.md §8/§21).
- Alles im Kern rein funktional und mit pytest-Unit-Tests abgedeckt.
- Commits nach jedem abgeschlossenen Schritt, aussagekräftige Messages.
