"""Reines Parsen des ICS-Kalenders + URL-Absicherung (§9).

Kein Netz: `busy_days_from_ics` und `is_safe_public_url` (bei IP-Literalen) sind
reine Funktionen. Der Netz-Abruf `fetch_ics` selbst wird auf API-Ebene per
Monkeypatch getestet (tests/test_api.py).
"""

from __future__ import annotations

from datetime import date

from saddlequest.adapters.calendar import busy_days_from_ics, is_safe_public_url

# Fenster, in dem wir belegte Tage suchen.
START = date(2026, 7, 1)
END = date(2026, 7, 19)


def _ics(*vevents: str) -> str:
    body = "\n".join(vevents)
    return f"BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//test//EN\n{body}\nEND:VCALENDAR\n"


def _vevent(*lines: str) -> str:
    return "BEGIN:VEVENT\n" + "\n".join(lines) + "\nEND:VEVENT"


# --- Belegte Tage --------------------------------------------------------------


def test_ganztags_termin_sperrt_den_tag():
    ics = _ics(_vevent("DTSTART;VALUE=DATE:20260703", "DTEND;VALUE=DATE:20260704", "SUMMARY:Urlaub"))
    assert busy_days_from_ics(ics, START, END) == {date(2026, 7, 3)}


def test_mehrtaegiger_ganztags_termin_sperrt_alle_tage_exklusiv_ende():
    # DTEND ist exklusiv: 3.–5. belegt, der 6. nicht mehr.
    ics = _ics(_vevent("DTSTART;VALUE=DATE:20260703", "DTEND;VALUE=DATE:20260706"))
    assert busy_days_from_ics(ics, START, END) == {
        date(2026, 7, 3),
        date(2026, 7, 4),
        date(2026, 7, 5),
    }


def test_transparenter_ganztags_termin_zaehlt_nicht():
    # Geburtstage/Feiertage kommen als TRANSP:TRANSPARENT — „zeigt als frei".
    ics = _ics(
        _vevent(
            "DTSTART;VALUE=DATE:20260703",
            "DTEND;VALUE=DATE:20260704",
            "TRANSP:TRANSPARENT",
            "SUMMARY:Geburtstag",
        )
    )
    assert busy_days_from_ics(ics, START, END) == set()


def test_cancelled_termin_zaehlt_nicht():
    ics = _ics(
        _vevent(
            "DTSTART;VALUE=DATE:20260703",
            "DTEND;VALUE=DATE:20260704",
            "STATUS:CANCELLED",
        )
    )
    assert busy_days_from_ics(ics, START, END) == set()


def test_langer_zeittermin_sperrt_kurzer_nicht():
    # 4 h ≥ Schwelle (3 h) → belegt; 1 h darunter → frei.
    lang = _vevent("DTSTART;TZID=Europe/Berlin:20260703T090000", "DTEND;TZID=Europe/Berlin:20260703T130000")
    kurz = _vevent("DTSTART;TZID=Europe/Berlin:20260704T090000", "DTEND;TZID=Europe/Berlin:20260704T100000")
    assert busy_days_from_ics(_ics(lang, kurz), START, END) == {date(2026, 7, 3)}


def test_mehrere_kurze_termine_summieren_sich_ueber_die_schwelle():
    a = _vevent("DTSTART;TZID=Europe/Berlin:20260705T090000", "DTEND;TZID=Europe/Berlin:20260705T110000")
    b = _vevent("DTSTART;TZID=Europe/Berlin:20260705T140000", "DTEND;TZID=Europe/Berlin:20260705T160000")
    # 2 h + 2 h = 4 h ≥ 3 h → Tag belegt.
    assert busy_days_from_ics(_ics(a, b), START, END) == {date(2026, 7, 5)}


def test_utc_zeit_wird_in_lokale_tage_gebucht():
    # 23:00Z–04:00Z überm 1./2. Juli → Berlin (CEST +2) 01:00–06:00 am 2. Juli.
    ev = _vevent("DTSTART:20260701T230000Z", "DTEND:20260702T040000Z")
    assert busy_days_from_ics(_ics(ev), START, END) == {date(2026, 7, 2)}


def test_duration_statt_dtend():
    ev = _vevent("DTSTART;TZID=Europe/Berlin:20260703T090000", "DURATION:PT3H30M")
    assert busy_days_from_ics(_ics(ev), START, END) == {date(2026, 7, 3)}


