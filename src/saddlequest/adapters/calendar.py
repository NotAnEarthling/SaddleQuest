"""Kalender-Adapter: belegte Tage aus einem privaten ICS-Feed lesen (§9).

Wie der Wetter-Adapter: nur diese Datei spricht Netz/Platte, das Parsen des
iCalendar-Textes (`busy_days_from_ics`) ist eine reine Funktion und ohne Netz
testbar. Quelle ist die „geheime" ICS-Adresse, die Google/Apple/Nextcloud pro
Kalender ausgeben (read-only, kein OAuth nötig).

Zweck ist bescheiden: Für die „bester Fahrtag"-Empfehlung wissen, an welchen
der nächsten Tage schlicht keine Zeit zum Fahren ist. Darum kein voller
RFC-5545-Parser — es zählt nur, ob ein Tag *belegt* ist:

* Ein **Ganztags-Termin**, der als „beschäftigt" gilt, sperrt den Tag.
* **Zeit-Termine** summieren sich; ab `min_busy_hours` gilt der Tag als voll.
* **TRANSP:TRANSPARENT** (Geburtstage, Feiertage, „zeigt als frei") und
  **STATUS:CANCELLED** zählen nicht — sonst blockierte jeder Feiertag den Tag.
* Einfache Wiederholungen (`RRULE` DAILY/WEEKLY, auch mit `BYDAY`/`INTERVAL`)
  werden im kleinen Vorschau-Fenster naiv expandiert — wöchentliche Termine
  (Arbeit, Vereinstraining) sind genau die, die Fahrtage kosten.

Alles Datums-Bucketing geschieht in **Europe/Berlin**: „welcher Fahrtag" ist ein
lokaler Tag, und der Nutzer sitzt in Deutschland (CLAUDE.md). Das ist eine
bewusste Annahme, kein aus dem Feed gelesener Wert.
"""

from __future__ import annotations

import hashlib
import ipaddress
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo

from ..core.constants import CALENDAR_BUSY_MIN_HOURS

#: Lokale Zeitzone fürs Tag-Bucketing (siehe Modul-Docstring).
LOCAL_TZ: tzinfo = ZoneInfo("Europe/Berlin")

#: So lange gilt eine gecachte Kalender-Kopie als frisch. Termine ändern sich im
#: Tagesverlauf (anders als vergangenes Wetter) — aber die Vorhersage-Leiste
#: muss nicht sekundenaktuell sein. 30 min hält den Feed-Server in Ruhe.
CACHE_TTL_S = 30 * 60

_RETRY_STATUS = (429, 500, 502, 503, 504)
_RETRY_WAIT_S = 3.0
_MAX_ATTEMPTS = 2

#: Obergrenze für den heruntergeladenen Feed [Bytes] — ein Kalender ist Text;
#: alles jenseits davon ist eher ein Angriff als ein Terminkalender.
_MAX_BYTES = 5 * 1024 * 1024

_WEEKDAY_CODES = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


class CalendarError(Exception):
    """Feed nicht abrufbar/nutzbar — der Aufrufer behandelt Kalender best-effort."""


# --- URL-Absicherung (SSRF) ----------------------------------------------------


def is_safe_public_url(url: str) -> bool:
    """True nur für http(s)-URLs, deren Host NICHT auf eine private/lokale IP zeigt.

    Der Nutzer gibt die abzurufende Adresse selbst vor — ohne Schranke ließe sich
    der Server so gegen sein eigenes Innenleben richten (127.0.0.1, der nur lokal
    gebundene DB-Port, Cloud-Metadaten 169.254.169.254). Wir lösen den Host auf
    und lehnen ab, sobald eine Adresse in einem privaten/reservierten Bereich
    liegt. (Rest-Risiko DNS-Rebinding bleibt — für einen Ein-Nutzer-Dienst
    vertretbar; beim Go-Live ließe sich auf die aufgelöste IP „pinnen".)
    """
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https"):
        return False
    host = parts.hostname
    if not host:
        return False
    try:
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80))
    except OSError:
        return False
    for info in infos:
        addr = info[4][0]
        try:
            ip = ipaddress.ip_address(addr.split("%")[0])  # %zone bei IPv6 abtrennen
        except ValueError:
            return False
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return False
    return True


# --- Reines Parsen (ohne Netz testbar) -----------------------------------------


