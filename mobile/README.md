# Saddlequest — Android-App (Capacitor)

Native Android-Hülle um das bestehende Web-Frontend. Zweck (§ Chat 22.08.2026):

1. **Aufzeichnen bei gesperrtem Handy / im Hintergrund** — der mobile Browser
   drosselt GPS im Hintergrund; eine native App mit Vordergrund-Dienst nicht.
2. **Bessere GPS-Genauigkeit** — kontinuierliches, ungedrosseltes GNSS.
3. **Self-Update aus GitHub** — In-App-Updater prüft GitHub-Releases und bietet
   die neue APK zum Installieren an.

Bewusst **getrennt** von `frontend/` (eigene `package.json`), damit der Pi-Build
(`frontend/Dockerfile`) unberührt bleibt.

## Wie es zusammenhängt

- Das Web-Frontend wird ganz normal gebaut (`frontend/dist`), **aber** mit
  `VITE_API_BASE` = öffentliche HTTPS-URL (`https://saddlequest.de/api`), weil die
  App keinen eigenen Server hat.
- Der Build kopiert `frontend/dist` → `mobile/www`; Capacitor bündelt das in die App.
- Die APK entsteht in **GitHub Actions** (`.github/workflows/android-apk.yml`) —
  dort ist das Android-SDK vorhanden (lokal/auf dem Pi nicht).

### Same-origin: die App lädt von der Domain (`server.url`)

Wichtig fürs Login: Die App lädt ihr Frontend **live von https://saddlequest.de**
(Cloudflare Tunnel → Pi, `deploy/CLOUDFLARE-TUNNEL.md`) — nicht aus den
gebündelten Assets. Der CI setzt dazu `server.url` in `capacitor.config.json` auf
den **API-Origin ohne `/api`** (abgeleitet aus `VITE_API_BASE`).

Warum: Ohne das läuft der WebView unter `https://localhost`, die API aber unter der
Domain → **cross-origin**. Das Backend schickt bewusst keine CORS-Header, und das
`httponly`-Session-Cookie ist same-origin — der Login-`fetch` scheiterte („Failed to
fetch"). Mit `server.url` ist der WebView-Origin = Domain = API-Origin →
**same-origin**: kein CORS, das Cookie kommt an, das Sicherheitsmodell (§ single-origin)
bleibt unangetastet. Nebeneffekt: Frontend-Änderungen erreichen die App sofort über
den Pi-Deploy; eine **neue APK** braucht es nur für **native** Änderungen (Plugins,
Berechtigungen, Version) — genau die trägt der In-App-Updater.

Die gebündelten `www`-Assets sind dadurch nur noch Beiwerk (Capacitor braucht ein
`webDir`), im Betrieb wird das Pi-Frontend geladen. Der Updater vergleicht deshalb
nicht die gebündelte `VITE_APP_VERSION`, sondern die **native** APK-Version
(`@capacitor/app`, `versionName`).

## Einmalig einrichten

Repo → **Settings → Secrets and variables → Actions**.

**1. Variable** `VITE_API_BASE` (Reiter *Variables*) — **optional**. Leer bzw.
nicht gesetzt nimmt der Workflow die Produktions-URL:

```
https://saddlequest.de/api
```

Der Workflow prüft den Wert vor dem Build und **bricht ab**, wenn er nicht
öffentliches HTTPS ist: kein `http://`, keine IP (Pi/LAN/Tailscale), kein
`*.ts.net`, kein `localhost`, kein expliziter Port (`:8090`, `:8080`, …), und der
Pfad muss auf `/api` enden (`api.saddlequest.de` liefert kein Frontend und taugt
darum nicht als `server.url`). Kamera/Standort/Kompass verlangen ohnehin HTTPS.

**Kein Cleartext:** `scripts/patch-android.sh` setzt im Manifest
`android:usesCleartextTraffic="false"` und eine Network Security Config
(`res/xml/network_security_config.xml`, `cleartextTrafficPermitted="false"`,
nur System-CAs); `server.cleartext` ist `false`. Nur für lokale Experimente gegen
`http://` (z. B. Live-Reload): `SQ_ALLOW_CLEARTEXT=1 ./scripts/patch-android.sh`.

**2. Keystore-Secrets** (Reiter *Secrets*) — nur damit entsteht eine **signierte**
Release-APK, und nur eine solche lässt sich per Selbst-Update drüber-installieren
(Android verlangt bei Updates denselben Signatur-Schlüssel). Fehlen die Secrets,
fällt der Build auf eine Debug-APK zurück (installierbar, aber ohne Auto-Update):

| Secret | Inhalt |
| --- | --- |
| `ANDROID_KEYSTORE_BASE64` | Release-Keystore als base64 (eine Zeile) |
| `ANDROID_KEYSTORE_PASSWORD` | Store-/Key-Passwort (PKCS12: identisch) |
| `ANDROID_KEY_ALIAS` | Alias im Keystore (hier: `saddlequest`) |

Der Keystore ist ein fester, langlebiger Schlüssel (25 Jahre gültig) — **einmal
erzeugt, nie wechseln**, sonst gilt jede neue APK als „andere App". Sicher
verwahren (Passwort-Manager); geht er verloren, kann kein Update mehr über eine
bereits installierte App gespielt werden.

## APK bauen & installieren

- **Bauen:** Actions → „Android APK" → *Run workflow* (oder einen Tag `vX.Y.Z`
  pushen). Ergebnis: Artefakt `saddlequest-debug-apk` (und bei Tag zusätzlich am
  Release).
