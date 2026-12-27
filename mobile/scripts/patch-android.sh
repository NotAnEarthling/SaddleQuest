#!/usr/bin/env bash
# Patcht das von `npx cap add android` FRISCH generierte Android-Projekt.
#
# Warum ein Patch-Skript statt eingecheckter android/-Dateien: Der CI-Build
# erzeugt das native Projekt bei jedem Lauf neu (`cap add android`), damit der
# Pi-Frontend-Build unberührt bleibt und wir kein Android-SDK lokal brauchen.
# Alles Native, das über das Web-Bundle hinausgeht — hier: die Berechtigungen
# für die Hintergrund-Ortung (Stufe 2) und das Cleartext-Verbot — muss darum nach
# dem Generieren wieder eingesetzt werden. Idempotent: mehrfach laufen lassen
# ändert nichts mehr.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MANIFEST="$SCRIPT_DIR/../android/app/src/main/AndroidManifest.xml"
GRADLE="$SCRIPT_DIR/../android/app/build.gradle"

if [ ! -f "$MANIFEST" ]; then
  echo "AndroidManifest.xml nicht gefunden ($MANIFEST) — lief 'cap add android'?" >&2
  exit 1
fi

# Berechtigungen für kontinuierliche Ortung im Vordergrund-Dienst (§ Stufe 2).
# ACCESS_BACKGROUND_LOCATION: weiter orten, wenn die App nicht im Vordergrund ist.
# FOREGROUND_SERVICE(_LOCATION): der Dauer-Dienst mit Benachrichtigung (Android 14+
# verlangt den typisierten FOREGROUND_SERVICE_LOCATION zusätzlich).
python3 - "$MANIFEST" <<'PY'
import sys

manifest_path = sys.argv[1]
with open(manifest_path, encoding="utf-8") as fh:
    text = fh.read()

perms = [
    "android.permission.ACCESS_COARSE_LOCATION",
    "android.permission.ACCESS_FINE_LOCATION",
    "android.permission.ACCESS_BACKGROUND_LOCATION",
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.FOREGROUND_SERVICE_LOCATION",
    # Automatische Fahrterkennung (18.12.2026): Aktivitätserkennung „Radfahren"
    # (Android 10+ bzw. Play-Dienste-Variante für ältere), Mitteilung
    # „Fahrt speichern?" (Android 13+) und Neuanmeldung nach dem Neustart.
    "android.permission.ACTIVITY_RECOGNITION",
    "com.google.android.gms.permission.ACTIVITY_RECOGNITION",
    "android.permission.POST_NOTIFICATIONS",
    "android.permission.RECEIVE_BOOT_COMPLETED",
]

missing = [p for p in perms if f'"{p}"' not in text]
if not missing:
    print("Berechtigungen bereits vorhanden — nichts zu tun.")
    sys.exit(0)

lines = "\n".join(
    f'    <uses-permission android:name="{p}" />' for p in missing
)
# Direkt vor <application …> einsetzen (Standardstelle für Berechtigungen).
marker = "    <application"
idx = text.find(marker)
if idx == -1:
    print("Kein <application>-Tag gefunden — Manifest unerwartet.", file=sys.stderr)
    sys.exit(1)

text = text[:idx] + lines + "\n\n" + text[idx:]
with open(manifest_path, "w", encoding="utf-8") as fh:
    fh.write(text)

print("Eingesetzt:", ", ".join(missing))
PY

# Kein Cleartext-HTTP (Produktion läuft über https://saddlequest.de): Manifest
# bekommt android:usesCleartextTraffic="false" + eine Network Security Config, die
# Klartext für ALLE Hosts verbietet und nur System-CAs vertraut. Android ≥ 9 verbietet
# Cleartext zwar schon per Default — explizit gesetzt bleibt es aber auch dann aus,
# wenn ein Plugin oder ein Capacitor-Update den Default kippt.
# Lokale Entwicklung gegen http (z. B. Live-Reload `cap run -l`): SQ_ALLOW_CLEARTEXT=1.
RES_XML="$SCRIPT_DIR/../android/app/src/main/res/xml"
if [ "${SQ_ALLOW_CLEARTEXT:-}" = "1" ]; then
  echo "Cleartext: SQ_ALLOW_CLEARTEXT=1 → Manifest bleibt unverändert (nur für lokale Entwicklung!)."
else
  mkdir -p "$RES_XML"
  cat > "$RES_XML/network_security_config.xml" <<'XML'