@dataclass(frozen=True)
class _Event:
    """Ein VEVENT, so weit wir es brauchen. `end` ist exklusiv (RFC 5545)."""

    start: datetime  # tz-aware, in LOCAL_TZ
    end: datetime  # tz-aware, in LOCAL_TZ
    all_day: bool


def _unfold(text: str) -> list[str]:
    """RFC-5545-Zeilenentfaltung: Folgezeilen beginnen mit Space/Tab."""
    lines: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _split_prop(line: str) -> tuple[str, dict[str, str], str]:
    """"DTSTART;TZID=Europe/Berlin:2026…" → ("DTSTART", {"TZID": …}, "2026…")."""
    head, _, value = line.partition(":")
    name, *param_parts = head.split(";")
    params: dict[str, str] = {}
    for p in param_parts:
        k, _, v = p.partition("=")
        params[k.upper()] = v
    return name.upper(), params, value


def _parse_dt(value: str, params: dict[str, str]) -> tuple[datetime, bool] | None:
    """ICS-Datum/Zeit → (tz-aware datetime in LOCAL_TZ, all_day?).

    Drei Formen: VALUE=DATE (ganztägig), …Z (UTC), naiv (mit TZID oder floating).
    Nicht deutbare Werte → None (überspringen, nichts erfinden §3).
    """
    value = value.strip()
    if params.get("VALUE") == "DATE" or (len(value) == 8 and "T" not in value):
        try:
            d = datetime.strptime(value, "%Y%m%d").date()
        except ValueError:
            return None
        return datetime(d.year, d.month, d.day, tzinfo=LOCAL_TZ), True
    stamp = value.rstrip("Z")
    try:
        naive = datetime.strptime(stamp, "%Y%m%dT%H%M%S")
    except ValueError:
        try:
            naive = datetime.strptime(stamp, "%Y%m%dT%H%M")
        except ValueError:
            return None
    if value.endswith("Z"):
        src: tzinfo = ZoneInfo("UTC")
    elif params.get("TZID"):
        try:
            src = ZoneInfo(params["TZID"])
        except Exception:
            src = LOCAL_TZ  # unbekannte Zone → lokal deuten, statt zu verwerfen
    else:
        src = LOCAL_TZ  # „floating" Zeit: als lokale Zeit lesen
    return naive.replace(tzinfo=src).astimezone(LOCAL_TZ), False


def _expand_rrule(
    ev: _Event, rrule: str, window_start: date, window_end: date
) -> list[_Event]:
    """Naive Expansion einfacher RRULEs im (kleinen) Vorschau-Fenster.

    Unterstützt FREQ DAILY/WEEKLY mit INTERVAL, COUNT/UNTIL und BYDAY — das deckt
    die üblichen „jeden Werktag / jeden Dienstag"-Termine. Unbekannte Frequenzen
    (MONTHLY/YEARLY) fallen auf das eine Original-Vorkommen zurück, statt falsch
    zu raten. Das Fenster ist wenige Tage groß, darum ist stumpfes Durchzählen
    völlig ausreichend.
    """
    rules: dict[str, str] = {}
    for part in rrule.split(";"):
        k, _, v = part.partition("=")
        rules[k.upper()] = v.upper()
    freq = rules.get("FREQ")
    if freq not in ("DAILY", "WEEKLY"):
        return [ev]

    interval = max(1, int(rules["INTERVAL"])) if rules.get("INTERVAL", "").isdigit() else 1
    count = int(rules["COUNT"]) if rules.get("COUNT", "").isdigit() else None
    until: date | None = None
    if rules.get("UNTIL"):
        parsed = _parse_dt(rules["UNTIL"], {})
        if parsed is not None:
            until = parsed[0].date()
    bydays = [
        _WEEKDAY_CODES[d[-2:]]
        for d in rules.get("BYDAY", "").split(",")
        if d[-2:] in _WEEKDAY_CODES
    ]

    duration = ev.end - ev.start
    out: list[_Event] = []
    emitted = 0
    # Höchstens ~400 Iterationen (ein Jahr Tage/Wochen) — hartes Limit gegen
    # entartete Feeds; das Fenster bricht die Schleife ohnehin viel früher ab.
    step = timedelta(days=interval) if freq == "DAILY" else timedelta(weeks=interval)
    cursor = ev.start
    for _ in range(400):
        if until is not None and cursor.date() > until:
            break
        if count is not None and emitted >= count:
            break
        occurrences = [cursor]
        if freq == "WEEKLY" and bydays:
            week_start = cursor - timedelta(days=cursor.weekday())
            occurrences = [week_start + timedelta(days=wd) for wd in bydays]
        for occ in occurrences:
            if occ < ev.start:
                continue
            emitted += 1
            if count is not None and emitted > count:
                break
            if occ.date() > window_end:
                continue
            if (occ + duration).date() < window_start:
                continue
            out.append(_Event(start=occ, end=occ + duration, all_day=ev.all_day))
        if cursor.date() > window_end and not (count and emitted < count):
            break
        cursor = cursor + step
    return out