def test_zeilenentfaltung():
    # Gefaltete Fortsetzungszeile (Space am Anfang) gehört an die Vorzeile.
    ev = "BEGIN:VEVENT\nDTSTART;VALUE=DATE:2026070\n 3\nDTEND;VALUE=DATE:20260704\nEND:VEVENT"
    assert busy_days_from_ics(_ics(ev), START, END) == {date(2026, 7, 3)}


def test_woechentliche_wiederholung_mit_byday():
    ev = _vevent(
        "DTSTART;TZID=Europe/Berlin:20260706T090000",  # Montag
        "DTEND;TZID=Europe/Berlin:20260706T130000",  # 4 h
        "RRULE:FREQ=WEEKLY;BYDAY=MO,WE",
    )
    assert busy_days_from_ics(_ics(ev), START, END) == {
        date(2026, 7, 6),  # Mo
        date(2026, 7, 8),  # Mi
        date(2026, 7, 13),  # Mo
        date(2026, 7, 15),  # Mi
    }


def test_rrule_until_begrenzt():
    ev = _vevent(
        "DTSTART;TZID=Europe/Berlin:20260706T090000",
        "DTEND;TZID=Europe/Berlin:20260706T130000",
        "RRULE:FREQ=WEEKLY;BYDAY=MO;UNTIL=20260707T000000Z",
    )
    # Nur der erste Montag liegt vor UNTIL.
    assert busy_days_from_ics(_ics(ev), START, END) == {date(2026, 7, 6)}


def test_termine_ausserhalb_des_fensters_zaehlen_nicht():
    ev = _vevent("DTSTART;VALUE=DATE:20260725", "DTEND;VALUE=DATE:20260726")
    assert busy_days_from_ics(ev.join(("", "")), START, END) == set()


def test_leerer_kalender_ist_leer():
    assert busy_days_from_ics(_ics(), START, END) == set()


# --- URL-Absicherung (SSRF) ----------------------------------------------------


def test_ssrf_lehnt_loopback_und_private_ab():
    assert not is_safe_public_url("http://127.0.0.1/cal.ics")
    assert not is_safe_public_url("http://10.0.0.5/cal.ics")
    assert not is_safe_public_url("http://192.168.1.10/cal.ics")
    assert not is_safe_public_url("http://169.254.169.254/latest/meta-data")  # Cloud-Metadaten


def test_ssrf_lehnt_fremde_schemata_ab():
    assert not is_safe_public_url("ftp://example.com/cal.ics")
    assert not is_safe_public_url("file:///etc/passwd")
    assert not is_safe_public_url("not-a-url")


def test_ssrf_erlaubt_oeffentliche_adresse():
    # IP-Literal → getaddrinfo ohne Netz; 8.8.8.8 ist öffentlich.
    assert is_safe_public_url("https://8.8.8.8/cal.ics")


# --- SSRF über Weiterleitungen -------------------------------------------------


def test_fetch_ics_folgt_keiner_weiterleitung_ins_interne_netz(tmp_path, monkeypatch):
    """Eine öffentlich aussehende Adresse darf nicht per 302 nach innen zeigen.

    Echter Mini-Server auf Loopback: `/cal.ics` leitet auf `localhost/geheim`
    um. Die Prüfung wird so gepatcht, dass NUR die erste Adresse (127.0.0.1)
    als „öffentlich" gilt — das Redirect-Ziel (localhost) muss abgelehnt werden,
    und der Server darf den Pfad `/geheim` nie zu sehen bekommen."""
    import http.server
    import threading

    import pytest

    from saddlequest.adapters import calendar

    seen: list[str] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            seen.append(self.path)
            if self.path == "/cal.ics":
                self.send_response(302)
                self.send_header("Location", f"http://localhost:{self.server.server_port}/geheim")
                self.end_headers()
            else:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"BEGIN:VCALENDAR\nEND:VCALENDAR\n")

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        monkeypatch.setattr(calendar, "is_safe_public_url", lambda url: "127.0.0.1" in url)
        url = f"http://127.0.0.1:{server.server_port}/cal.ics"
        with pytest.raises(calendar.CalendarError):
            calendar.fetch_ics(url, tmp_path)
    finally:
        server.shutdown()
    assert seen == ["/cal.ics"]