<?xml version="1.0" encoding="utf-8"?>
<!-- Erzeugt von mobile/scripts/patch-android.sh — nicht von Hand ändern. -->
<network-security-config>
    <base-config cleartextTrafficPermitted="false">
        <trust-anchors>
            <certificates src="system" />
        </trust-anchors>
    </base-config>
</network-security-config>
XML
  python3 - "$MANIFEST" <<'PY'
import re, sys

manifest_path = sys.argv[1]
with open(manifest_path, encoding="utf-8") as fh:
    text = fh.read()

m = re.search(r"<application\b[^>]*>", text)
if not m:
    print("Kein <application>-Tag gefunden — Manifest unerwartet.", file=sys.stderr)
    sys.exit(1)

tag = m.group(0)
wanted = {
    "android:usesCleartextTraffic": "false",
    "android:networkSecurityConfig": "@xml/network_security_config",
}
for attr, value in wanted.items():
    pattern = re.compile(re.escape(attr) + r'\s*=\s*"[^"]*"')
    if pattern.search(tag):
        tag = pattern.sub(f'{attr}="{value}"', tag)   # vorhandenen Wert überschreiben
    else:
        tag = tag[:len("<application")] + f'\n        {attr}="{value}"' + tag[len("<application"):]

text = text[: m.start()] + tag + text[m.end():]
with open(manifest_path, "w", encoding="utf-8") as fh:
    fh.write(text)
print("Cleartext aus: usesCleartextTraffic=false, networkSecurityConfig gesetzt.")
PY
fi

