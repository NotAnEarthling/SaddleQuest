# Security-Header für jede Antwort (nginx.conf). Eigene Datei, weil nginx
# add_header NICHT vererbt, sobald eine location selbst add_header setzt —
# darum wird diese Datei auf Server-Ebene UND in jeder location mit eigenem
# add_header (Cache-Control) eingebunden.
#
# HSTS: Öffentlich nur über HTTPS (Cloudflare). Über http (SSH-Tunnel auf
# localhost) ignorieren Browser den Header, er stört also nicht. Bewusst ohne
# includeSubDomains/preload — das ließe sich nicht mehr schnell zurücknehmen.
add_header Strict-Transport-Security "max-age=31536000" always;
add_header X-Content-Type-Options "nosniff" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
# Kein Einbetten in fremde Seiten (Clickjacking). Die Android-App lädt die
# Seite direkt im WebView, nicht in einem iframe — sie ist nicht betroffen.
add_header X-Frame-Options "DENY" always;
# Content-Security-Policy: Skripte NUR aus der eigenen Origin, kein Inline-
# JS, kein eval — eine eingeschleuste <script>-Zeile (XSS) läuft damit nicht.
# Die Ausnahmen sind gemessen, nicht geraten (Playwright-Lauf gegen den Build):
#   style-src 'unsafe-inline'  React-style-Attribute, MapLibre/Leaflet setzen Inline-Styles
#   img-src/connect-src blob: data:  Kartenkacheln und 3D-Texturen (MapLibre, three.js)
#   worker-src blob:           MapLibre startet seine Web-Worker aus einem Blob
#   script-src 'wasm-unsafe-eval'  NUR WebAssembly kompilieren (kein JS-eval): Der
#                              meshopt-Decoder der 3D-Modelle ist Wasm. Ohne das blockt
#                              jeder Browser ihn, und die 3D-Figur lädt nirgends.
# Kein Dritt-Host: Kacheln, Schriften und API liegen alle auf saddlequest.de.
add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' data: blob:; worker-src 'self' blob:; child-src 'self' blob:; media-src 'self' data: blob:; manifest-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'" always;
# Standort braucht die Aufzeichnung/Karte, Kamera ggf. das Trophäen-Foto —
# beides nur für die eigene Origin; Mikrofon & Co. gar nicht.
add_header Permissions-Policy "geolocation=(self), camera=(self), microphone=(), payment=(), usb=()" always;
