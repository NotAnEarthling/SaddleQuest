"""Admin-Allowlist — wer die interne Verwaltung (`/door`) sehen darf.

Bewusst **keine** DB-Spalte/Rolle: Die Admin-Menge kommt aus der Umgebung
(`SADDLEQUEST_ADMIN_EMAILS`, komma-getrennt), nicht aus Nutzer-Daten. Das ist
die kleinste sichere Lösung:

- **Kein Bootstrap-Henne-Ei** und keine Migration — der erste Admin steht, sobald
  die Variable gesetzt ist (auf dem Pi via Compose-Umgebung/`.env`).
- **Kleinste Angriffsfläche** (MLP, §17): Niemand kann sich durch einen
  DB-Schreibzugriff oder einen API-Aufruf selbst befördern — Admin ist man nur,
  wenn die *Server-Umgebung* die eigene E-Mail nennt. Ein geleaktes Session-Cookie
  eines normalen Nutzers wird dadurch nie zum Admin-Zugang.

Vergleich case-insensitiv und getrimmt (E-Mails sind es praktisch auch). Die
Variable wird bei *jedem* Aufruf frisch gelesen, nicht beim Import gecacht — so
greift eine Änderung ohne Prozess-Neustart, und Tests können sie pro Fall setzen.
"""

from __future__ import annotations

import os

#: Name der Umgebungsvariable. Wert: komma-getrennte E-Mail-Liste,
#: z. B. ``SADDLEQUEST_ADMIN_EMAILS="ich@example.com, kumpel@example.com"``.
ADMIN_EMAILS_ENV = "SADDLEQUEST_ADMIN_EMAILS"


def admin_emails() -> frozenset[str]:
    """Die aktuelle Admin-Allowlist (klein geschrieben, getrimmt, ohne Leereinträge)."""
    raw = os.environ.get(ADMIN_EMAILS_ENV, "")
    return frozenset(part.strip().lower() for part in raw.split(",") if part.strip())


def is_admin_email(email: str | None) -> bool:
    """True, wenn diese E-Mail in der Allowlist steht. None/leer ist nie Admin."""
    if not email:
        return False
    return email.strip().lower() in admin_emails()