- **Installieren:** APK aufs Android-Handy laden, „Installieren aus unbekannten
  Quellen" für den Browser/Dateimanager erlauben, öffnen.

## Bau-Reihenfolge (Stufen)

- **Stufe 1 (jetzt):** Fundament — Web-App in der Hülle, CI baut eine Debug-APK,
  API-Basis konfigurierbar. Ziel: APK installiert und lädt, spricht den Pi an.
- **Stufe 2 (umgesetzt):** Hintergrund-Ortung —
  `@capacitor-community/background-geolocation` (Vordergrund-Dienst +
  Benachrichtigung). Die Berechtigungen (`ACCESS_FINE/COARSE/BACKGROUND_LOCATION`,
  `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_LOCATION`) setzt `scripts/patch-android.sh`
  nach `cap add android` ins generierte Manifest ein. Die GPS-Quelle ist in
  `frontend/src/lib/geo.ts` gekapselt: nativ das Plugin (ortet auch bei gesperrtem
  Schirm weiter), im Web unverändert `navigator.geolocation`. Der Recorder-Hook
  kennt nur diese Schnittstelle.
- **Stufe 3 (umgesetzt):** In-App-Updater — beim Start fragt die App den **Pi**
  (`GET /api/me/app/update?current=<Version>`), nicht direkt GitHub. Das Repo ist
  privat, ein Token gehört nie in die APK; darum holt der Pi Release-Info + APK
  server-seitig mit `SADDLEQUEST_GITHUB_TOKEN` (read-only, Contents:Read auf dieses
  Repo). Gibt es eine höhere `v*`-Release-Version mit APK, zeigt die App ein Band
  „Neue Version … · Installieren". Der Download läuft über den Pi
  (`/api/app/download?t=<kurzlebiger Token>`) und wird im System-Browser geöffnet,
  der die APK lädt und installiert (einmalig „Unbekannte Apps installieren"
  erlauben). Ist der Token leer, ist der Updater aus.
  - **Release ausrollen:** einen Tag `vX.Y.Z` pushen → der Workflow baut die
    signierte APK und hängt sie ans GitHub-Release. Der `versionName` (= Vergleich
    im Updater) kommt aus dem Tag, der **`versionCode` aus `github.run_number`**
    (monoton — sonst ließe sich das Update nicht drüber-installieren). Der Updater
    liest die installierte Version via `@capacitor/app` und vergleicht sie mit dem
    Release.
  - **Pi einrichten:** in der `.env` `SADDLEQUEST_GITHUB_TOKEN=<PAT>` setzen
    (siehe `docker-compose.yml`), Stack neu hochziehen.
  - **Release-Upload-Recht:** der Workflow trägt `permissions: contents: write`,
    damit der `GITHUB_TOKEN` die APK ans Release hängen darf.
