# Pflicht-Verifizierung neuer Konten: automatische Aufräumung (§17)

Seit dem 08.10.2026 muss ein **neues** Konto seine E-Mail bestätigen, um die
App nutzen zu können (`api/routes/common.py get_current_user` sperrt alles außer
`/auth/me`, `/auth/logout`, `/auth/resend-verification`, `/me/email` mit
403 `email_verification_required`, solange `email_verified_at` leer ist).
**Bestandskonten sind davon ausgenommen** — eine Migration (`6fe467fb2d5b`)
hat sie beim Rollout rückwirkend als bestätigt markiert ("Alte haben Glück").

Bleibt ein neues Konto länger als `db/cleanup.VERIFY_GRACE_DAYS` (7 Tage)
unbestätigt, löscht `deploy/cleanup-unverified.sh` es automatisch — samt aller
Fahrten (dieselbe Lösch-Garantie wie bei der Selbstlöschung, `db/purge.py`).

Im selben Lauf löscht `db/cleanup.purge_expired_tokens` abgelaufene
Login-Sitzungen sowie abgelaufene Bestätigungs- und Passwort-Reset-Links.
Noch gültige Sitzungen bleiben unberührt, niemand wird abgemeldet. Damit hält
die App die Speicherdauern ein, die die Datenschutzerklärung (Abschnitt 12) nennt.

## Einrichten (auf dem Pi)

```bash
sudo cp ~/Saddlequest-dev/deploy/saddlequest-dev-cleanup.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now saddlequest-dev-cleanup.timer
```

Prüfen / sofort testen:

```bash
systemctl list-timers saddlequest-dev-cleanup      # nächster Lauf
sudo systemctl start saddlequest-dev-cleanup       # jetzt einmal ausführen
journalctl -u saddlequest-dev-cleanup -n 30 --no-pager
```

Default: nächtlich 04:15 (nach dem DB-Backup um 03:30). Ohne eingerichteten
Timer passiert einfach nichts — unbestätigte Konten bleiben dann unbegrenzt
liegen (gesperrt, aber nicht gelöscht); kein Datenverlust-Risiko beim Einrichten.

## Manuell prüfen/ausführen

```bash
cd ~/Saddlequest-dev
export COMPOSE_FILE=docker-compose.dev.yml COMPOSE_PROJECT_NAME=saddlequest-dev
docker compose exec backend python -m saddlequest.db.cleanup
```

Gibt die Anzahl gelöschter Konten aus. Mehrfaches Ausführen ist ungefährlich
(idempotent — ein einmal gelöschtes Konto kann nicht noch einmal gelöscht werden).
