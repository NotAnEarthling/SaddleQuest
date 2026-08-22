"""Tests für den GitHub-Releases-Adapter (adapters/github_releases.py, Android-Stufe 3).

Versionsvergleich, URL-Bau und Parsing sind rein; fetch_latest_release bekommt den
Netz-Zugriff injiziert — so ist die Updater-Logik ohne echten GitHub-Aufruf prüfbar.
"""

import json

import pytest

from saddlequest.adapters.github_releases import (
    GithubReleaseError,
    build_latest_release_url,
    fetch_latest_release,
    is_newer,
    normalize_version,
    parse_release,
    parse_version,
)


# --- Versionsvergleich -------------------------------------------------------


def test_normalize_streicht_fuehrendes_v():
    assert normalize_version("v1.2.0") == "1.2.0"
    assert normalize_version("V2.0") == "2.0"
    assert normalize_version("  1.4.1 ") == "1.4.1"


def test_parse_version_nimmt_zahlengruppen():
    assert parse_version("1.2.0") == (1, 2, 0)
    assert parse_version("v10.0.3") == (10, 0, 3)


def test_parse_version_muell_ist_null():
    # Kaputt/leer darf nie ein Update vortäuschen.
    assert parse_version("") == (0,)
    assert parse_version("nightly") == (0,)


def test_is_newer_vergleicht_numerisch():
    assert is_newer("1.2.0", "1.1.9")
    assert is_newer("v2.0.0", "1.9.9")
    assert is_newer("1.10.0", "1.9.0")  # nicht lexikografisch!
    assert not is_newer("1.2.0", "1.2.0")
    assert not is_newer("1.1.0", "1.2.0")


def test_url_bau():
    assert build_latest_release_url("owner/repo") == (
        "https://api.github.com/repos/owner/repo/releases/latest"
    )


# --- Parsing -----------------------------------------------------------------


def _release(tag, assets):
    return {"tag_name": tag, "name": f"Release {tag}", "body": "Notizen", "assets": assets}


def test_parse_release_findet_apk():
    data = _release(
        "v1.3.0",
        [
            {"name": "quelle.zip", "url": "https://api/…/1", "size": 10},
            {"name": "saddlequest.apk", "url": "https://api/…/2", "size": 6000000},
        ],
    )
    rel = parse_release(data)
    assert rel.tag == "v1.3.0"
    assert rel.version == "1.3.0"
    assert rel.apk is not None
    assert rel.apk.name == "saddlequest.apk"
    assert rel.apk.api_url == "https://api/…/2"
    assert rel.apk.size == 6000000


def test_parse_release_ohne_apk():
    rel = parse_release(_release("v1.0.0", []))
    assert rel.apk is None
    assert rel.version == "1.0.0"


def test_parse_release_ohne_tag_ist_fehler():
    # „Not Found"-Antwort (noch gar kein Release).
    with pytest.raises(GithubReleaseError):
        parse_release({"message": "Not Found"})


# --- fetch_latest_release (Netz injiziert) -----------------------------------


def test_fetch_latest_release_parst_injizierte_antwort():
    payload = json.dumps(
        _release("v2.1.0", [{"name": "app.apk", "url": "https://api/assets/9", "size": 5}])
    ).encode()
    rel = fetch_latest_release("o/r", "tok", http_get=lambda url, token, t: payload)
    assert rel.version == "2.1.0"
    assert rel.apk is not None and rel.apk.name == "app.apk"


def test_fetch_latest_release_ohne_token_ist_fehler():
    with pytest.raises(GithubReleaseError):
        fetch_latest_release("o/r", "", http_get=lambda url, token, t: b"{}")


def test_fetch_latest_release_nichtjson_ist_fehler():
    with pytest.raises(GithubReleaseError):
        fetch_latest_release("o/r", "tok", http_get=lambda url, token, t: b"<html>oops")
