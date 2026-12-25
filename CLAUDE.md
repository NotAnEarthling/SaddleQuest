# Saddlequest — Hinweise für Claude Code

**Maßgebliche Referenz: [PROJECT.md](PROJECT.md)** — die Design-Bibel des Projekts.
Bei jeder Unsicherheit über *Was* und *Warum* gilt PROJECT.md; insbesondere die
eisernen Design-Prinzipien in §3 (nicht verhandelbar). Vor größeren Arbeiten die
relevanten Abschnitte lesen: §8 (Effort-Scoring/Physik), §17 (Architektur),
§19 (Bau-Reihenfolge).

## Kommunikation

- **Zeitangaben immer in deutscher Zeit** (Zeitzone `Europe/Berlin`, also CET/CEST)
  angeben — z. B. bei Session-Limits oder Deploy-Zeiten. Nicht UTC, nicht die
  Server-Zeit ungefragt durchreichen.

## Architektur-Grundsatz

Der Domänen-Kern (`src/saddlequest/core/`) ist ein **reines Python-Modul**:
Fahrt rein → Zahlen raus. Er darf **nichts** von FastAPI, Datenbanken oder UI
wissen und muss der bestgetestete Teil des Codes sein (das ist der Moat).

## Umgebung & Befehle

- Entwicklung in **WSL2 (Ubuntu)**; Projektpfad dort: `/mnt/c/Users/enils/Desktop/Fahrrad RPG`
- Virtuelle Umgebung: `.venv/`, verwaltet von **uv** (liegt in `~/.local/bin`).
  Hinweis: uv-venvs enthalten kein pip.
- Installation: `uv sync --extra dev --python 3.14` — installiert **exakt** die
  Versionen aus `uv.lock` (legt `.venv/` bei Bedarf an).
- **Abhängigkeiten sind gelockt (`uv.lock`):** Dockerfile und CI installieren nur
  daraus, nie „das Neueste". Neue/geänderte Abhängigkeit: in `pyproject.toml`
  eintragen, `uv lock`, **beide** Dateien committen (die CI bricht sonst mit
  `uv sync --locked` ab). Gezielt aktualisieren: `uv lock --upgrade-package <name>`,
  danach Tests. uv-Version überall gleich halten (Dockerfile + `ci.yml`).
- Tests: `.venv/bin/python -m pytest`
- Linter: `.venv/bin/ruff check` (Regeln in `pyproject.toml`, läuft in der CI vor
  den Tests; `--fix` repariert das Automatische). Rot im Linter = kein Deploy.
  Frontend analog: `cd frontend && npm run lint` (ESLint, `frontend/eslint.config.js`).
- API-Server (Dev): `.venv/bin/uvicorn --factory saddlequest.api:create_app --reload`
- Frontend (Dev, unter **Windows**, nicht WSL — Node läuft dort nativ, **mind. 22.12**
  wegen vitest 5 und Vite 8; Dockerfile und CI nutzen Node 26 LTS):
  `cd frontend && npm install && npm run dev` → http://localhost:5173
  (Vite-Proxy leitet /api an die FastAPI in WSL weiter; beide Server parallel starten)
- Datenbank: `SADDLEQUEST_DATABASE_URL` (Default: SQLite `./saddlequest.db`).
  **Das Schema gehört Alembic** — `make_engine()` verbindet nur noch, es legt
  nichts mehr an. Vor dem ersten Serverstart auf einer frischen DB einmal
  `.venv/bin/python -m saddlequest.db.migrate` (idempotent, danach No-Op).
  **Nur SQLite** — Dev, Tests und Produktion. Postgres wurde am 11.11.2026
  bewusst entfernt (genügt für die Nutzerzahlen, eine Datei ist trivial zu
  sichern, spart RAM auf dem Pi). Der Geo-Join Track↔OSM ist in
  core/surfaces.py in reinem Python gelöst (kein PostGIS nötig).

## Deployment (Raspberry Pi, ARM64)

Produktiv läuft alles in Docker auf einem Raspberry Pi 3 B+ (1 GB RAM).
**Öffentlich: https://saddlequest.de** — Cloudflare Tunnel (`cloudflared` auf dem
Pi-Host) → `http://localhost:8090`, die GitHub-gespeiste Instanz
(`docker-compose.dev.yml`). Kein Router-Port offen; alle Host-Ports nur auf
`127.0.0.1` (Web 8090, BRouter 17777), das Backend hat gar keinen. Es gibt
**nur diese eine Instanz** (die frühere Stable-Instanz mit Postgres auf :8080
ist seit 11.11.2026 entfernt). **Tailscale nur noch für SSH/Administration** (lokal ansehen per
`ssh -L 8090:localhost:8090 pi@Saddlequest-PI`). Details: `deploy/CLOUDFLARE-TUNNEL.md`.

- Stack: `COMPOSE_PROJECT_NAME=saddlequest-dev docker compose -f docker-compose.dev.yml up -d --build`
  (Services: `migrate`, `backend`, `web`; DB = SQLite-Datei im Volume `dbdata`)
