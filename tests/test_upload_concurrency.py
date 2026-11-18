"""Ein laufender Upload darf die App nicht für alle anderen anhalten.

Hintergrund: Der Server läuft mit EINEM Event-Loop (uvicorn, ein Worker auf dem
Pi). Synchrone Arbeit direkt in einem `async def`-Handler — Parsen, Physik,
Overpass-/Höhen-/Wetter-Abfragen mit bis zu 20 s Timeout — hielte diesen Loop
an: Jede andere Anfrage (Login, Karte, /version …) wartete, bis der Upload
fertig ist. Diese Tests simulieren einen langsamen Upload und prüfen, dass eine
parallele Anfrage trotzdem sofort beantwortet wird.
"""

import threading
import time

from fastapi.testclient import TestClient

from saddlequest.api import routes, services
from test_api import (  # noqa: F401  (Fixtures werden über den Namen injiziert)
    _hermetic_network,
    _long_gpx_bytes,
    _register,
    _upload,
    app,
)

#: So lange „rechnet" der simulierte Upload [s].
LANGSAM_S = 1.5


def _parallel_messen(client, langsamer_aufruf):
    """Startet `langsamer_aufruf` im Hintergrund und misst, wie lange eine
    gleichzeitige, billige Anfrage (/version) braucht."""
    gestartet = threading.Event()
    ergebnis = {}

    def _hintergrund():
        gestartet.set()
        ergebnis["resp"] = langsamer_aufruf()

    t = threading.Thread(target=_hintergrund)
    t.start()
    gestartet.wait()
    time.sleep(0.3)  # der langsame Aufruf steckt jetzt sicher in der Arbeit
    t0 = time.monotonic()
    assert client.get("/version").status_code == 200
    dauer = time.monotonic() - t0
    t.join()
    return dauer, ergebnis["resp"]


def test_upload_blockiert_andere_anfragen_nicht(app, monkeypatch):
    echt = services.process_upload

    def _langsam(*args, **kwargs):
        time.sleep(LANGSAM_S)  # steht für Parsen + Netz-Abfragen
        return echt(*args, **kwargs)

    monkeypatch.setattr(services, "process_upload", _langsam)
    with TestClient(app) as client:
        user = _register(client)
        dauer, resp = _parallel_messen(
            client, lambda: _upload(client, user["id"], "fahrt.gpx", _long_gpx_bytes())
        )
    assert resp.status_code == 201, resp.text
    assert dauer < LANGSAM_S / 2, f"/version wartete {dauer:.2f} s auf den Upload"


def test_poi_entdeckung_blockiert_andere_anfragen_nicht(app, monkeypatch):
    def _langsam(*args, **kwargs):
        time.sleep(LANGSAM_S)
        return None  # -> 404, der Inhalt ist hier egal

    monkeypatch.setattr(services, "discover_poi", _langsam)
    with TestClient(app) as client:
        _register(client)
        dauer, resp = _parallel_messen(
            client,
            lambda: client.post("/me/pois/1/discover", data={"lat": "52.0", "lon": "13.0"}),
        )
    assert resp.status_code == 404
    assert dauer < LANGSAM_S / 2, f"/version wartete {dauer:.2f} s auf die Entdeckung"


def test_uploads_werden_nacheinander_verarbeitet(app, monkeypatch):
    """Speicherschutz für den 1-GB-Pi: nie zwei Fahrten gleichzeitig parsen."""
    gleichzeitig = 0
    hoechstens = 0
    lock = threading.Lock()

    def _zaehlend(*args, **kwargs):
        nonlocal gleichzeitig, hoechstens
        with lock:
            gleichzeitig += 1
            hoechstens = max(hoechstens, gleichzeitig)
        time.sleep(0.5)
        with lock:
            gleichzeitig -= 1
        raise ValueError("Test: absichtlich keine Fahrt")

    monkeypatch.setattr(services, "process_upload", _zaehlend)
    with TestClient(app) as client:
        user = _register(client)
        antworten = []
        threads = [
            threading.Thread(
                target=lambda: antworten.append(
                    _upload(client, user["id"], "f.gpx", b"<gpx/>").status_code
                )
            )
            for _ in range(3)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    assert antworten == [422, 422, 422]
    assert hoechstens == 1
    # Das Semaphor ist danach wieder frei (kein Leck bei Fehlern).
    assert routes.rides._UPLOAD_PROCESSING.acquire(blocking=False)
    routes.rides._UPLOAD_PROCESSING.release()