def busy_days_from_ics(
    ics_text: str,
    start: date,
    end: date,
    min_busy_hours: float = CALENDAR_BUSY_MIN_HOURS,
) -> set[date]:
    """Reines Parsen: ICS-Text → Menge belegter Tage im Fenster [start, end].

    „Belegt" = ein als beschäftigt geltender Ganztags-Termin ODER Zeit-Termine,
    die an dem Tag zusammen ≥ `min_busy_hours` decken. TRANSPARENT/CANCELLED
    zählen nicht (siehe Modul-Docstring).
    """
    lines = _unfold(ics_text)
    events: list[_Event] = []

    in_event = False
    cur: dict[str, tuple[dict[str, str], str]] = {}
    for line in lines:
        if line == "BEGIN:VEVENT":
            in_event, cur = True, {}
            continue
        if line == "END:VEVENT":
            in_event = False
            evs = _events_from_props(cur, start, end)
            events.extend(evs)
            continue
        if not in_event or ":" not in line:
            continue
        name, params, value = _split_prop(line)
        if name in ("DTSTART", "DTEND", "DURATION", "RRULE", "TRANSP", "STATUS"):
            cur[name] = (params, value)

    # Pro Tag Ganztags-Sperre bzw. summierte Termin-Dauer aufaddieren.
    all_day_busy: set[date] = set()
    timed_seconds: dict[date, float] = {}
    for ev in events:
        if ev.all_day:
            day = ev.start.date()
            last = ev.end.date() - timedelta(days=1)  # DTEND ist exklusiv
            if ev.end <= ev.start:  # kein/leeres DTEND → ein Tag
                last = day
            d = day
            while d <= last:
                if start <= d <= end:
                    all_day_busy.add(d)
                d += timedelta(days=1)
        else:
            _accumulate_timed(ev, start, end, timed_seconds)

    busy = set(all_day_busy)
    threshold_s = min_busy_hours * 3600.0
    for day, secs in timed_seconds.items():
        if secs >= threshold_s:
            busy.add(day)
    return {d for d in busy if start <= d <= end}


def _events_from_props(
    props: dict[str, tuple[dict[str, str], str]],
    window_start: date,
    window_end: date,
) -> list[_Event]:
    """Ein gesammelter VEVENT → 0..n konkrete Vorkommen im Fenster."""
    if "DTSTART" not in props:
        return []
    if props.get("STATUS", ({}, ""))[1].upper() == "CANCELLED":
        return []
    if props.get("TRANSP", ({}, ""))[1].upper() == "TRANSPARENT":
        return []  # „zeigt als frei" (Geburtstage/Feiertage) sperrt nichts

    sp, sv = props["DTSTART"]
    start_parsed = _parse_dt(sv, sp)
    if start_parsed is None:
        return []
    start_dt, all_day = start_parsed

    end_dt: datetime
    if "DTEND" in props:
        ep, evv = props["DTEND"]
        end_parsed = _parse_dt(evv, ep)
        end_dt = end_parsed[0] if end_parsed is not None else start_dt
    elif "DURATION" in props:
        end_dt = start_dt + _parse_duration(props["DURATION"][1])
    elif all_day:
        end_dt = start_dt + timedelta(days=1)  # Ganztags ohne Ende = 1 Tag
    else:
        end_dt = start_dt

    base = _Event(start=start_dt, end=end_dt, all_day=all_day)
    if "RRULE" in props:
        return _expand_rrule(base, props["RRULE"][1], window_start, window_end)
    return [base]


