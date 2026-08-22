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
  `VITE_API_BASE` = absolute Pi-URL, weil die App keinen eigenen Server hat.
- Der Build kopiert `frontend/dist` → `mobile/www`; Capacitor bündelt das in die App.
- Die APK entsteht in **GitHub Actions** (`.github/workflows/android-apk.yml`) —
  dort ist das Android-SDK vorhanden (lokal/auf dem Pi nicht).

## Einmalig einrichten

Repo → **Settings → Secrets and variables → Actions → Variables** → neue Variable
`VITE_API_BASE`, z. B.:

```
https://saddlequest-pi.tailXXXX.ts.net/api
```

(Die App muss den Pi über HTTPS erreichen — die Tailscale-`serve`-URL mit
Zertifikat, nicht der nackte :8080/:8090-Port. Kamera/Standort/Kompass verlangen
ohnehin HTTPS.)

## APK bauen & installieren

- **Bauen:** Actions → „Android APK" → *Run workflow* (oder einen Tag `vX.Y.Z`
  pushen). Ergebnis: Artefakt `saddlequest-debug-apk` (und bei Tag zusätzlich am
  Release).
- **Installieren:** APK aufs Android-Handy laden, „Installieren aus unbekannten
  Quellen" für den Browser/Dateimanager erlauben, öffnen.

## Bau-Reihenfolge (Stufen)

- **Stufe 1 (jetzt):** Fundament — Web-App in der Hülle, CI baut eine Debug-APK,
  API-Basis konfigurierbar. Ziel: APK installiert und lädt, spricht den Pi an.
- **Stufe 2:** Hintergrund-Ortung — `@capacitor-community/background-geolocation`
  (Vordergrund-Dienst + Benachrichtigung), Android-Berechtigungen
  (`ACCESS_FINE_LOCATION`, `ACCESS_BACKGROUND_LOCATION`, `FOREGROUND_SERVICE`).
  Der Recorder-Hook nutzt dann das Plugin statt `navigator.geolocation`, wenn er
  nativ läuft (Capacitor-Plattform-Erkennung).
- **Stufe 3:** In-App-Updater — beim Start GitHub-Releases-API prüfen, neuere
  Version → APK laden und Installations-Intent auslösen (Berechtigung
  „Unbekannte Apps installieren").
- **Signierung:** vorerst Debug (installierbar zum Testen). Für stabile Updates
  ein Release-Keystore als Actions-Secret (sonst gilt jede neu signierte APK als
  „andere App" und lässt sich nicht drüber-installieren).

## Lokal entwickeln (optional, Rechner mit Android-SDK)

```sh
cd frontend && VITE_API_BASE=https://…/api npm run build
cd ../mobile && rm -rf www && cp -r ../frontend/dist www
npm install && npx cap add android && npx cap sync android
npx cap open android      # Android Studio
```