# Home-Bildschirm-Widgets „Figur" und „Quests" (17.12.2026). Der Code liegt
# eingecheckt unter mobile/native/android/ und wird ins frisch generierte Projekt
# kopiert; das Manifest bekommt die beiden Receiver. Die Widgets lesen das
# Sitzungs-Cookie des App-WebViews (gleicher Prozess) — kein Schlüssel, kein
# öffentlicher Feed, jeder Nutzer sieht seine eigenen Daten.
NATIVE="$SCRIPT_DIR/../native/android"
APP_MAIN="$SCRIPT_DIR/../android/app/src/main"
# Seit der Fahrterkennung (18.12.2026) kommt alles unter native/android/java/ mit,
# auch MainActivity.java (überschreibt die von Capacitor erzeugte).
mkdir -p "$APP_MAIN/java"
cp -R "$NATIVE/java/." "$APP_MAIN/java/"
for sub in drawable layout xml; do
  mkdir -p "$APP_MAIN/res/$sub"
  cp "$NATIVE/res/$sub"/*.xml "$APP_MAIN/res/$sub/"
done
python3 - "$MANIFEST" <<'PY'
import sys

path = sys.argv[1]
with open(path, encoding="utf-8") as fh:
    text = fh.read()

receivers = [
    ("FigureWidgetProvider", "SaddleQuest: Figur", "sq_widget_figure_info"),
    ("QuestsWidgetProvider", "SaddleQuest: Quests", "sq_widget_quests_info"),
]
blocks = []
for cls, label, info in receivers:
    if f".widget.{cls}" in text:
        continue
    blocks.append(f"""        <receiver
            android:name=".widget.{cls}"
            android:exported="false"
            android:label="{label}">
            <intent-filter>
                <action android:name="android.appwidget.action.APPWIDGET_UPDATE" />
            </intent-filter>
            <meta-data
                android:name="android.appwidget.provider"
                android:resource="@xml/{info}" />
        </receiver>
""")
if not blocks:
    print("Widget-Receiver bereits vorhanden — nichts zu tun.")
    sys.exit(0)
idx = text.rfind("    </application>")
if idx == -1:
    print("Kein </application> gefunden — Manifest unerwartet.", file=sys.stderr)
    sys.exit(1)
text = text[:idx] + "".join(blocks) + text[idx:]
with open(path, "w", encoding="utf-8") as fh:
    fh.write(text)
print("Widget-Receiver eingesetzt.")
PY

# Automatische Fahrterkennung (18.12.2026, Gegenstück zur iOS-App): ein
# Vordergrund-Dienst für die GPS-Aufzeichnung, ein Empfänger für die Meldungen der
# Aktivitätserkennung (auch nach Neustart/Update), einer für die Knöpfe der
# Mitteilung „Fahrt speichern?". Code: native/android/java/net/saddlequest/app/ride/.
# MainActivity.java kommt oben mit dem Java-Code (Widgets neu laden, Fahrt-Dialoge).
python3 - "$MANIFEST" <<'PY'
import sys

path = sys.argv[1]
with open(path, encoding="utf-8") as fh:
    text = fh.read()
if ".ride.RideRecorderService" in text:
    print("Fahrterkennung bereits im Manifest — nichts zu tun.")
    sys.exit(0)
block = """        <service
            android:name=".ride.RideRecorderService"
            android:exported="false"
            android:foregroundServiceType="location" />
        <receiver
            android:name=".ride.RideTransitionReceiver"
            android:exported="false">
            <intent-filter>
                <action android:name="android.intent.action.BOOT_COMPLETED" />
                <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
            </intent-filter>
        </receiver>
        <receiver
            android:name=".ride.RideActionReceiver"
            android:exported="false" />
"""
idx = text.rfind("    </application>")
if idx == -1:
    print("Kein </application> gefunden — Manifest unerwartet.", file=sys.stderr)
    sys.exit(1)
text = text[:idx] + block + text[idx:]
with open(path, "w", encoding="utf-8") as fh:
    fh.write(text)
print("Fahrterkennung: Dienst + Empfänger eingesetzt.")
PY

# Werkstatt-Erinnerungen (27.12.2026, Gegenstück zur iOS-App): regelmäßiger Abruf per
# JobScheduler, lokale Mitteilung, kein Push-Dienst. Code: native/android/java/.../workshop/.
python3 - "$MANIFEST" <<'PY'
import sys

path = sys.argv[1]
with open(path, encoding="utf-8") as fh:
    text = fh.read()
if ".workshop.WorkshopRefreshJob" in text:
    print("Werkstatt-Job bereits im Manifest — nichts zu tun.")
    sys.exit(0)
block = """        <service
            android:name=".workshop.WorkshopRefreshJob"
            android:exported="false"
            android:permission="android.permission.BIND_JOB_SERVICE" />
"""
idx = text.rfind("    </application>")
if idx == -1:
    print("Kein </application> gefunden — Manifest unerwartet.", file=sys.stderr)
    sys.exit(1)
text = text[:idx] + block + text[idx:]
with open(path, "w", encoding="utf-8") as fh:
    fh.write(text)
print("Werkstatt-Job eingesetzt.")
PY

# Aktivitätserkennung und Fused-Standort stecken in den Play-Diensten. Das
# Ortungs-Plugin bringt sie zwar mit, aber nur für sich (implementation), die App
# braucht sie direkt. Gleiche Version wie das Plugin.
if [ -f "$GRADLE" ] && ! grep -q "play-services-location" "$GRADLE"; then
  python3 - "$GRADLE" <<'PY'
import re, sys

path = sys.argv[1]
with open(path, encoding="utf-8") as fh:
    text = fh.read()
m = re.search(r"^dependencies\s*\{", text, re.M)
if not m:
    print("Kein dependencies-Block in build.gradle — unerwartet.", file=sys.stderr)
    sys.exit(1)
dep = '\n    implementation "com.google.android.gms:play-services-location:21.0.1"'
text = text[: m.end()] + dep + text[m.end():]
with open(path, "w", encoding="utf-8") as fh:
    fh.write(text)
print("build.gradle: play-services-location eingetragen.")
PY
fi

# Puls/Leistung aus Health Connect für erkannte Fahrten (19.12.2026, Gegenstück zu
# Apple Health in der iOS-App): Lese-Berechtigungen, Sichtbarkeit der Health-Connect-
# App (<queries>), die Erklärseite, die Health Connect verlangt (Android ≤ 13: Aktion
# SHOW_PERMISSIONS_RATIONALE, Android 14+: VIEW_PERMISSION_USAGE), und die Bibliothek.
# Health Connect braucht minSdk 26; die App bleibt bei Capacitors minSdk und ruft
# die Bibliothek erst ab Android 9 auf (HealthData.available) → overrideLibrary.
python3 - "$MANIFEST" <<'PY'
import re, sys

path = sys.argv[1]
with open(path, encoding="utf-8") as fh:
    text = fh.read()
if "HealthRationaleActivity" in text:
    print("Health Connect bereits im Manifest — nichts zu tun.")
    sys.exit(0)
if "xmlns:tools=" not in text:
    text = text.replace("<manifest ", '<manifest xmlns:tools="http://schemas.android.com/tools" ', 1)
head = """    <uses-permission android:name="android.permission.health.READ_HEART_RATE" />
    <uses-permission android:name="android.permission.health.READ_POWER" />
    <uses-sdk tools:overrideLibrary="androidx.health.connect.client" />
    <queries>
        <package android:name="com.google.android.apps.healthdata" />
    </queries>

"""
idx = text.find("    <application")
if idx == -1:
    print("Kein <application>-Tag gefunden — Manifest unerwartet.", file=sys.stderr)
    sys.exit(1)
text = text[:idx] + head + text[idx:]
block = """        <activity
            android:name=".HealthRationaleActivity"
            android:exported="true"
            android:theme="@android:style/Theme.Translucent.NoTitleBar">
            <intent-filter>
                <action android:name="androidx.health.ACTION_SHOW_PERMISSIONS_RATIONALE" />
            </intent-filter>
        </activity>
        <activity-alias
            android:name="ViewPermissionUsageActivity"
            android:exported="true"
            android:targetActivity=".HealthRationaleActivity"
            android:permission="android.permission.START_VIEW_PERMISSION_USAGE">
            <intent-filter>
                <action android:name="android.intent.action.VIEW_PERMISSION_USAGE" />
                <category android:name="android.intent.category.HEALTH_PERMISSIONS" />
            </intent-filter>
        </activity-alias>
"""
idx = text.rfind("    </application>")
text = text[:idx] + block + text[idx:]
with open(path, "w", encoding="utf-8") as fh:
    fh.write(text)
print("Health Connect: Berechtigungen, queries und Erklärseite eingesetzt.")
PY
if [ -f "$GRADLE" ] && ! grep -q "connect-client" "$GRADLE"; then
  python3 - "$GRADLE" <<'PY'
import re, sys

path = sys.argv[1]
with open(path, encoding="utf-8") as fh:
    text = fh.read()
m = re.search(r"^dependencies\s*\{", text, re.M)
if not m:
    print("Kein dependencies-Block in build.gradle — unerwartet.", file=sys.stderr)
    sys.exit(1)
dep = ('\n    implementation "androidx.health.connect:connect-client:1.1.0-alpha07"'
       '\n    implementation "org.jetbrains.kotlinx:kotlinx-coroutines-core:1.7.3"')
text = text[: m.end()] + dep + text[m.end():]
with open(path, "w", encoding="utf-8") as fh:
    fh.write(text)
print("build.gradle: Health Connect eingetragen.")
PY
fi

# versionCode / versionName setzen (§ Stufe 3, In-App-Updater).
# `cap add` erzeugt immer versionCode 1 / versionName "1.0" — damit ließe sich
# keine neue Version drüber-installieren (Android verlangt einen HÖHEREN
# versionCode). Wir setzen darum bei jedem CI-Build:
#   versionCode = SQ_VERSION_CODE  (monoton, z. B. github.run_number)
#   versionName = SQ_VERSION_NAME  (Anzeige + Vergleich im Updater, aus dem Tag)
# Ohne die Env (lokaler Bau ohne Werte) bleibt build.gradle unverändert.
if [ -f "$GRADLE" ] && [ -n "${SQ_VERSION_CODE:-}" ]; then
  NAME="${SQ_VERSION_NAME:-0.0.0}"
  NAME="${NAME#v}"; NAME="${NAME#V}"   # führendes v/V vom Tag strippen
  SQ_VERSION_CODE="$SQ_VERSION_CODE" SQ_VERSION_NAME="$NAME" python3 - "$GRADLE" <<'PY'
import os, re, sys

path = sys.argv[1]
code = os.environ["SQ_VERSION_CODE"]
name = os.environ["SQ_VERSION_NAME"]
with open(path, encoding="utf-8") as fh:
    text = fh.read()

text, n_code = re.subn(r"versionCode\s+\d+", f"versionCode {code}", text, count=1)
text, n_name = re.subn(r'versionName\s+"[^"]*"', f'versionName "{name}"', text, count=1)
with open(path, "w", encoding="utf-8") as fh:
    fh.write(text)

if not (n_code and n_name):
    print(f"WARN: versionCode/-Name nicht gefunden (code={n_code}, name={n_name}) — build.gradle unerwartet.", file=sys.stderr)
print(f"versionCode={code}, versionName={name}")
PY
else
  echo "versionCode/-Name: keine SQ_VERSION_CODE-Env → build.gradle unverändert."
fi

echo "patch-android.sh: fertig."
