# Merkliste — Ideen & offene Punkte

Gesammelte Ideen für Saddlequest, thematisch sortiert. Alles hält sich an die
eisernen Prinzipien (PROJECT.md §3: nichts behaupten, alles aus echten Fahrten).
Reihenfolge = grobe Priorität, nicht in Stein gemeißelt.

## 1. Global-Reach zu Ende denken (baut auf i18n auf)
- [x] **Einheiten metrisch/imperial** — Meilen/Fuß/°F für US/UK-Nutzer; `units`-Kontext + Formatierer, Auto-Erkennung aus der Region, Umschalter in den Einstellungen. Zahlen jetzt zusätzlich locale-korrekt (Intl statt fixem Komma). _(erledigt; Gewichtseingabe in lb ist ein möglicher Nachzügler)_
- [ ] **Mehr Sprachen** — Infrastruktur trägt jede weitere Sprache fast gratis (eine Datei + zwei Zeilen): z. B. Portugiesisch, Italienisch, Polnisch, Japanisch.

## 2. Bindung & Wiederkehr (Gamification)
- [x] **Monats-Rückblick** (statt wöchentlich — passt zum 2–3-Fahrten-Rhythmus) — „Wrapped"-Story vom Dashboard aus wählbar: Kern-Kennzahlen, Stufen-Aufstieg, neue POIs, abgeschlossene Kampagnen, bester Moment, Vergleich zum Vormonat. Bild-Export (1080×1920) für Insta-Storys via Web-Share. Jede Zahl aus echten Fahrten (§3). _(erledigt)_
- [ ] **Push-Benachrichtigungen** (Web Push) — „Dein bester Fahrtag ist morgen", Quest-Erinnerung, Wochenrückblick. Größter Retention-Hebel.
- [ ] **Persönliche Rekorde / Segmente** — beste 5/20-Min-Watt, längste Fahrt, meiste Höhenmeter als „Bestenliste gegen dich selbst" (Anti-KOM-Philosophie, §6). Keine Fremdvergleiche.
- [ ] **Trophäen-Schrank / Kosmetik** — verdiente Kampagnen-Titel, Trikot-Farben, Bike-Skins am Spiegel-Helden ausstellen.

## 3. Reibung raus (Wachstum)
- [ ] **Auto-Import** — Strava-/Apple-Health-/Google-Fit-Sync statt manuellem GPX-Upload. Höchste Hürde entfernen.
- [ ] **PWA-Installation** — installierbar mit App-Icon, Splash, Offline-Schale; In-Browser-Aufzeichnung fühlt sich „nativ" an.
- [ ] **HR-Integration** — Brustgurt/Apple-Health hebt das Watt-Modell von ±15–20 % Schätzung auf ~±8 %.

## 4. Reif für die Öffentlichkeit (vor globalem Launch)
- [ ] **E-Mail-Versand scharfschalten** — Passwort-Reset ist noch ein Stub, Willkommens-Mail fehlt.
- [ ] **Impressum/Datenschutz vervollständigen** — `[offen]`-Felder raus (Pflicht in DE), plus Datenexport (DSGVO-Portabilität).
- [ ] **Rate-Limiting** auf Auth-Endpoints (Brute-Force-Schutz).

## 5. Betriebssicherheit
- [x] **`/api/version`-Endpunkt** — Git-Commit + Build-Zeit, ins Image gebrannt (Build-Args, autodeploy.sh). Öffentlich, ohne Anmeldung; zusätzlich sichtbar in den Einstellungen. Ohne Build-Metadaten ehrlich „unknown" (§3). _(erledigt)_
- [x] **DB-Backups** — nächtliches Backup der Dev-Instanz (SQLite-DB + Trophäen-Fotos) rein über Docker, konsistent per SQLite-Online-Backup-API, mit Rotation. `deploy/backup.sh` + systemd-Timer; `BACKUP_DIR` zeigt später mit einer Zeile auf den USB-Stick/Tailnet. Restore + Stick-Einrichtung in `deploy/DB-BACKUP.md`. _(erledigt — systemd-Timer muss einmalig auf dem Pi installiert werden)_
- [x] **CI** — GitHub Actions (`.github/workflows/ci.yml`) bei jedem Push und PR: Backend `pytest` (SQLite, inkl. Migrations-Diff) + Frontend `tsc --noEmit && vite build`. Läuft auf GitHubs Runnern, rührt den Pi nicht an. _(erledigt)_
- [x] **Import-Plausibilitäts-Riegel** — Upload wird abgewiesen, wenn der Brutto-Schnitt > 65 km/h ist (kaputte/fehlskalierte Datei oder Fahrzeug-Track). Konstante `MAX_PLAUSIBLE_AVG_SPEED_MPS`, übersetzte Fehlermeldung. _(erledigt)_

## 6. Interne Verwaltung (`/door`)
Betreiber-Werkzeug hinter der Admin-Allowlist (`SADDLEQUEST_ADMIN_EMAILS`, siehe `saddlequest.admin`). Bewusst nicht unter `/admin`, Nicht-Admins bekommen 404.
- [x] **Nutzerliste + Passwort-Reset** — sparsame Liste (kein Hash/Geheimnis), Einweg-Passwort einmalig, wirft alle Sitzungen des Nutzers raus. _(erledigt)_
- [x] **Konto löschen** — fremdes Konto samt Fahrten/Sitzungen; eigenes Konto gesperrt. _(erledigt)_
- [x] **Gold vergeben** — weiche Ausdrucks-Währung (§11), addiert, nie < 0; nie ein Spielvorteil. _(erledigt)_
- [ ] **Sperren / Bannen** — Login blockieren (temporär oder dauerhaft), mit Grund; gesperrte Sitzungen fliegen sofort raus. Braucht ein `blocked`/`banned`-Feld am Nutzer + Prüfung im Login/`get_current_user`.
- [ ] **Audit-/Aktivitäts-Log** — wer (Admin) hat wann was getan (Reset/Löschen/Gold/Bann). Eigene Tabelle; im `/door` einsehbar. Wichtig, sobald mehr als eine Person Admin ist.
- [ ] **Nutzer bearbeiten** — E-Mail/Name korrigieren, E-Mail als verifiziert markieren (wenn der SMTP-Versand steht, §17).
