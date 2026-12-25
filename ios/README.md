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

### 2. iPhone für WSL erreichbar machen (Windows, PowerShell als Administrator)

WSL sieht USB-Geräte nicht von selbst. Die Übertragung per `usbipd` scheitert
mit iPhones an einem bekannten Fehler (`muxError`, „message was too large“).
Deshalb bleibt das iPhone an Windows, und WSL spricht über das interne Netz mit
Apples Windows-Dienst (der kommt mit iTunes bzw. der App „Apple Geräte“).

iPhone per Kabel anschließen, entsperren, **„Diesem Computer vertrauen"**. Dann
einmalig Port 27015 für das WSL-Netz öffnen. `172.22.128.1` ist die
Windows-Adresse aus Sicht von WSL, nachzusehen in Ubuntu mit
`ip route | awk '/default/ {print $3}'`:

```powershell
New-NetFirewallRule -DisplayName "WSL usbmuxd" -Direction Inbound -InterfaceAlias "vEthernet (WSL (Hyper-V firewall))" -LocalPort 27015 -Protocol TCP -Action Allow
netsh interface portproxy set v4tov4 listenport=27015 listenaddress=172.22.128.1 connectport=27015 connectaddress=127.0.0.1
Restart-Service "Apple Mobile Device Service"
```

Nach `Restart-Service` das iPhone einmal ab- und wieder anstecken.

Rückgängig machen: `netsh interface portproxy delete v4tov4 listenport=27015 listenaddress=172.22.128.1`
und `Remove-NetFirewallRule -DisplayName "WSL usbmuxd"`.

### 3. Werkzeuge in WSL installieren (Ubuntu-Terminal)

```bash
sudo apt update
sudo apt install -y usbmuxd libimobiledevice-utils libfuse2t64 git curl \
  binutils-gold unzip zip gnupg2 libc6-dev libcurl4-openssl-dev libgcc-15-dev \
  libpython3-dev libstdc++-15-dev libxml2-dev libncurses-dev libz3-dev pkg-config zlib1g-dev
```

(Alles ab `binutils-gold` braucht Swift. Stand Ubuntu 26.04; auf älteren
Versionen können die Zahlen in `libgcc-15-dev`/`libstdc++-15-dev` anders sein.)

(Auf älterem Ubuntu heißt das Paket `libfuse2` statt `libfuse2t64`.)

WSL auf Apples Windows-Dienst zeigen lassen (dauerhaft) und prüfen, ob es das
iPhone sieht, es sollte den Gerätenamen zeigen:

```bash
echo 'export USBMUXD_SOCKET_ADDRESS=172.22.128.1:27015' >> ~/.bashrc
export USBMUXD_SOCKET_ADDRESS=172.22.128.1:27015
ideviceinfo -k DeviceName
```

Kommt „No device found“: in der Admin-PowerShell
`Restart-Service "Apple Mobile Device Service"`, iPhone ab- und wieder anstecken.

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
sudo apt install -y libsqlite3-dev libimobiledevice-dev libimobiledevice-glue-dev libplist-dev libusbmuxd-dev libssl-dev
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

Dasselbe geht auf dem iPad, wenn es per USB am PC hängt.

## Wenn etwas hakt

| Meldung | Was tun |
|---|---|
| `muxError` beim Installieren | Läuft die Verbindung noch über usbipd? Dann Schritt 2 (Apples Windows-Dienst) nehmen, siehe [xtool-Issue #19](https://github.com/xtool-org/xtool/issues/19) |
| `No device found` | `Restart-Service "Apple Mobile Device Service"`, iPhone ab- und wieder anstecken. Hat sich die WSL-Adresse geändert (`ip route`), Portweiterleitung und `~/.bashrc` anpassen |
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
  Sources/SaddleQuest/       App: Web-Ansicht + Login-Übernahme (SessionBridge),
                             automatische Fahrterkennung (RideDetector, RideInbox)
  Sources/SaddleQuestWidget/ Widgets (Figur, Quests)
  Sources/SaddleQuestShared/ Login im Schlüsselbund, API-Abruf
```

Die CI (`.github/workflows/ios.yml`) baut App und Widget bei jeder Änderung unter
`ios/` auf einem macOS-Runner für den Simulator, nur als Kompiliertest.

## Automatische Fahrterkennung

Beim ersten Öffnen fragt die App, ob sie Radfahrten selbst erkennen soll. Mit
„Einschalten“ fragt iOS nach Mitteilungen, „Bewegung & Fitness“ und dem Standort.
Für die Erkennung im Hintergrund braucht es **„Immer“**. iOS fragt danach oft erst
später nach, sonst in den Einstellungen unter SaddleQuest → Standort umstellen.

So läuft es (`Sources/SaddleQuest/RideDetector.swift`):

1. Im Ruhezustand eine grobe Standortabfrage (Funkzelle/WLAN, kein GPS, etwas Akku).
   Sie hält die App im Hintergrund wach, damit der Bewegungssensor den Start sofort
   meldet. Dazu die „wesentliche Standortänderung“, die die App neu startet, falls
   iOS sie beendet hat.
2. Meldet der Bewegungssensor „Radfahren“, startet die GPS-Aufzeichnung im
   Hintergrund (blaue Standort-Anzeige oben).
3. Fünf Minuten ohne Bewegung: Mitteilung „Pausieren“ / „Fahrt beenden“. Pause geht
   von selbst weiter ab 150 m Abstand (oder wenn der Sensor wieder Radfahren meldet),
   endet nach 2 h. Ohne Antwort Ende nach 30 min Stillstand. Drei Minuten im Auto/Zug:
   Ende. Die laufende Fahrt liegt alle 15 s in `open-ride.json` und übersteht so
   Wegwischen oder Absturz.
4. Mindestens 5 Minuten, 1 km und Ø 8–40 km/h? (Kürzer, aber über 1 min: Hinweis
   „Fahrt zu kurz“.) Dann kommt „Fahrt speichern?“
   mit den Knöpfen Speichern, „Radcomputer lief mit“ (verwirft die Handy-Fahrt,
   damit es keine Doppelfahrt gibt; dann die .fit hochladen) und Verwerfen. Erst dann geht die Fahrt als GPX an
   `POST /api/me/rides`, wie ein normaler Import. Ohne Netz wird es beim nächsten
   Öffnen der App nachgeholt.

**Puls von der Apple Watch** (`WatchData.swift`): Beim Hochladen holt die App Puls
und Leistung für den Fahrtzeitraum aus Apple Health und hängt sie als
`gpxtpx:hr` / `power` an das GPX. Puls nur, wenn mindestens die Hälfte der Punkte
einen Wert in ±15 s hat, also wenn die Uhr ein Training aufgezeichnet hat (ihre
Frage „Training starten?“ bestätigen). HealthKit ist mit kostenloser Apple-ID erlaubt.

Die Grenzen stehen in `RideLog.swift` (`AutoRide`). Die ersten ein, zwei Minuten
einer Fahrt fehlen meist: So lange braucht iOS zum Wecken und Erkennen.
**Ausschalten:** Standort auf „Beim Verwenden“ oder „Nie“ stellen. Eine aus dem
App-Umschalter weggewischte App weckt iOS unter Umständen nicht mehr.

## Nächste Schritte (noch offen)

- Für alle Nutzer: ein eigener, widerrufbarer App-Schlüssel statt des Cookies und
  eine Verteilung über TestFlight (braucht den bezahlten Apple-Entwickler-Account).
- Fahrterkennung auch für Android.
- Schalter für die Fahrterkennung in den Einstellungen der Web-App.