def _parse_duration(value: str) -> timedelta:
    """RFC-5545-Dauer (z. B. „PT1H30M", „P1D", „P1W") → timedelta.

    RFC 5545 kennt in DURATION nur Wochen/Tage/Stunden/Minuten/Sekunden (keine
    Monate/Jahre) — darum ist „M" hier immer Minuten, das „T" braucht es nicht.
    """
    value = value.strip().lstrip("+")
    sign = -1 if value.startswith("-") else 1
    value = value.lstrip("-")
    if not value.startswith("P"):
        return timedelta(0)
    units = {"W": 0, "D": 0, "H": 0, "M": 0, "S": 0}
    num = ""
    for ch in value[1:]:
        if ch == "T":
            continue
        if ch.isdigit():
            num += ch
        elif ch in units and num:
            units[ch] = int(num)
            num = ""
    return sign * timedelta(
        weeks=units["W"],
        days=units["D"],
        hours=units["H"],
        minutes=units["M"],
        seconds=units["S"],
    )


def _accumulate_timed(
    ev: _Event, start: date, end: date, into: dict[date, float]
) -> None:
    """Zeit-Termin (evtl. über Mitternacht) tageweise auf Sekunden aufteilen."""
    if ev.end <= ev.start:
        return
    cursor = ev.start
    while cursor < ev.end:
        day = cursor.date()
        day_end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=LOCAL_TZ)
        chunk_end = min(ev.end, day_end)
        if start <= day <= end:
            into[day] = into.get(day, 0.0) + (chunk_end - cursor).total_seconds()
        cursor = chunk_end


# --- Netz + Platten-Cache ------------------------------------------------------


def _cache_path(cache_dir: Path, url: str) -> Path:
    # Die URL ist geheim → nur ihr Hash landet im Dateinamen, nie der Klartext.
    tag = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return cache_dir / f"calendar_{tag}.ics"


def fetch_ics(
    url: str,
    cache_dir: str | Path,
    timeout_s: float = 20.0,
) -> str:
    """ICS-Text holen, mit kurzlebigem Platten-Cache (CACHE_TTL_S).

    Wirft CalendarError bei unsicherer URL oder Netz-/Größenproblemen — der
    Aufrufer (services) fängt das ab und rechnet den Tag eben ohne Kalender.
    """
    cache_dir = Path(cache_dir)
    cache_file = _cache_path(cache_dir, url)
    if cache_file.exists() and (time.time() - cache_file.stat().st_mtime) < CACHE_TTL_S:
        return cache_file.read_text(encoding="utf-8")

    if not is_safe_public_url(url):
        raise CalendarError("URL zeigt nicht auf eine öffentliche http(s)-Adresse.")

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "saddlequest-dev/0.1 (Kalender-Verfuegbarkeit)"},
    )
    raw = _fetch_with_retry(request, timeout_s)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(raw, encoding="utf-8")
    return raw


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Folgt Weiterleitungen nur zu öffentlichen http(s)-Zielen.

    Ohne diese Schranke prüfte `is_safe_public_url` nur die ERSTE Adresse: Ein
    öffentlicher Server könnte per 302 auf http://backend:8000/… oder den Router
    im Heimnetz des Pi weiterleiten, und urllib folgte brav (SSRF über Redirect).
    """

    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        if not is_safe_public_url(newurl):
            raise CalendarError("Feed leitet auf eine nicht-öffentliche Adresse um.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


#: Eigener Opener: Redirects geprüft, KEIN Proxy aus der Umgebung (die
#: Ziel-IP-Prüfung oben gilt nur, wenn wirklich direkt verbunden wird).
_OPENER = urllib.request.build_opener(_SafeRedirectHandler(), urllib.request.ProxyHandler({}))


def _fetch_with_retry(request: urllib.request.Request, timeout_s: float) -> str:
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            with _OPENER.open(request, timeout=timeout_s) as response:
                data = response.read(_MAX_BYTES + 1)
            if len(data) > _MAX_BYTES:
                raise CalendarError("Kalender-Feed ist unerwartet groß.")
            return data.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as err:
            if err.code not in _RETRY_STATUS or attempt == _MAX_ATTEMPTS:
                raise CalendarError(f"Feed-Server antwortete {err.code}.") from err
            time.sleep(_RETRY_WAIT_S * attempt)
        except (urllib.error.URLError, OSError) as err:
            raise CalendarError(f"Feed nicht erreichbar: {err}") from err
    raise CalendarError("Feed nicht erreichbar.")
