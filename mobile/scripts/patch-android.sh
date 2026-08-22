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

echo "patch-android.sh: fertig."
