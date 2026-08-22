#!/usr/bin/env bash
# Patcht das von `npx cap add android` FRISCH generierte Android-Projekt.
#
# Warum ein Patch-Skript statt eingecheckter android/-Dateien: Der CI-Build
# erzeugt das native Projekt bei jedem Lauf neu (`cap add android`), damit der
# Pi-Frontend-Build unberührt bleibt und wir kein Android-SDK lokal brauchen.
# Alles Native, das über das Web-Bundle hinausgeht — hier: die Berechtigungen
# für die Hintergrund-Ortung (Stufe 2) — muss darum nach dem Generieren wieder
# eingesetzt werden. Idempotent: fügt nur ein, was noch fehlt.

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
