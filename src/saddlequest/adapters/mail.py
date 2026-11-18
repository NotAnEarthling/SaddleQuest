"""Resend-Adapter: transaktionale E-Mails (Registrierung/Verifizierung/
Passwort-Zurücksetzen, §17).

Warum Resend statt eigenem SMTP: Ein Pi 3 B+ selbst als Mailserver zu betreiben
(Postfix/SPF/DKIM/DMARC/IP-Reputation, ohne feste Reverse-DNS auf einer
Heim-Leitung) ist praktisch nicht zustellbar — landet zuverlässig im Spam oder
wird direkt abgelehnt. Resend übernimmt nur den Versand über die verifizierte
Domain saddlequest.de; die Region (EU/Irland) ist eine Einstellung in Resends
Dashboard bei der Domain-Verifizierung, kein Parameter dieser API — dieses
Modul kann/muss sie nicht setzen.

Testbarkeit wie bei den anderen Adaptern (brouter/github_releases): der
HTTP-Zugriff ist injizierbar (Default: urllib), sodass Versand-Logik und
Fehlerbehandlung ohne echten Resend-Aufruf prüfbar sind. Der API-Key kommt
IMMER von außen als Parameter (Umgebungsvariable RESEND_API_KEY, gelesen in
api/routes/mails.py) — dieses Modul speichert/cached ihn nirgends.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable

#: Absender ist kein Geheimnis — fester Default, per Env überschreibbar
#: (gleiches Muster wie SADDLEQUEST_BROUTER_URL/-GITHUB_REPO).
DEFAULT_FROM = os.environ.get("SADDLEQUEST_MAIL_FROM", "SaddleQuest <noreply@saddlequest.de>")
#: KEIN Reply-To per Default: Alle drei heutigen Mails (Verifizierung, Reset,
#: Nutzername) sind reine Automatik-Mails vom noreply-Absender — ein Reply-To
#: würde Antworten einsammeln, auf die niemand wartet (Nutzerentscheidung
#: 08.10.2026). Für eine spätere, echte Konversation ruft man send_mail(...)
#: einfach mit reply_to=... explizit auf.
DEFAULT_REPLY_TO = os.environ.get("SADDLEQUEST_MAIL_REPLY_TO") or None

_API_URL = "https://api.resend.com/emails"
_USER_AGENT = "Saddlequest/0.1 (self-hosted Fahrrad-RPG)"


class MailError(Exception):
    """Mail nicht versendbar — kein Key, Netzfehler oder von Resend abgelehnt.

    Der Aufrufer (api/routes/mails.py) fängt das gezielt ab und lässt die eigentliche
    Aktion (Registrierung, Reset-Anfrage) trotzdem durchlaufen: eine tote Mail
    darf nie ein Konto blockieren."""


def _http_post_json(url: str, headers: dict[str, str], body: bytes, timeout_s: float) -> bytes:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return response.read()
    except urllib.error.HTTPError as err:
        detail = ""
        try:
            detail = err.read().decode("utf-8", "replace").strip()[:300]
        except Exception:  # noqa: BLE001
            pass
        raise MailError(f"Resend {err.code}: {detail or err.reason}") from err
    except urllib.error.URLError as err:
        raise MailError(str(err)) from err


def send_mail(
    *,
    api_key: str,
    to: str,
    subject: str,
    html: str,
    text: str,
    from_addr: str = DEFAULT_FROM,
    reply_to: str | None = DEFAULT_REPLY_TO,
    idempotency_key: str | None = None,
    timeout_s: float = 15.0,
    http_post: Callable[[str, dict[str, str], bytes, float], bytes] = _http_post_json,
) -> str:
    """Eine transaktionale Mail über die Resend-REST-API verschicken.

    Gibt die Resend-Message-Id zurück. Wirft MailError ohne Key, bei Netzfehler
    oder wenn Resend ablehnt — nie stillschweigend falsch. `idempotency_key`
    (Resend-Header, optional) verhindert eine doppelte Zustellung, falls ein
    Aufruf nach einem Timeout retried wird; wir übergeben dafür das jeweilige
    Verifizierungs-/Reset-Token, das ohnehin pro Versand einmalig ist."""
    if not api_key:
        raise MailError("Kein Resend-API-Key konfiguriert (RESEND_API_KEY leer).")
    payload: dict[str, object] = {
        "from": from_addr,
        "to": [to],
        "subject": subject,
        "html": html,
        "text": text,
    }
    if reply_to:
        payload["reply_to"] = reply_to
    headers = {
        "User-Agent": _USER_AGENT,
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    raw = http_post(_API_URL, headers, json.dumps(payload).encode("utf-8"), timeout_s)
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError) as err:
        body_text = raw.decode("utf-8", "replace")[:300] if isinstance(raw, bytes) else str(raw)
        raise MailError(f"Resend-Antwort kein JSON: {body_text}") from err
    message_id = data.get("id")
    if not message_id:
        raise MailError(f"Resend-Antwort ohne Message-Id: {data!r:.200}")
    return message_id
