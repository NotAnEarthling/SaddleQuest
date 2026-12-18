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
]

missing = [p for p in perms if p not in text]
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
mkdir -p "$APP_MAIN/java/net/saddlequest/app/widget"
cp "$NATIVE"/java/net/saddlequest/app/widget/*.java "$APP_MAIN/java/net/saddlequest/app/widget/"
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

# MainActivity: Geht die App in den Hintergrund (z. B. nach dem Anmelden oder einer
# Fahrt), Cookies sichern und beide Widgets sofort neu laden.
ACTIVITY="$APP_MAIN/java/net/saddlequest/app/MainActivity.java"
if [ -f "$ACTIVITY" ] && ! grep -q "refreshAll" "$ACTIVITY"; then
  cat > "$ACTIVITY" <<'JAVA'
package net.saddlequest.app;

import android.webkit.CookieManager;

import com.getcapacitor.BridgeActivity;

import net.saddlequest.app.widget.BaseWidgetProvider;

// Erzeugt von mobile/scripts/patch-android.sh — nicht von Hand ändern.
public class MainActivity extends BridgeActivity {
    @Override
    public void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
        BaseWidgetProvider.refreshAll(this);
    }
}
JAVA
  echo "MainActivity: Widgets laden beim Verlassen der App neu."
elif [ ! -f "$ACTIVITY" ]; then
  echo "WARN: MainActivity.java nicht gefunden ($ACTIVITY) — Widgets laden nur im 30-min-Takt neu." >&2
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
