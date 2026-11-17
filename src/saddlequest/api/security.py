"""Passwort-Hashing und Session-Token — bewusst ohne Fremd-Abhängigkeit.

Passwörter werden mit **scrypt aus der Standardbibliothek** (`hashlib.scrypt`)
gehasht: eine anerkannte, speicher-harte Passwort-KDF. Kein argon2/bcrypt-Paket
nötig — das spart eine ARM-Wheel-Abhängigkeit im Pi-Image und hält die
Angriffsfläche klein (MLP, §17). Klartext-Passwörter verlassen diese Datei nie;
gespeichert wird nur der Hash-String.

Session-Token sind hochentropische Zufallswerte (`secrets`), serverseitig in der
`sessions`-Tabelle gehalten — dadurch echtes Logout (Token löschen) und
kontrollierbare „angemeldet bleiben"-Laufzeit, ohne ein Signatur-Geheimnis.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

# scrypt-Parameter (OWASP-nahe Startwerte). N=2**14 · r=8 · p=1 braucht ~16 MB
# Arbeitsspeicher pro Prüfung — spürbar für Angreifer, tragbar auf dem 1-GB-Pi.
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SALT_BYTES = 16
_KEY_BYTES = 32
#: scrypt braucht ein Speicherlimit ≥ 128·N·r; großzügig gedeckelt.
_MAXMEM = 64 * 1024 * 1024


def hash_password(password: str) -> str:
    """Klartext-Passwort -> selbstbeschreibender Hash-String (mit Salt + Parametern)."""
    salt = secrets.token_bytes(_SALT_BYTES)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_KEY_BYTES,
        maxmem=_MAXMEM,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Prüft ein Passwort gegen den gespeicherten Hash — konstantzeit-vergleichend.

    False (kein Fehler) bei jedem missgebildeten Hash, damit ein Alt-/Fremdformat
    schlicht als „passt nicht" gilt statt die Anmeldung zu sprengen.
    """
    try:
        scheme, n, r, p, salt_hex, hash_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = bytes.fromhex(hash_hex)
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
            maxmem=_MAXMEM,
        )
        return hmac.compare_digest(derived, expected)
    except (ValueError, TypeError):
        return False


def new_session_token() -> str:
    """Undurchschaubares Session-Token (43 URL-sichere Zeichen, ~256 Bit)."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Wie ein Token in der DB steht: SHA-256 (hex, 64 Zeichen), nie im Klartext.

    Cookie bzw. Mail-Link tragen das rohe Token, die DB nur seinen Hash. Wer
    eine Kopie der Datenbank erbeutet (z. B. ein Backup), kann sich damit
    weder als ein angemeldeter Nutzer ausgeben noch einen offenen Reset-Link
    einlösen. Ein schneller Hash genügt hier (anders als bei Passwörtern):
    Die Tokens sind ~256 Bit Zufall, da gibt es nichts zu raten.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


#: Zeichenvorrat fürs Temp-Passwort — bewusst OHNE verwechselbare Zeichen
#: (0/O, 1/l/I), damit ein Admin es fehlerfrei vorlesen/abtippen kann.
_TEMP_PW_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"


def generate_temp_password(length: int = 14) -> str:
    """Kryptografisch zufälliges Einweg-Passwort für den Admin-Reset.

    Nur zum einmaligen Weitergeben gedacht: Der Nutzer meldet sich damit an und
    ändert es sofort über die normale Passwort-Änderung. 14 Zeichen aus einem
    54er-Alphabet ≈ 80 Bit Entropie — reichlich für einen kurzlebigen Zweck.
    """
    return "".join(secrets.choice(_TEMP_PW_ALPHABET) for _ in range(length))
