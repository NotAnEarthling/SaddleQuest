# Sicherheit — was im Code steckt und was nur am Pi/bei Cloudflare geht

Stand: 15.11.2026 (Prüfung vor dem öffentlichen Start).

## Im Code (erledigt)

| Bereich | Umsetzung |
|---|---|
| Passwörter | scrypt (N=2^14, r=8, p=1, Salt je Konto), Vergleich konstantzeit (`api/security.py`) |
| Sitzungen | 256-Bit-Zufallstoken, serverseitig, Cookie `HttpOnly`, `SameSite=Lax`, `Secure` (Prod) |
| Passwortwechsel/-reset | beendet alle anderen Sitzungen und offenen Reset-Links |
| Konto-Aufzählung | Login, Reset und „Nutzername vergessen" verraten nicht, ob ein Konto existiert |
| Admin (`/door`) | nur bestätigte E-Mail aus `SADDLEQUEST_ADMIN_EMAILS`; Unbefugte sehen 404 |
| Rate-Limits (nginx) | Login 10/min, alles mit Mail-Versand 5/min (inkl. E-Mail ändern), Fahrt-Upload 6/min, sonst 10/s je IP; echte IP über `CF-Connecting-IP` |
| Eingaben | Pydantic-Grenzen für alle Felder, Upload max. 16 MB (nginx + Backend) |
| SSRF | Kalender-URL: nur öffentliche Ziele, auch bei Weiterleitungen |
| Header | HSTS, CSP (nur eigene Skripte), `X-Frame-Options`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, keine nginx-Version |
| API-Doku | `/docs`, `/redoc`, `/openapi.json` in Produktion aus (`SADDLEQUEST_API_DOCS=false`) |
| Container | Backend läuft als unprivilegierter Nutzer `app` (uid 10001); nur der One-Shot `migrate` läuft als root und übergibt die Volumes |
| Ports | Web nur `127.0.0.1:8090`, BRouter nur `127.0.0.1:17777`, Backend ohne Host-Port |
| Secrets | keine im Repo und keine in der Git-Historie (geprüft 15.11.2026); alles in `.env` auf dem Pi |

## Nur am Pi / bei Cloudflare / GitHub möglich

### Raspberry Pi

1. **Offene Ports prüfen**
   ```bash
   sudo ss -tlnp
   ```
   Erwartet: `127.0.0.1:8090` (docker-proxy), ggf. `127.0.0.1:17777`, `sshd` auf Port 22,
   `tailscaled`. Steht dort etwas mit `0.0.0.0` oder `*` außer sshd, Bescheid sagen.
2. **SSH nur mit Schlüssel**
   ```bash
   sudo sshd -T | grep -Ei 'passwordauthentication|permitrootlogin'
   ```
   Soll: `passwordauthentication no`, `permitrootlogin no`. Sonst in
   `/etc/ssh/sshd_config` setzen und `sudo systemctl restart ssh` —
   **vorher** prüfen, dass der Login per Schlüssel klappt (zweites Terminal offen lassen).
3. **Firewall** (optional, zusätzlicher Gürtel — Docker-Ports sind ohnehin nur lokal):
   ```bash
   sudo apt install ufw
   sudo ufw default deny incoming
   sudo ufw default allow outgoing
   sudo ufw allow in on tailscale0
   sudo ufw allow from 192.168.0.0/16 to any port 22 proto tcp   # SSH aus dem Heimnetz, Netz ggf. anpassen
   sudo ufw enable
   ```
4. **`.env` nur für den Besitzer lesbar**
   ```bash
   chmod 600 ~/Saddlequest-dev/.env
   ```
5. **Sicherheitsupdates automatisch**
   ```bash
   sudo apt install unattended-upgrades
   sudo dpkg-reconfigure -plow unattended-upgrades   # „Ja" wählen
   ```
6. **Backups weg vom Pi kopieren** — `deploy/backup.sh` legt sie auf dieselbe SD-Karte.
   Stirbt die Karte, sind DB und Backups weg. Regelmäßig `~/saddlequest-backups`
   auf einen anderen Rechner/Cloud-Speicher ziehen (z. B. per `scp` über Tailscale).

### Cloudflare (Dashboard → Domain saddlequest.de)

1. **SSL/TLS → Edge Certificates**: „Always Use HTTPS" **an**, „Minimum TLS Version" **1.2**,
   „Automatic HTTPS Rewrites" **an**.
2. **DNS → Settings**: DNSSEC **aktivieren** (und den angezeigten DS-Eintrag beim
   Domain-Registrar eintragen, falls die Domain nicht bei Cloudflare registriert ist).
3. **Security → Bots**: „Bot Fight Mode" an (optional; bei Problemen mit der App wieder aus).
4. **Zero Trust → Tunnels**: Prüfen, dass nur `saddlequest.de` und `api.saddlequest.de`
   als Public Hostnames eingetragen sind, beide auf `http://127.0.0.1:8090`.

### GitHub & Konten

1. Zwei-Faktor-Anmeldung für GitHub, Cloudflare, Resend und den Domain-Registrar.
2. Repo → Settings → Code security: **Dependabot alerts** und **Secret scanning** an.
3. `SADDLEQUEST_GITHUB_TOKEN`: fine-grained, **nur** dieses Repo, nur „Contents: Read".
4. Resend → Domains: SPF, DKIM und DMARC für saddlequest.de grün.
