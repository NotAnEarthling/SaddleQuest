# BRouter-Routing-Server für die automatischen Quest-Routen (PROJECT.md §10.2).
#
# Baut aus der offiziellen BRouter-Distribution (Java, läuft auf ARM64). Die
# Segmentdaten (.rd5) kommen NICHT ins Image, sondern als Read-only-Volume unter
# /segments4 — so bleibt das Image klein und die ~18 GB Weltdaten liegen einmal
# auf der Platte (deploy/brouter/download-segments.sh).
#
# Falls die Version/URL beim ersten Build nicht zieht: BROUTER_VERSION anpassen
# (neueste Releases: https://github.com/abrensch/brouter/releases).
ARG BROUTER_VERSION=1.7.3
FROM eclipse-temurin:21-jre

ARG BROUTER_VERSION
WORKDIR /brouter
# set -x macht die aufgelösten Pfade sichtbar; der find-Baum druckt die echte
# Archiv-Struktur ins Build-Log (nützlich, falls sich das Layout je Version ändert).
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends curl unzip; \
    rm -rf /var/lib/apt/lists/*; \
    # Die von brouter.de geladenen Segmente (.rd5) haben ein Format (lookups v11),
    # das nur eine AKTUELLE BRouter-Version mitbringt — 1.7.3 (v10) passt nicht.
    # Darum die NEUESTE Release-Zip automatisch auflösen (GitHub-API), mit der
    # gepinnten Version als Fallback.
    ZIP_URL="$(curl -fsSL https://api.github.com/repos/abrensch/brouter/releases/latest 2>/dev/null | grep -o 'https://[^"]*\.zip' | head -n1 || true)"; \
    [ -n "$ZIP_URL" ] || ZIP_URL="https://github.com/abrensch/brouter/releases/download/v${BROUTER_VERSION}/brouter-${BROUTER_VERSION}.zip"; \
    echo "BRouter-Download: $ZIP_URL"; \
    curl -fSL -o brouter.zip "$ZIP_URL"; \
    unzip -q brouter.zip -d dist; \
    rm brouter.zip; \
    # Das GitHub-Asset ist DOPPELT gezippt (im Zip steckt nochmal ein Zip). So
    # lange auspacken, bis kein .zip mehr übrig ist (max. 3 Ebenen, gegen Endlos).
    for _ in 1 2 3; do \
      INNER="$(find dist -type f -name '*.zip' | head -n1)"; \
      [ -n "$INNER" ] || break; \
      unzip -q "$INNER" -d "${INNER%.zip}__x"; \
      rm "$INNER"; \
    done; \
    echo '=== BRouter-Archiv-Inhalt ==='; find dist -maxdepth 4 | sort; echo '============================='; \
    # NICHT „erste beste .jar" — die Distribution enthält mehrere. Die richtige ist
    # die, die die Server-Klasse btools.server.RouteServer wirklich enthält.
    JAR=""; \
    for j in $(find dist -type f -name '*.jar'); do \
      if unzip -l "$j" 2>/dev/null | grep -q 'btools/server/RouteServer.class'; then JAR="$j"; break; fi; \
    done; \
    echo '=== gefundene .jar ==='; find dist -type f -name '*.jar'; echo "gewählt: ${JAR:-<keine mit RouteServer>}"; \
    PROF="$(find dist -type d -name profiles2 | head -n1)"; \
    test -n "$JAR" || { echo 'FEHLER: keine .jar mit btools.server.RouteServer gefunden (Layout/Version prüfen)'; exit 1; }; \
    test -n "$PROF" || { echo 'FEHLER: kein profiles2-Ordner im BRouter-Archiv gefunden'; exit 1; }; \
    cp "$JAR" /brouter/brouter.jar; \
    cp -r "$PROF" /brouter/profiles2; \
    mkdir -p /brouter/customprofiles; \
    rm -rf dist

VOLUME ["/segments4"]
EXPOSE 17777
# RouteServer: <segmentsdir> <profilesdir> <customprofilesdir> <port> <maxthreads>.
# -Xmx256m reicht dick — BRouter memory-mapped die Segmente, hält NICHT den ganzen
# Graphen im RAM (der Grund, warum das auf dem Pi 3 B+ trägt, §10.2).
CMD ["sh", "-c", "java -Xmx256m -cp /brouter/brouter.jar btools.server.RouteServer /segments4 /brouter/profiles2 /brouter/customprofiles 17777 1"]
