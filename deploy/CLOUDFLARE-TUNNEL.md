# Öffentlicher Zugang: Cloudflare Tunnel → Raspberry Pi

Seit 07.10.2026 ist Saddlequest öffentlich unter **https://saddlequest.de** erreichbar.
Der Pi hängt hinter CGNAT, am Router ist **kein Port freigegeben**: `cloudflared` auf
dem Pi baut eine *ausgehende* Verbindung zu Cloudflare auf, Cloudflare terminiert
HTTPS und reicht die Anfragen durch diesen Tunnel an den Pi weiter.

```
Browser / Android-App ──HTTPS──▶ Cloudflare ══Tunnel══▶ cloudflared (Pi-Host)
                                                           │ http://127.0.0.1:8090
                                                           ▼
                                   web (nginx, 127.0.0.1:8090) ──Docker-Netz──▶ backend:8000
```

> **Keine Secrets ins Repo.** Tunnel-Token, `cert.pem` und die
> Credentials-JSON (`<TUNNEL-UUID>.json`) bleiben ausschließlich auf dem Pi
> (z. B. `/etc/cloudflared/`, nur root-lesbar). Diese Datei enthält nur Platzhalter.

## Hostnamen

| Hostname | Ziel (auf dem Pi) | Zweck |
| --- | --- | --- |
| `saddlequest.de` | `http://127.0.0.1:8090` | Website **und** API unter `/api` — die Android-App lädt ebenfalls von hier (same-origin) |
| `api.saddlequest.de` | `http://127.0.0.1:8090` | Alias auf dieselbe API **ohne** `/api`-Präfix (`/version`, `/auth/login`, …) — für spätere externe Clients; Website und App nutzen ihn bewusst nicht |

**`127.0.0.1` statt `localhost`:** Docker lauscht mit `127.0.0.1:8090` nur noch auf
IPv4. `localhost` kann zuerst zu `::1` (IPv6) auflösen — `cloudflared` fällt dann
zwar auf IPv4 zurück, aber die feste Adresse ist eindeutig.

Beide Hostnamen zeigen auf **denselben** Container. nginx (`frontend/nginx.conf`)
unterscheidet am `Host`-Header: `server_name api.saddlequest.de` → nur API;
alles andere → Website + `/api`. Darum darf in der Tunnel-Regel **kein**
`httpHostHeader` gesetzt werden — `cloudflared` reicht den Original-Host durch.

## Konfiguration auf dem Pi

### Variante A — Tunnel im Cloudflare-Dashboard verwaltet (Token-Installation)

Zero Trust → **Networks → Tunnels** → Tunnel → **Public Hostname**:

1. Bestehender Eintrag `saddlequest.de` → Service **HTTP** `localhost:8090` →
   auf `127.0.0.1:8090` ändern (siehe oben).
2. **Add a public hostname:** Subdomain `api`, Domain `saddlequest.de`,
   Service **HTTP** `127.0.0.1:8090`. Den DNS-Eintrag (CNAME, proxied) legt
   Cloudflare dabei selbst an.

### Variante B — lokal verwaltet (`/etc/cloudflared/config.yml`)

```yaml
tunnel: <TUNNEL-UUID>
credentials-file: /etc/cloudflared/<TUNNEL-UUID>.json

ingress:
  - hostname: saddlequest.de
    service: http://127.0.0.1:8090
  - hostname: api.saddlequest.de
    service: http://127.0.0.1:8090
  # Pflicht-Abschluss: alles andere bekommt 404, nichts landet versehentlich am Pi.
  - service: http_status:404
```

```bash
cloudflared tunnel route dns <TUNNEL-NAME> api.saddlequest.de   # CNAME → <TUNNEL-UUID>.cfargotunnel.com
cloudflared tunnel ingress validate
cloudflared tunnel ingress rule https://api.saddlequest.de/version   # muss Regel #2 treffen
sudo systemctl restart cloudflared
```

### Läuft `cloudflared` selbst als Docker-Container?

Der Web-Port ist nur auf `127.0.0.1` gebunden. `127.0.0.1` im Container ist der
Container selbst — dann braucht der `cloudflared`-Container `network_mode: host`,
sonst erreicht er `127.0.0.1:8090` nicht.

## Pi-seitige Einstellungen der App

- `SADDLEQUEST_COOKIE_SECURE` ist in `docker-compose.dev.yml` per Default `true`
  (Login-Cookie nur über HTTPS). Über einen SSH-Tunnel auf `http://localhost:8090`
  funktioniert der Login trotzdem — Browser behandeln `localhost` als sicheren Kontext.
- Web-Port gebunden auf `127.0.0.1:8090` (Dev/öffentlich) bzw. `127.0.0.1:8080`
  (Stable). Backend, BRouter und Postgres haben keinen öffentlichen Port.

## Administration (nur über Tailscale)

```bash
ssh pi@Saddlequest-PI                                   # Shell
ssh -L 8090:localhost:8090 pi@Saddlequest-PI            # Instanz lokal unter http://localhost:8090
```

Eine frühere `tailscale serve`-Freigabe ist überflüssig; Stand prüfen bzw. entfernen:

```bash
tailscale serve status
sudo tailscale serve reset
```

## Prüfen

```bash
curl -sS https://saddlequest.de/api/version          # {"version":…,"commit":…}
curl -sS https://api.saddlequest.de/version          # dasselbe über den Alias
curl -sSI https://saddlequest.de/ | head -n 1        # HTTP/2 200
# Auf dem Pi: Port nur auf Loopback?
sudo ss -ltnp | grep -E ':(8080|8090|8000|5432|17777)\b'   # erwartet: nur 127.0.0.1:…
```

## Hinweise

- **Cloudflare-Timeout 100 s:** Antwortet der Pi nicht binnen 100 s, liefert
  Cloudflare `524` — auch wenn nginx selbst 120 s warten würde. Betrifft höchstens
  sehr langsame Uploads mit Overpass-Wiederholungen.
- **Upload-Limit:** Cloudflare (Free) erlaubt 100 MB pro Anfrage; nginx deckelt
  bereits bei 16 MB (`frontend/nginx-api-proxy.inc`).
- **Caching:** Cloudflare cacht per Default nur statische Endungen (js, css,
  Bilder) — `/api/*` und `index.html` nicht. Keine „Cache Everything"-Regel auf
  `/api/*` setzen.
- **SSL/TLS:** „Always Use HTTPS" einschalten, damit `http://saddlequest.de`
  auf HTTPS umleitet (das Secure-Cookie wird über HTTP nicht gesendet).
