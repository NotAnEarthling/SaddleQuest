#!/usr/bin/env sh
# Lädt BRouter-Segmentdaten (.rd5) für die automatischen Quest-Routen (§10.2).
#
# OHNE Argumente: WELTWEIT (~18 GB) nach /home/pi/brouter-segments.
# Mit Kachel-Namen als Argumente: nur diese Kacheln (klein anfangen), z. B.
#   sh download-segments.sh --dir /home/pi/brouter-segments E10_N50   # Brandenburg/Berlin
#   sh download-segments.sh --dir /home/pi/brouter-segments E5_N45 E10_N45 E5_N50 E10_N50  # ~Deutschland
#
# Fortsetzbar (-c): abgebrochene Downloads laufen weiter. Quelle: brouter.de.
set -eu

DIR="/home/pi/brouter-segments"
if [ "${1:-}" = "--dir" ]; then
  DIR="$2"
  shift 2
fi
mkdir -p "$DIR"
cd "$DIR"

BASE="https://brouter.de/brouter/segments4"

if [ "$#" -eq 0 ]; then
  echo "Lade WELTWEITE BRouter-Segmente nach $DIR (~18 GB, dauert) …"
  # Ganzen segments4-Ordner spiegeln, nur .rd5, Verzeichnisebenen abschneiden.
  # -e robots=off: brouter.de hat eine robots.txt, sonst verweigert wget das
  # rekursive Crawlen und lädt nur das Listing. -R 'index.html*': Listing nicht
  # behalten. -c: fortsetzbar.
  wget -r -np -nH -e robots=off --cut-dirs=2 -c -A '*.rd5' -R 'index.html*' "$BASE/"
else
  echo "Lade Kacheln nach $DIR: $*"
  for tile in "$@"; do
    wget -c "$BASE/${tile}.rd5"
  done
fi

echo "Fertig. Kacheln liegen in $DIR:"
ls -lh "$DIR"/*.rd5 2>/dev/null | tail -n +1 || echo "(noch keine .rd5 gefunden — Namen/Netz prüfen)"