- **Single-Origin, kein CORS:** `web` (nginx) liefert das gebaute Frontend *und*
  proxyt `/api/*` ans Backend. Der Slash am Ende von `proxy_pass`
  (`frontend/nginx.conf`) **strippt das `/api`-Prefix** — der Router selbst hat
  bewusst keins. Das ist exakt das, was der Vite-Dev-Proxy per `rewrite` tut.
  `api.saddlequest.de` ist nur ein Alias-`server` auf dieselbe API (ohne Präfix);
  Website und App bleiben same-origin auf `saddlequest.de/api`.
- **Login-Cookie `Secure`** per `SADDLEQUEST_COOKIE_SECURE` (Dev-Compose: `true`,
  Tests/lokal: aus). **Android-APK:** CI-Default `https://saddlequest.de/api`; ein
  Prüfschritt lehnt http, IPs, `*.ts.net`, localhost und Ports ab; Cleartext ist im
  Manifest verboten (`mobile/scripts/patch-android.sh`).
- Frontend wird zweistufig gebaut: Node nur in der Build-Stufe (Heap gedeckelt),
  zur Laufzeit läuft nur nginx. Auf 1 GB RAM braucht es **echten Disk-Swap**
  (zram allein genügt nicht — das ist nur komprimiertes RAM).
- **Continuous Deployment per Polling, nicht per Webhook:** Der Pi hängt hinter
  CGNAT, ein externer Dienst kann ihn nicht erreichen. `deploy/autodeploy.sh`
  (systemd-Timer, alle 2 min) prüft `origin/deploy-ready` und baut bei Änderung neu —
  nur ausgehende Verbindungen, kein offener Port, kein Dritt-Relay.
  `deploy-ready` setzt die CI (Job `freigabe` in `.github/workflows/ci.yml`)
  erst, wenn pytest, vitest und der Frontend-Build für den main-Commit grün
  sind. Ein Merge geht also erst nach grüner CI live (~3–5 min nach dem Merge).
  Logs: `journalctl -u saddlequest-dev-deploy -f --no-pager`
- **Migrationen (Alembic):** Der One-Shot-Service `migrate` fährt beim Deploy
  `python -m saddlequest.db.migrate` gegen die SQLite-Datei, und
  `backend` startet erst, wenn er *erfolgreich durch* ist
  (`service_completed_successfully`). Schlägt eine Migration fehl, läuft die
  App gar nicht erst an — sichtbar in `docker compose ps`.
  Migrationen liegen **im Paket** (`src/saddlequest/db/migrations/`), weil der
  Dockerfile nur `pyproject.toml` und `src/` kopiert; die `alembic.ini` im Root
  ist reines Dev-Werkzeug fürs Autogenerate und bewusst nicht im Image.

## Konventionen

- **API-Routen** liegen nach Bereichen in `src/saddlequest/api/routes/` (auth, account,
  rides, explore, progress, community, …; Übersicht im `__init__.py`). Neue Route ins
  passende Modul. Tests, die per `monkeypatch` etwas ersetzen, müssen das Modul treffen,
  das den Namen benutzt (z. B. `routes.mails.send_mail`).
- **Anwendungslogik** (zwischen Routen und Kern) liegt in `src/saddlequest/api/services/`,
  ebenfalls nach Bereichen (rides, quests, campaigns, friends, …). Das `__init__.py`
  re-exportiert alles, Routen rufen weiter `services.<name>`; neue Funktionen dort
  ergänzen. Alle Netz-Adapter laufen über `services/extern.py` — Tests patchen
  `services.extern.fetch_*` (bzw. `services.pois.pois_in_bbox`).
- Tunebare Modell-Konstanten (Crr, CdA, ρ, g, …) liegen zentral in
  `src/saddlequest/core/constants.py` — klar benannt, mit Quelle/Begründung
  als Kommentar. Es sind fundierte Startwerte, keine Endwahrheiten (PROJECT.md §8/§21).
- Alles im Kern rein funktional und mit pytest-Unit-Tests abgedeckt.
- **Schema-Änderung = Modell + Revision, nie nur eins von beiden.** Nach einer
  Änderung an `db/models.py`:
  `.venv/bin/alembic revision --autogenerate -m "…"`, die erzeugte Datei lesen
  (Autogenerate erkennt Renames nicht — es sieht drop+add und würde Daten
  wegwerfen), dann `.venv/bin/python -m saddlequest.db.migrate`.
  `tests/test_migrations.py` diffed die migrierte DB gegen `Base.metadata` und
  schlägt fehl, sobald beides auseinanderläuft. Für ALTER-Operationen
  `op.batch_alter_table` benutzen
  (`render_as_batch=True` steht in `env.py`), SQLite kennt kein ALTER COLUMN.
- **Rechtstexte mitziehen:** Impressum, Datenschutzerklärung und Nutzungs-
  bedingungen liegen in `frontend/src/legal/` (nur Deutsch, maßgeblich). Wer
  einen neuen externen Dienst einbaut oder neue personenbezogene Daten erhebt,
  passt `Datenschutz.tsx` an. Bei einer *wesentlichen* Änderung die Fassung in
  `frontend/src/legal/meta.ts` **und** `src/saddlequest/legal.py` hochzählen —
  dann stimmen alle Nutzer einmal neu zu (`User.consent_required`).
- Commits nach jedem abgeschlossenen Schritt, aussagekräftige Messages.