- **Signierung:** vorerst Debug (installierbar zum Testen). Für stabile Updates
  ein Release-Keystore als Actions-Secret (sonst gilt jede neu signierte APK als
  „andere App" und lässt sich nicht drüber-installieren).

## Automatische Fahrterkennung und Widgets (wie die iOS-App)

Native Teile liegen unter `native/android/` und werden von `scripts/patch-android.sh`
ins frisch erzeugte Projekt kopiert (samt `MainActivity.java`, Manifest-Einträgen und
`play-services-location` in `app/build.gradle`).

- **Erkennen:** Aktivitätserkennung der Play-Dienste (`ON_BICYCLE`) meldet sich auch
  bei geschlossener App → `RideTransitionReceiver` startet den Vordergrund-Dienst
  `RideRecorderService` (GPS, Mitteilung „Fahrt wird aufgezeichnet“).
- **Stillstand:** nach 5 min Mitteilung „Du stehst seit 5 Minuten“ (Pausieren /
  Fahrt beenden), ohne Antwort Ende nach 30 min. Pause: sparsame Ortung, weiter ab
  150 m vom Pausenort oder bei Radfahr-Signal, Ende nach 2 h Pause. 3 min Auto/Zug
  = Ende. Bewegung zählt nur bei sauberem Tempo (Genauigkeit ≤ 25 m, Tempo-
  Genauigkeit ≤ 1,5 m/s). Stille Dauer-Mitteilung mit „Fahrt beenden“.
- **Grenzen** in `ride/AutoRide.java` (gleich wie `ios/…/RideLog.swift`, immer
  beide drehen): mind. 5 min Fahrzeit in Bewegung, 1 km, Ø 8–40 km/h. Zu kurz →
  Hinweis „Fahrt zu kurz“.
- **Zwischenspeicher:** alle 15 s `open-ride.json`; nach Beenden der App geht die
  Fahrt beim nächsten Öffnen weiter oder wird abgeschlossen.
- **Fragen:** Mitteilung „Fahrt erkannt“ mit Speichern / Radcomputer lief mit /
  Verwerfen, beim Öffnen der App derselbe Dialog. Upload als GPX an
  `POST /api/me/rides` mit dem Login-Cookie des WebViews.
- Läuft gerade eine Aufnahme von Hand (Ortungs-Plugin im Vordergrund), zeichnet die
  Erkennung nicht zusätzlich auf.
- **Einschalten:** Beim ersten Öffnen fragt die App; danach „Körperliche
  Aktivitäten“, Mitteilungen, Standort und „Immer zulassen“. Ausschalten: eine der
  Berechtigungen in den Android-Einstellungen entziehen.
- **Puls/Leistung:** beim Upload aus Health Connect (`ride/HealthData.java`, wie
  Apple Health auf iOS) als `gpxtpx:hr` / `power` ins GPX; Puls nur bei ≥ 50 %
  Abdeckung (±15 s), Leistung ±5 s. Die App fragt einmal nach dem Lesezugriff.
- Ohne Google-Play-Dienste (z. B. Huawei) gibt es keine Erkennung.
- **Widgets:** dunkles Grau/Schwarz mit Neon-Lila `#b16bff` wie im Spiel, rundes
  Porträt der eigenen Figur mit Lila-Ring.

## Lokal entwickeln (optional, Rechner mit Android-SDK)

```sh
cd frontend && VITE_API_BASE=https://saddlequest.de/api npm run build
cd ../mobile && rm -rf www && cp -r ../frontend/dist www
npm install && npx cap add android && npx cap sync android
./scripts/patch-android.sh
npx cap open android      # Android Studio
```

Für ein **lauffähiges natives Login** muss lokal auch `server.url` gesetzt sein
(sonst localhost → cross-origin, „Failed to fetch"). Der CI macht das automatisch;
lokal von Hand in `mobile/capacitor.config.json` unter `server` ergänzen:
`"url": "https://saddlequest.de"` (die Domain **ohne** `/api`) — nicht einchecken.
