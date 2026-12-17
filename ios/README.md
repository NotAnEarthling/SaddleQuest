# SaddleQuest für iOS (erster Versuch, mit xtool)

Eine kleine iOS-App, die https://saddlequest.de anzeigt (wie die Android-App), plus
zwei Home-Bildschirm-Widgets:

- **SaddleQuest: Figur** (klein/mittel): Porträt deiner 3D-Figur, Level, XP-Balken,
  Form und Mana
- **SaddleQuest: Quests** (mittel/groß): Tages-Quest, Wochen-Quest, auf groß auch
  Erkundung und Kampagne

Legst du beide übereinander (Smart Stack), wischst du zwischen „Seite 1" und
„Seite 2". Gebaut wird **ohne Mac und kostenlos** mit
[xtool](https://github.com/xtool-org/xtool) unter WSL und einer normalen Apple-ID.

## Wie der Login ins Widget kommt

Du meldest dich in der App ganz normal an, **mit Haken bei „Angemeldet bleiben"**.
Der Server setzt dabei das httponly-Cookie `sq_session`. JavaScript kommt da nicht
heran, die App selbst schon: Sie legt den Wert in einer gemeinsamen
Schlüsselbund-Gruppe von App und Widget ab. Das Widget ruft damit alle 30 Minuten die vorhandenen
Endpunkte `/api/auth/me`, `/api/me/status` und `/api/me/quests/today` auf, dazu
das Porträt `/api/me/widget/portrait.png`. Das rendert die Web-App aus deiner
3D-Figur (kommt mit PR #178); solange es keins gibt, zeigt das Widget ein Rad-Symbol.

- Am Server ändert sich dafür **nichts**.
- Ohne „Angemeldet bleiben" hält der Login nur 12 Stunden (die App sagt es dir).
  Mit Haken 30 Tage. Danach einmal die App öffnen und neu anmelden.
- Abmelden in der App löscht den Login auch aus dem Widget.
- Antwortet der Pi gerade nicht, zeigt das Widget den letzten Stand mit 📶-Strich
  und Uhrzeit.

## Grenzen der kostenlosen Apple-ID

- Die App läuft **7 Tage**, dann musst du sie neu aufspielen (Schritt 6 wiederholen).
- Höchstens 3 eigene Apps gleichzeitig, und App + Widget belegen **2 App-IDs**
  pro Woche (von 10).
- Nur auf deinen eigenen Geräten, kein TestFlight, kein App Store.

---

## Anleitung (Windows-PC mit WSL)

Einmalig dauert das rund eine Stunde, das meiste davon Downloads. Du brauchst
etwa **25 GB freien Platz** (Xcode wird entpackt) und ein **USB-Kabel** fürs iPhone.

### 1. Xcode herunterladen (Windows, im Browser)

xtool braucht die iOS-Bibliotheken aus Xcode. Öffne am PC
<https://developer.apple.com/download/all/?q=Xcode>, melde dich mit deiner
Apple-ID an und lade **Xcode 27.1** herunter (eine `.xip`-Datei, mehrere GB).
Sie landet normalerweise in `C:\Users\<du>\Downloads`.

### 2. USB-Durchreichung einrichten (Windows, PowerShell als Administrator)

WSL sieht USB-Geräte nicht von selbst. Dafür gibt es `usbipd`:

```powershell
winget install --exact dorssel.usbipd-win
```

Danach das iPhone per Kabel anschließen, entsperren und **„Diesem Computer
vertrauen"** bestätigen. Dann:

```powershell
usbipd list
```

Such die Zeile mit **Apple Mobile Device** und merk dir die BUSID vorne (z. B. `2-3`).

```powershell
usbipd bind --busid 2-3
usbipd attach --wsl --busid 2-3
```

`bind` nur einmal; `attach` jedes Mal, wenn du das iPhone neu einsteckst.

### 3. Werkzeuge in WSL installieren (Ubuntu-Terminal)

```bash
sudo apt update
sudo apt install -y usbmuxd libimobiledevice-utils libfuse2t64 git curl
```

(Auf älterem Ubuntu heißt das Paket `libfuse2` statt `libfuse2t64`.)

Prüfen, ob WSL das iPhone sieht, es sollte den Gerätenamen zeigen:

```bash
ideviceinfo -k DeviceName
```

Swift installieren (über `swiftly`, das offizielle Installationsprogramm):

```bash
cd ~
curl -O "https://download.swift.org/swiftly/linux/swiftly-$(uname -m).tar.gz"
tar zxf "swiftly-$(uname -m).tar.gz"
./swiftly init --quiet-shell-followup
. "${SWIFTLY_HOME_DIR:-$HOME/.local/share/swiftly}/env.sh"
swift --version
```

`swift --version` sollte **6.4** oder neuer zeigen. Falls `swiftly` nach fehlenden
Paketen fragt, den angezeigten `apt install`-Befehl ausführen.

### 4. xtool 2.0 (Beta) installieren

Wichtig: die **2.0-Beta**, nicht die „latest"-Version 1.x. Erst ab 2.0 klappen das
Signieren von Widgets mit kostenloser Apple-ID.

> **Wichtig, Stand Dezember 2026:** App und Widget teilen den Login über eine
> Schlüsselbund-Gruppe, weil Apple kostenlosen Apple-IDs keine neuen App-Gruppen
> mehr erlaubt. xtool 2.0.0-beta.2 wirft solche Gruppen beim Signieren aber noch
> weg. Bis der Fix ([xtool PR 482](https://github.com/xtool-org/xtool/pull/482))
> in einer Version steckt, baust du xtool einmal selbst, siehe „xtool mit
> Schlüsselbund-Fix" unten.

```bash
curl -fL "https://github.com/xtool-org/xtool/releases/download/2.0.0-beta.2/xtool-$(uname -m).AppImage" -o xtool
chmod +x xtool
sudo mv xtool /usr/local/bin/
xtool --help
```

Meckert es über FUSE, hilft `export APPIMAGE_EXTRACT_AND_RUN=1` vor dem Aufruf.

### 4b. xtool mit Schlüsselbund-Fix (bis PR 482 in einer Version ist)

```bash
git clone https://github.com/xtool-org/xtool ~/xtool-src
cd ~/xtool-src
git fetch origin pull/482/head:pr482 && git checkout pr482
swift build -c release --product xtool
cp "$(swift build -c release --show-bin-path)/xtool" ~/.local/bin/xtool
xtool --version
```

Das dauert beim ersten Mal 15 bis 30 Minuten. Liegt dein xtool woanders (z. B.
`/usr/local/bin`), kopier es dorthin.

### 5. xtool einrichten

```bash
xtool setup
```

- Anmeldeart: **1 (Password)**. Apple-ID, Passwort und den 2FA-Code gibst du
  selbst ein. xtool schickt sie nur an Apple.
- „Path to Xcode.xip": den Pfad aus Schritt 1 in WSL-Schreibweise, z. B.
  `/mnt/c/Users/<du>/Downloads/Xcode_27.1.xip`. Das Entpacken dauert eine Weile.

Prüfen: `swift sdk list` zeigt `darwin`.

### 6. App bauen und aufs iPhone spielen

Am besten ein eigener Klon im WSL-Heimordner (schneller als unter `/mnt/c`, und
dein normaler Projektordner bleibt unberührt):

```bash
git clone https://github.com/NotAnEarthling/SaddleQuest ~/saddlequest-ios
cd ~/saddlequest-ios/ios
xtool dev
```

Später (nach Änderungen oder nach 7 Tagen):

```bash
cd ~/saddlequest-ios && git pull && cd ios && xtool dev
```

Beim **allerersten** Mal auf dem iPhone:

1. **Entwicklermodus** einschalten: Einstellungen → Datenschutz & Sicherheit →
   Entwicklermodus → an, iPhone startet neu. (Der Punkt erscheint erst, nachdem
   xtool einmal versucht hat, die App aufzuspielen.)
2. Der App vertrauen: Einstellungen → Allgemein → VPN & Geräteverwaltung → deine
   Apple-ID → „Vertrauen".
3. `xtool dev` noch einmal laufen lassen.

### 7. Anmelden und Widget hinzufügen

1. SaddleQuest-App öffnen, anmelden **mit „Angemeldet bleiben"**. Unten erscheint
   kurz „Widget verbunden ✓".
2. Home-Bildschirm lange drücken → **+** → „SaddleQuest" → „Figur" (klein oder
   mittel) hinzufügen.
3. Für die zweite Seite: „Quests" (mittel) hinzufügen und auf das Figur-Widget
   ziehen. Dann bilden beide einen Stapel, durch den du wischst.

Dasselbe geht auf dem iPad, wenn es per USB am PC hängt (Schritt 2 mit seiner BUSID).

## Wenn etwas hakt

| Meldung | Was tun |
|---|---|
| `AFCClient.Error.muxError` | USB über iTunes statt usbipd: siehe [xtool-Issue #19](https://github.com/xtool-org/xtool/issues/19#issuecomment-2898986718) |
| `Application Group … is not available` | Alte Code-Version mit App-Gruppe: `git pull`, dann `xtool dev` |
| „Login konnte nicht ans Widget übergeben werden" in der App | Die Schlüsselbund-Gruppe fehlt in der Signatur: xtool ohne den Fix aus Schritt 4b. Den bauen, dann `xtool dev` |
| Widget: „Öffne die SaddleQuest-App und melde dich an." | App öffnen, einmal neu laden (nach unten ziehen) oder ab- und wieder anmelden |
| Fehler beim „strip" | Nicht `xtool dev -c release` benutzen, der Standard (Debug) geht (xtool-Issue #497) |
| App startet nicht mehr | Die 7 Tage sind um: Schritt 6 wiederholen |

## Aufbau

```
ios/
  Package.swift              SwiftPM: App, Widget, gemeinsamer Code
  xtool.yml                  Was ist App, was Erweiterung; Entitlements, Icon
  Support/                   Info.plist + Entitlements (Schlüsselbund-Gruppe), App-Icon
  Sources/SaddleQuest/       App: Web-Ansicht + Login-Übernahme (SessionBridge)
  Sources/SaddleQuestWidget/ Widgets (Figur, Quests)
  Sources/SaddleQuestShared/ Login im Schlüsselbund, API-Abruf
```

Die CI (`.github/workflows/ios.yml`) baut App und Widget bei jeder Änderung unter
`ios/` auf einem macOS-Runner für den Simulator, nur als Kompiliertest.

## Nächste Schritte (noch offen)

- Für alle Nutzer: ein eigener, widerrufbarer App-Schlüssel statt des Cookies und
  eine Verteilung über TestFlight (braucht den bezahlten Apple-Entwickler-Account).
- Aufzeichnen im Hintergrund wie bei Android (native Standort-Erweiterung).
