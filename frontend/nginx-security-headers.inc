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
add_header Content-Security-Policy "frame-ancestors 'none'" always;
# Standort braucht die Aufzeichnung/Karte, Kamera ggf. das Trophäen-Foto —
# beides nur für die eigene Origin; Mikrofon & Co. gar nicht.
add_header Permissions-Policy "geolocation=(self), camera=(self), microphone=(), payment=(), usb=()" always;
