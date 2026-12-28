"""Pydantic-Schemata der API (Ein-/Ausgabe-Verträge)."""

from __future__ import annotations

import re
import datetime as _dt
from datetime import date, datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator

from ..core.constants import RPE_MAX, RPE_MIN, BikeType, Sex, SkillTree
from .. import cosmetics


#: Erlaubte Nutzernamen: ASCII-Buchstaben, Ziffern, - und _ (Länge prüft Field).
_USERNAME_RE = re.compile(r"[A-Za-z0-9_-]+")


def normalize_email(value: str) -> str:
    """Eine Adresse, eine Schreibweise: getrimmt und klein geschrieben.

    Mailserver behandeln Adressen praktisch case-insensitiv — die DB-Eindeutigkeit
    (`uq_users_email`) aber nicht. Ohne Normalisierung gäbe es `Max@x.de` und
    `max@x.de` als zwei Konten, ein Login mit anderer Schreibweise schlüge fehl,
    und der case-insensitive Admin-Abgleich (saddlequest.admin) sähe beide als
    dieselbe Adresse. Darum wird JEDE eingehende Adresse hier vereinheitlicht."""
    return value.strip().lower()


def _plausible_email(value: str) -> str:
    """Normalisieren + Plausibilität (bewusst keine strenge RFC-Prüfung — die
    bräuchte email-validator als Abhängigkeit; echte Zustellbarkeit klärt die
    Verifizierungs-Mail, adapters/mail.py)."""
    value = normalize_email(value)
    if "@" not in value or value.startswith("@") or value.endswith("@"):
        raise ValueError("Bitte eine gültige E-Mail-Adresse angeben.")
    return value


class VersionOut(BaseModel):
    """Version-/Build-Auskunft der laufenden Instanz (§21, /api/version)."""

    #: Paket-Version aus pyproject (z. B. "0.1.0").
    version: str
    #: Voller Git-Commit-Hash des Deploys, oder "unknown".
    commit: str
    #: Die ersten sieben Stellen des Commits, fürs schnelle Auge.
    commit_short: str
    #: Build-Zeitpunkt (ISO-8601, UTC) des Images, oder "unknown".
    build_time: str


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    rider_weight_kg: float = Field(gt=0, description="Fahrergewicht allein [kg]")
    bike_weight_kg: float = Field(default=10.0, gt=0)
    bike_type: BikeType
    sex: Sex
    birth_year: int = Field(ge=1900, le=2100)
    #: Optionaler Fokus schon beim Anlegen (§12) — der Wunsch ist da, bevor die
    #: erste Fahrt hochgeladen ist. Er wirkt allerdings erst NACH der
    #: Aufnahmeprüfung: Deren Quest ist fix, damit die Einstufung vergleichbar
    #: bleibt (§7). Weglassen ist ausdrücklich erlaubt — niemand muss sich
    #: festlegen, um anzufangen.
    focus: SkillTree | None = None
    #: „Ich fahre ein E-Bike" (§6/§8): Der Motor lässt sich per GPS nicht von den
    #: Beinen trennen, darum bekommen so markierte Fahrten KEINE Watt-Einstufung
    #: (kein erfundener Rang, §3) — Distanz/Tempo/Höhe/Erkundung bleiben, mit
    #: Brustgurt/Powermeter auch ein ehrlicher Score. Vor der ersten Fahrt setzen
    #: (Scores lassen sich später nicht nachrechnen). Die Datei-Angabe erkennt
    #: E-Bikes zusätzlich automatisch (activity.is_ebike_sport).
    is_ebike: bool = False


class RegisterIn(UserCreate):
    """Registrierung (§17): Login-Daten PLUS Profil in einem Schritt.

    Verifizierung läuft asynchron per Mail-Link (adapters/mail.py) NACH der
    Registrierung und blockiert SIE nicht — das Konto entsteht, die Sitzung
    startet sofort. Die weitere NUTZUNG ist seit 08.10.2026 aber Pflicht:
    unbestätigt kommt man nur noch an eine kleine Ausnahmeliste (u. a. erneut
    Mail anfordern, abmelden) — s. api/routes/common.get_current_user. Passwort hier
    im Klartext nur auf dem Weg zum Hash (api/security), es wird nie
    gespeichert oder zurückgegeben."""

    email: str = Field(min_length=3, max_length=254)
    username: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=8, max_length=200)
    #: Wird IGNORIERT: Der Anzeigename ist serverseitig immer der Nutzername
    #: (api/routes/auth.register, Schutz vor Nachahmung). Bleibt optional erlaubt,
    #: damit bestehende Clients, die ihn mitschicken, nicht brechen.
    name: str | None = Field(default=None, max_length=80)
    #: Zustimmungen aus dem Registrierungsformular (Rechtstexte, Gesundheitsdaten
    #: nach Art. 9 DSGVO, Mindestalter 16 / Eltern). Default False, damit alte
    #: Clients nicht brechen — fehlt eine, holt das Frontend sie per Fenster nach.
    accept_terms: bool = False
    health_consent: bool = False
    age_confirmed: bool = False

    @field_validator("email")
    @classmethod
    def _email_hat_at(cls, value: str) -> str:
        return _plausible_email(value)

    @field_validator("username")
    @classmethod
    def _username_sauber(cls, value: str) -> str:
        value = value.strip()
        # NUR ASCII: `str.isalnum()` ließe auch kyrillisches „а" oder griechisches
        # „ο" durch — „NotAnEаrthling" sähe dann exakt aus wie ein vergebener
        # Name, wäre für die DB aber ein anderer (Nachahmung, z. B. des Admins).
        if not _USERNAME_RE.fullmatch(value):
            raise ValueError("Nutzername: nur Buchstaben a–z, Zahlen, - und _.")
        return value


class LoginIn(BaseModel):
    """Anmeldung mit E-Mail ODER Nutzername + Passwort."""

    # Obergrenzen wie bei der Registrierung (E-Mail 254, Passwort 200): Ein
    # längeres Passwort kann es nicht geben — und scrypt soll keine
    # Megabyte-Strings von Unbekannten hashen müssen.
    identifier: str = Field(min_length=1, max_length=254, description="E-Mail oder Nutzername")
    password: str = Field(min_length=1, max_length=200)
    #: „Angemeldet bleiben"-Häkchen: setzt ein dauerhaftes Cookie (Auto-Login),
    #: sonst ein Sitzungs-Cookie (endet beim Schließen des Browsers).
    remember_me: bool = False


class PasswordResetIn(BaseModel):
    """„Passwort vergessen" (§17): nur die Anfrage, verschickt den Link.

    Bewusst NUR die Adresse und keine Auskunft darüber, ob es sie gibt: Wer
    hier eine Fehlermeldung „Konto unbekannt" bekäme, könnte das Formular als
    Verzeichnis benutzen und reihenweise prüfen, wer angemeldet ist. Die Route
    antwortet darum IMMER 204, ob die Adresse existiert oder nicht."""

    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def _normalisiert(cls, value: str) -> str:
        return normalize_email(value)


class PasswordResetConfirmIn(BaseModel):
    """Zweiter Schritt von „Passwort vergessen" (§17): Token aus dem Mail-Link
    plus neues Passwort. Dieselben Passwort-Regeln wie bei der Registrierung."""

    token: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=8, max_length=200)


class EmailVerifyIn(BaseModel):
    """Token aus der Bestätigungs-Mail (Registrierung/erneuter Versand, §17)."""

    token: str = Field(min_length=1, max_length=64)


class UsernameRecoveryIn(BaseModel):
    """„Nutzername vergessen" (§17): schickt den Nutzernamen an die Adresse.

    Kein Token, keine Zustandsänderung — reine Erinnerungs-Mail. Dieselbe
    Anti-Enumeration wie PasswordResetIn: NUR die Adresse, immer 204."""

    email: str = Field(min_length=3, max_length=254)

    @field_validator("email")
    @classmethod
    def _normalisiert(cls, value: str) -> str:
        return normalize_email(value)


class BikeIn(BaseModel):
    """Ein neues Rad für den Stall (§13). Name frei, Typ setzt CdA (Sitzposition),
    is_ebike setzt die Liga (Watt-Unterdrückung ohne Powermeter/HF)."""

    name: str = Field(min_length=1, max_length=80)
    bike_type: BikeType
    bike_weight_kg: float = Field(default=10.0, gt=0)
    is_ebike: bool = False


class BikeUpdateIn(BaseModel):
    """Änderungen an einem Rad. Wirkt wie beim Profil nur nach VORNE: die nächste
    Fahrt wird entsprechend bewertet, alte Fahrten behalten ihre eingefrorenen
    Werte (§8). `is_default` hier setzen macht dieses Rad zum Standard (die anderen
    verlieren es automatisch)."""

    name: str = Field(min_length=1, max_length=80)
    bike_type: BikeType
    bike_weight_kg: float = Field(gt=0)
    is_ebike: bool = False
    is_default: bool = False


class BikeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    bike_type: str
    bike_weight_kg: float
    #: E-Bike? Setzt die Liga: Fahrten damit ohne Powermeter/HF bekommen keinen
    #: Watt-Rang (§6/§8). Orthogonal zum Typ (ein E-Rennrad ist Typ „road").
    is_ebike: bool
    #: Standard-Rad (Upload-Vorbelegung) — genau eines je Nutzer.
    is_default: bool
    #: Aus dem Stall genommen, aber wegen alter Fahrten behalten (§3).
    archived: bool
    #: Rad-Umbau: vollständiger {fach: item_id} (cosmetics.BIKE_SLOTS), Lücken/Müll
    #: aus der DB schon durch den Standard ersetzt.
    look: dict[str, str] = Field(default_factory=dict)

    @field_validator("look", mode="before")
    @classmethod
    def _sanitize_look(cls, v: object) -> dict[str, str]:
        return cosmetics.sanitize_bike_look(v)


class BikeLookIn(BaseModel):
    """Rad-Umbau speichern: {fach: item_id}. Fehlende Fächer = Standard. Ob die Teile
    existieren und dem Nutzer gehören, prüft die Route."""

    look: dict[str, str] = Field(default_factory=dict, max_length=32)


class ConsentIn(BaseModel):
    """Zustimmung nachholen (POST /me/consent) — dieselben drei Häkchen wie bei
    der Registrierung."""

    accept_terms: bool = False
    health_consent: bool = False
    age_confirmed: bool = False


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    #: Login-Kennungen; null bei profil-only Nutzern (interne Anlage).
    email: str | None = None
    #: Wurde die E-Mail per Link bestätigt (adapters/mail.py, §17)? Für sich
    #: allein KEIN Gate — ein ausgenommenes Bestandskonto kann unbestätigt UND
    #: trotzdem nutzbar sein. Reine Anzeige, wie `weight_checkin_due`.
    email_verified: bool = False
    #: Greift das Pflicht-Gate GERADE für dieses Konto (403 bei fast jeder
    #: Route)? Das Frontend prüft DAS fürs Sperrbildschirm, nicht `email_verified`
    #: allein — siehe User.verification_required.
    verification_required: bool = False
    username: str | None = None
    name: str
    rider_weight_kg: float
    #: Wann das Gewicht zuletzt bestätigt wurde; null bei Bestandskonten von
    #: vor dieser Funktion (core/checkin.py, §16).
    rider_weight_updated_at: datetime | None = None
    #: Ist die Gewichts-Bestätigung fällig? KEIN DB-Feld, berechnet (wie
    #: `is_admin`) — reine Anzeige-Hilfe fürs Erinnerungs-Band, kein Gate (§4).
    weight_checkin_due: bool = False
    sex: str
    birth_year: int
    focus: str | None
    #: Der Stall (§13): alle Räder des Nutzers. Radtyp/Gewicht/E-Bike hängen hier,
    #: nicht mehr am Nutzer — ein Nutzer kann mehrere Räder haben und je Fahrt
    #: wechseln. Archivierte Räder bleiben enthalten (die UI blendet sie aus).
    bikes: list[BikeOut] = Field(default_factory=list)
    #: Darf dieser Nutzer die interne Verwaltung (`/door`) sehen? Berechnet aus der
    #: Admin-Allowlist (Server-Umgebung, siehe ``saddlequest.admin``), kein DB-Feld.
    #: Nur ein UI-Hinweis fürs Frontend — die Berechtigung erzwingt der Server bei
    #: JEDEM `/door`-Aufruf erneut (``require_admin``), nicht dieses Feld.
    is_admin: bool = False
    #: „Gold" — weiche Ausdrucks-Währung (§11). Kandiszucker, nie ein Vorteil.
    gold: int = 0
    #: Hat der Nutzer das Willkommens-Tutorial schon gesehen? Das Frontend zeigt
    #: es einmal automatisch, solange False (danach nur noch auf Wunsch).
    tutorial_seen: bool = False
    #: Fehlt die Zustimmung zur aktuellen Fassung der Rechtstexte? Dann zeigt
    #: das Frontend einmal das Zustimmungs-Fenster (User.consent_required).
    consent_required: bool = False
    #: Welcher Fassung zuletzt zugestimmt wurde (null = noch nie).
    terms_version: str | None = None


class ProfileIn(BaseModel):
    """Änderbare FAHRER-Angaben (§16). Radtyp/Gewicht/E-Bike sind seit dem Stall
    (§13) KEINE Profil-Angaben mehr — die liegen je Rad und werden über die
    /me/bikes-Endpunkte geändert. Hier bleibt, was den Fahrer selbst betrifft:

    - Fahrergewicht steckt im Watt-Modell (§8) und greift erst bei der NÄCHSTEN
      Fahrt: Jede Fahrt trägt die beim Upload berechneten Watt, die bleiben.
    - Geschlecht und Geburtsjahr zählen nur fürs Age-Grading (§6), nie fürs
      Watt-Modell. Sie stufen sofort neu ein — genau richtig, wenn ein Tippfehler
      im Geburtsjahr korrigiert wird; der Rang darf ohnehin leben (§6).
    """

    rider_weight_kg: float = Field(gt=0, description="Fahrergewicht allein [kg]")
    sex: Sex
    birth_year: int = Field(ge=1900, le=2100)


class EmailChangeIn(BaseModel):
    """Neue E-Mail (Login-Kennung + späterer Wiederherstellungskontakt).

    Nur mit dem AKTUELLEN Passwort — wie beim Passwortwechsel. Sonst reichte
    ein gestohlenes Session-Cookie: Adresse auf die eigene umstellen, dann
    „Passwort vergessen" — und das Konto wäre dauerhaft übernommen."""

    email: str = Field(min_length=3, max_length=254)
    current_password: str = Field(min_length=1, max_length=200)

    @field_validator("email")
    @classmethod
    def _plausibel(cls, value: str) -> str:
        return _plausible_email(value)


class PasswordChangeIn(BaseModel):
    """Passwort ändern: das ALTE muss stimmen. Sonst könnte ein offener Tab oder
    ein gestohlenes Session-Cookie das Passwort still übernehmen und den
    rechtmäßigen Besitzer aussperren."""

    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


class FocusIn(BaseModel):
    """Fokus-Deklaration (§12): „Ich will … werden" — None löscht den Fokus."""

    focus: SkillTree | None


class RideOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str | None
    source_format: str
    #: Sportart, wie die Datei sie deklarierte (Rohwert, z. B. "racebike");
    #: null = keine Angabe oder unbekanntes Vokabular, als Rad durchgewunken.
    #: Nicht-Rad wird gar nicht erst verbucht (§3). Bewusst nicht im Spiegel
    #: gezeigt — der Wert dient der Prüfung, ob die Annahme „Unbekanntes ist
    #: Rad" in freier Wildbahn trägt (§21), nicht dem Nutzer.
    sport: str | None
    #: Deklariert als E-Bike (§6/§8)? Abgeleitet aus `sport` (Komoot
    #: "e_racebike", Strava "EBikeRide", "Pedelec"). Solche Fahrten behalten
    #: Distanz/Tempo/Erkundung, aber ohne Powermeter keine Watt-Kennzahlen —
    #: die GPS-Physik kann Motor und Beine nicht trennen.
    is_ebike: bool
    #: Heimtrainer-Fahrt (Zwift, Rolle; core/indoor.py): keine Karte, kein
    #: Wetter, keine Erkundung; `distance_m` ist die virtuelle Trainer-Distanz.
    indoor: bool = False
    #: Das Rad aus dem Stall (§13), mit dem gefahren wurde; null bei Bestands-
    #: fahrten ohne Zuordnung. Die Fahrtenliste zeigt darüber den Radnamen.
    bike_id: int | None = None
    start_time: datetime
    #: Bruttodauer [s]: Ende − Start, inklusive Pausen.
    duration_s: float
    #: Zeit in Bewegung [s] — Netto-Schnitt = distance_m / moving_time_s.
    #: null bei Fahrten von vor der Einführung: Ihre Datei ist gelöscht.
    moving_time_s: float | None
    distance_m: float
    #: Summierte Höhenmeter der Fahrt (core/skills.total_ascent_m). null bei
    #: Fahrten ohne Höhendaten und bei Bestandsfahrten von vor der Einführung.
    #: Wird beim Upload berechnet und lag bisher ungenutzt in der DB — die
    #: Fahrtenliste zeigt sie als eigene Spalte.
    ascent_m: float | None
    #: Höchstgeschwindigkeit [m/s] als bestes 5-Sekunden-Mittel, nicht als roher
    #: Maximalwert (der wäre GPS-Rauschen). null wie oben.
    top_speed_mps: float | None
    best_5min_w: float | None
    best_20min_w: float | None
    best_20min_hr: float | None
    normalized_power_w: float | None
    intensity_factor: float | None
    effort_score: float | None
    rpe: int | None
    #: Watt-Quelle (§15): "power" = Powermeter (Goldstandard), "gps" = Schätzung.
    score_source: str | None
    surface_shares: dict[str, float]
    skill_points: dict[str, float]
    #: Neu befahrener Schotter dieser Fahrt [m] (§10 Typ 4); null ohne OSM-Abgleich.
    new_gravel_m: float | None

    @field_serializer("start_time")
    def _serialize_start_time(self, value: datetime) -> str:
        """Startzeit ehrlich als UTC markieren (§3): Die DB-Spalte ist naives UTC
        (services._naive_utc). Ohne Zonen-Kennung serialisiert Pydantic
        „2026-08-06T09:34:00", und `new Date(...)` im Browser deutet das als
        LOKALzeit — die Fahrt erschiene zwei Stunden zu früh (09:34 statt 11:34
        MESZ). Das „+00:00" sagt dem Client die Wahrheit, der dann selbst nach
        Europe/Berlin umrechnet."""
        aware = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
        return aware.astimezone(timezone.utc).isoformat()


class RideRewardOut(BaseModel):
    """Belohnungs-Karte nach einer Fahrt (§8/§9): was sie gebracht/gekostet hat.

    `xp_earned` = marginaler XP-Beitrag dieser Fahrt (Tages-Cap bereits drin);
    `xp_capped` = das Tageslimit hat gebremst. `mana_before`/`mana_after` (0..1) =
    Frische vor/nach der Fahrt — eine intensive Fahrt senkt das Mana. `leveled_up`
    = diese Fahrt hat ein neues Charakter-Level ausgelöst."""

    xp_earned: float
    effort_score: float | None
    xp_capped: bool
    mana_before: float
    mana_after: float
    level: int
    leveled_up: bool


class TrackRangesOut(BaseModel):
    """Echte Min/Max je Kanal über die VOLLE Fahrt — s. `TrackOut.ranges`."""

    speed: tuple[float, float]
    ele: tuple[float, float] | None = None
    power: tuple[float, float] | None = None
    hr: tuple[int, int] | None = None


class TrackOut(BaseModel):
    """Verdichtete Zeitreihe einer Fahrt für die Detailansicht (Karte + Kurven, §3).

    Parallele Arrays (kompakt, keine wiederholten Schlüssel je Punkt):
    `t`/`lat`/`lon`/`speed` sind immer vollständig, `ele`/`hr`/`power` fehlen
    (null), wenn die Datei den Kanal gar nicht trug. Einzelne null-Werte in
    einem vorhandenen Kanal sind Lücken — die x-Achse (`t`) verrutscht nie.

    `available=false` heißt: Diese Fahrt hat keinen gespeicherten Track — eine
    Bestandsfahrt von vor der Einführung, deren Datei gelöscht ist. Dann sind
    die Arrays leer, und das Frontend zeigt nur die Kennzahlen (§3).
    """

    model_config = ConfigDict(extra="ignore")

    available: bool
    #: Heimtrainer-Fahrt: `lat`/`lon` sind leer (keine Weltposition), Kurven gibt es.
    indoor: bool = False
    #: Zahl der Punkte (= Länge von `t`); 0, wenn kein Track gespeichert ist.
    point_count: int
    #: Sekunden seit Fahrtbeginn — die gemeinsame x-Achse aller Kurven.
    t: list[int] = []
    lat: list[float] = []
    lon: list[float] = []
    #: Tempo [m/s] je Punkt (0 im Stand). Immer vorhanden, wenn ein Track da ist.
    speed: list[float] = []
    #: Höhe [m] je Punkt; null = die Fahrt hatte keine Höhendaten (oder Lücke).
    ele: list[float | None] | None = None
    #: Herzfrequenz [bpm] je Punkt; null = keine (ausreichende) HF-Aufzeichnung.
    hr: list[int | None] | None = None
    #: Ehrliche Watt [W] je Punkt (Powermeter oder Physik-Schätzung); null =
    #: keine ehrliche Serie (E-Bike ohne Powermeter, §8) oder Lücke.
    power: list[float | None] | None = None
    #: Echte Min/Max je Kanal aus der VOLLEN Fahrt (core/track.track_extents),
    #: unabhängig von der Stride-Verdichtung oben — None nur bei Bestandsfahrten
    #: ohne Track. Die Oberfläche beschriftet die Kurven-Achsen damit, nicht mit
    #: Min/Max der (ggf. lückenhafteren) `speed`/`ele`/`hr`/`power`-Arrays
    #: (§3: eine Spanne darf keinen echten Extremwert verschweigen).
    ranges: TrackRangesOut | None = None


class RpeIn(BaseModel):
    """Antwort auf „Wie hart war das?" (§8) — CR10-Skala."""

    rpe: int = Field(ge=RPE_MIN, le=RPE_MAX)


class HistoryPointOut(BaseModel):
    """Ein Punkt der Verlaufskurve (§3/§5) — benannt nach dem BEGINN des Zeitraums.

    Bestandsgrößen (Form, Ermüdung, Mana, Skills) stehen für das ENDE des
    Zeitraums, Flussgrößen (Last, Distanz, Dauer, Fahrten) sind Summen darüber,
    `best_20min_w` ist das Maximum darin.
    """

    day: date
    #: Form: träger 42-Tage-Schnitt der Belastung. Zerfällt bei Pausen (§9).
    fitness: float
    #: Ermüdung: schneller 7-Tage-Schnitt.
    fatigue: float
    #: Frische als Anteil 0..1 — die einzige Form, in der sie sichtbar ist (§9).
    mana: float
    #: Kumulierte Skillpunkte je Tree bis Zeitraum-Ende; steigen nur (§5/§11).
    skills: dict[str, float]
    #: Summe der Effort-Scores im Zeitraum.
    load: float
    distance_m: float
    duration_s: float
    ride_count: int
    #: Zeit in Bewegung im Zeitraum [s] — ohne Ampeln und Pausen.
    moving_time_s: float
    #: Beste 20-Min-Leistung IM Zeitraum [W]; null ohne Fahrt ab 20 Minuten.
    #: Bewusst nicht die „Schwelle" aus dem Status: Die ist das Maximum über
    #: alle Fahrten je — ein Höchststand, der nie fällt, und als Zeitreihe
    #: darum eine Lüge. Dieser Wert darf fallen (§3). Zeigt die KAPAZITÄT.
    best_20min_w: float | None
    #: Höchste Spitze im Zeitraum [m/s] — bestes 5-Sekunden-Mittel, nicht der
    #: rohe Maximalwert (der wäre GPS-Rauschen). null bei Fahrten von vor der
    #: Einführung: deren Datei ist gelöscht, das lässt sich nicht nachholen.
    top_speed_mps: float | None
    #: Netto-Schnitt im Zeitraum [m/s]: Strecke ÷ Bewegungszeit. null wie oben.
    avg_speed_mps: float | None
    #: Mittlere Normalized Power der Fahrten im Zeitraum [W]. Zeigt die
    #: INTENSITÄT („wie hart"), nicht die Kapazität („wie stark") — dafür ist
    #: best_20min_w da. null, wenn keine Fahrt Watt hergab.
    normalized_power_w: float | None


class HistoryOut(BaseModel):
    """Verlauf über Wochen, Monate oder Jahre."""

    #: Gewähltes Zeitfenster: "weeks" | "months" | "years".
    span: str
    #: Verdichtung, die dazu gehört: "day" | "week" | "month".
    bucket: str
    points: list[HistoryPointOut]


class QuestOut(BaseModel):
    """Tages-Quest (§9/§10): Spielsprache außen, Trainingsziel im workout-Feld."""

    model_config = ConfigDict(from_attributes=True)

    quest_type: str
    title: str
    narrative: str
    workout: str
    duration_min: int | None
    intervals: tuple[int, int] | None
    reason: str
    #: i18n-Vertrag (Block B): Schlüssel + Zahlen; das Frontend rendert daraus den
    #: Text und nutzt die deutschen Felder oben nur als Fallback.
    title_key: str = ""
    narrative_key: str = ""
    workout_key: str = ""
    reason_key: str = ""
    params: dict[str, int | str | bool] = Field(default_factory=dict)


class WeeklyQuestOut(BaseModel):
    title: str
    narrative: str
    rides_target: int
    hard_rides_target: int
    rides_done: int
    hard_rides_done: int
    title_key: str = ""
    narrative_key: str = ""
    params: dict[str, int | str | bool] = Field(default_factory=dict)


class ExplorationOut(BaseModel):
    """Erkundungs-Quest (§10 Typ 4): immer offen, leistungsunabhängig (additiv,
    nicht im Tages-Slot). Plus Fortschritt: entdeckte Zellen + letzter Fund."""

    quest: QuestOut
    #: Anzahl schon befahrener Gravel-Rasterzellen (Entdecker-Stolz).
    explored_cell_count: int
    #: Neu befahrener Schotter der letzten OSM-Fahrt [m]; null ohne solche Fahrt.
    last_new_gravel_m: float | None
    #: Hat die letzte OSM-Fahrt die Schwelle geknackt?
    completed: bool


class QuestContextOut(BaseModel):
    """Worauf die Quests heute abgestimmt sind (§9, standortbasiert) — sichtbar
    gemacht, damit die Anpassung nachvollziehbar ist (§3)."""

    #: Gelände am Fahrort: "flach" | "huegelig" | null (unbekannt).
    terrain: str | None
    #: Woher das Gelände stammt: "location" (Höhen-Relief am Ort) |
    #: "history" (aus den letzten Fahrten) | null.
    terrain_source: str | None
    #: Woher der Ort stammt: "gps" (aktueller Standort) |
    #: "last_ride" (letzte Fahrt) | null (kein Ort bekannt).
    location_source: str | None
    #: Weht am Ort heute kräftig Wind? (färbt den Gegenwind-Boss)
    windy: bool


class CampaignGoalOut(BaseModel):
    """Ein Teilziel des aktuellen Kapitels (nachprüfbar, §3)."""

    label: str
    current: float
    target: float
    done: bool


class CampaignChapterBriefOut(BaseModel):
    """Ein Kapitel in Kurzform — fürs Etappen-Band des Kartenpfads."""

    title: str
    kind: str


class ActiveCampaignOut(BaseModel):
    """Der Stand der laufenden Kampagne (§10 Typ 3) — für Kurzband und Seite."""

    campaign_id: str
    title: str
    subtitle: str
    narrative: str
    title_reward: str
    #: Fokus, den die Kampagne für ihre Dauer setzt (SkillTree.value).
    focus: str
    chapter_index: int
    chapter_count: int
    chapter_title: str
    chapter_narrative: str
    #: „Was steckt dahinter" — das Trainingsziel im Klartext (§16).
    chapter_workout: str
    #: "build" | "specific" | "recovery" | "finale".
    chapter_kind: str
    goals: list[CampaignGoalOut]
    #: Fortschritt 0..1 über alle Teilziele.
    fraction: float
    #: Alle Etappen in Kurzform (Titel + Art) für den Kartenpfad.
    chapters: list[CampaignChapterBriefOut]


class RecapMetricsOut(BaseModel):
    """Kern-Kennzahlen eines Monats (§11)."""

    ride_count: int
    distance_km: float
    ascent_m: float
    moving_hours: float
    #: Verdiente XP im Monat, je Tag gedeckelt (§14).
    xp: float


class RecapBestOut(BaseModel):
    """Höhepunkte des Monats — Rekorde gegen dich selbst (§6). null, wenn der
    Monat den Wert nicht hergab (keine Fahrt/keine Watt)."""

    longest_ride_km: float | None
    most_ascent_m: float | None
    best_20min_w: float | None
    top_speed_kmh: float | None


class RecapMilestonesOut(BaseModel):
    """Meilensteine über die reinen Fahrtzahlen hinaus."""

    #: Form-Stufe zu Monatsbeginn/-ende (FormStufe.value) oder null vor der
    #: Einstufung (§7). Unterschied = Aufstieg im Monat.
    stufe_start: str | None
    stufe_end: str | None
    new_pois: int
    #: Titel der in diesem Monat abgeschlossenen Kampagnen (§10 Typ 3).
    completed_campaigns: list[str]


class RecapMonthRef(BaseModel):
    year: int
    month: int


class RecapOut(BaseModel):
    """Monats-Rückblick (§11): der Monat in Zahlen, plus wählbare Monate."""

    year: int
    month: int
    #: Hatte der Monat überhaupt eine Fahrt? Sonst zeigt die UI „nichts gefahren".
    has_rides: bool
    metrics: RecapMetricsOut
    previous: RecapMetricsOut
    best: RecapBestOut
    milestones: RecapMilestonesOut
    #: Alle Monate mit Fahrten (neueste zuerst) — Grundlage des Umschalters.
    available_months: list[RecapMonthRef]


class WeekQuestBriefOut(BaseModel):
    quest_type: str
    title: str
    title_key: str = ""
    workout: str
    workout_key: str = ""
    params: dict[str, int | str | bool] = {}


class WeekDayOut(BaseModel):
    day: date
    #: "past" | "today" | "planned" (Vorschau, rechnet sich nach jeder Fahrt neu)
    status: Literal["past", "today", "planned"]
    #: Geplante Quest oder null = Ruhetag / nichts geplant.
    quest: WeekQuestBriefOut | None
    planned_min: int
    ridden_min: int
    ridden_hard: bool


class WeekPlanOut(BaseModel):
    """Wochenvorschau mit Soll/Ist (core/week_plan)."""

    monday: date
    planned_min: int
    ridden_min: int
    rides_target: int
    rides_done: int
    hard_target: int
    hard_done: int
    days: list[WeekDayOut]


class WorkoutExportOut(BaseModel):
    """Kann die Tagesquest als Workout aufs Radgerät? (core/workout)

    `targets`: angebotene FIT-Zielbereiche, das erste ist die Empfehlung
    ("power" nur mit Powermeter-Fahrten, "hr" nur mit bekannter Schwellen-HF,
    "none" = nur Zeiten). `total_min`: Gesamtdauer des Workouts."""

    #: Dateiformate; "erg" (Watt) nur mit gemessener FTP.
    formats: list[Literal["fit", "zwo", "mrc", "erg"]] = ["fit", "zwo", "mrc"]
    targets: list[Literal["power", "hr", "none"]]
    default_target: Literal["power", "hr", "none"]
    total_min: int
    #: intervals.icu verbunden? Dann kann die App die Quest dorthin senden.
    intervals_connected: bool = False


class WorkoutExportIn(BaseModel):
    """Workout-Datei der heutigen Quest anfordern. `title` = der in der App
    angezeigte (übersetzte) Quest-Titel, `lang` = App-Sprache für die Schrittnamen."""

    format: Literal["fit", "zwo", "mrc", "erg"]
    target: Literal["power", "hr", "none"] = "none"
    title: str = Field(default="", max_length=80)
    lang: str = Field(default="de", max_length=12)


class IntervalsConnectIn(BaseModel):
    """intervals.icu verbinden: persönlicher API-Schlüssel (Einstellungen →
    Developer Settings). Wird geprüft und nie zurückgegeben."""

    api_key: str = Field(min_length=8, max_length=128)

    @field_validator("api_key")
    @classmethod
    def _strip(cls, value: str) -> str:
        v = value.strip()
        if not v or any(c.isspace() for c in v):
            raise ValueError("Der API-Schlüssel enthält Leerzeichen.")
        return v


class IntervalsStatusOut(BaseModel):
    connected: bool
    #: Name des intervals.icu-Athleten (nur direkt nach dem Verbinden).
    athlete: str | None = None


class WorkoutPushIn(BaseModel):
    """Tagesquest an intervals.icu senden; Felder wie beim Datei-Export."""

    target: Literal["power", "hr", "none"] = "power"
    title: str = Field(default="", max_length=80)
    lang: str = Field(default="de", max_length=12)


class WorkoutTokenOut(BaseModel):
    token: str
    filename: str


class QuestSwapOut(BaseModel):
    """Quest-Tausch: gewählte Variante (null = Vorschlag der Engine) + Optionen."""

    kind: Literal["shorter", "easier", "longer"] | None = None
    options: list[Literal["shorter", "easier", "longer"]] = []


class QuestSwapIn(BaseModel):
    kind: Literal["shorter", "easier", "longer", "reset"]


class QuestsOut(BaseModel):
    daily: QuestOut
    #: Ist die Tages-Quest durch die heutigen Fahrten erfüllt (§10 „verifizierbar")?
    #: Das Frontend zeigt dann „erledigt ✓" und den Ruhe-Hinweis (§3.4), statt weiter
    #: zur selben Einheit zu drängen.
    daily_done: bool = False
    #: Worauf „erledigt" beruht: "measured" (Zone mit Watt/Puls echt geprüft),
    #: "estimated" (Näherung ohne Messdaten, reine GPS-Fahrt) oder null (nicht
    #: erledigt / Quest ohne Zonenbezug). Das Frontend kennzeichnet "estimated".
    daily_done_basis: Literal["measured", "estimated"] | None = None
    #: Quest-Tausch (kürzer/leichter/länger) oder null (vor der Einstufung,
    #: Widget-Feed). Optionen sind leer, sobald die Quest erledigt ist.
    swap: QuestSwapOut | None = None
    weekly: WeeklyQuestOut | None
    #: Wochenvorschau (Soll/Ist) oder null vor der Aufnahmeprüfung.
    week: WeekPlanOut | None = None
    exploration: ExplorationOut | None
    context: QuestContextOut
    #: Aktive Kampagne (§10 Typ 3) oder null. Das Frontend zeigt daraus das
    #: Kurzband über den Tages-Quests.
    campaign: ActiveCampaignOut | None
    #: Saisonziel mit heutiger Phase oder null (keins gesetzt / vorbei).
    goal: SeasonGoalOut | None = None
    #: Zeitbudget [h pro Woche] oder null.
    weekly_hours: float | None = None
    #: Wartungs-Quests aus der Werkstatt (max. 3 fällige, Sicherheit zuerst) oder
    #: null vor der Aufnahmeprüfung. Form: services.maintenance.due_overview.
    maintenance: dict | None = None
    #: Workout-Export der Tagesquest oder null (Quest ohne feste Einheit).
    workout_export: WorkoutExportOut | None = None


class CampaignCatalogItemOut(BaseModel):
    id: str
    title: str
    subtitle: str
    focus: str
    narrative: str
    title_reward: str
    chapter_count: int


class CampaignRecordOut(BaseModel):
    campaign_id: str
    title: str
    completed_at: str


class CampaignsOverviewOut(BaseModel):
    """Kampagnen-Seite: aktiver Stand + Katalog + Vorschlag + Chronik (§10 Typ 3)."""

    active: ActiveCampaignOut | None
    #: Vorgeschlagene Kampagne (passend zu Fokus/Revier).
    suggested_id: str
    catalog: list[CampaignCatalogItemOut]
    #: Hall of Fame: abgeschlossene Kampagnen, neueste zuerst.
    chronik: list[CampaignRecordOut]


class CampaignStartIn(BaseModel):
    campaign_id: str


class StatusOut(BaseModel):
    """Der Spiegel in Zahlen: beide Achsen (§5) plus Formkurve (§6/§9)."""

    ride_count: int
    ftp_w: float | None
    #: Schwellen-Herzfrequenz [bpm] (§15); None ohne HF-Aufzeichnung.
    lthr_bpm: float | None
    wkg_age_graded: float | None
    form_stufe: str | None
    #: Unterstufe (§6): 3 = III (Einstieg) … 1 = I; dazu Form-XP-Balken 0–1.
    form_division: int | None
    form_progress: float | None
    fitness: float | None
    fatigue: float | None
    freshness: float | None
    #: Mana als Anteil 0..1 — die einzige Form, in der die Frische dem Nutzer
    #: gezeigt wird (§9). Bezug ist die eigene Form, nicht eine feste Skala (§3).
    mana: float | None
    #: Zieht die Übertrainings-Bremse (Gate 1) heute an? Dieselbe Wahrheit wie die
    #: Quest. Nur dann darf der Spiegel „Rast" kommandieren — sonst ist niedriges
    #: Mana bloß Info (Einschwingen/geringe Form), kein Widerspruch zum Boss (§9).
    recovery_advised: bool = False
    # Permanente Achse (§5): Level sinkt nie, XP nur durch echtes Fahren (§11).
    level: int
    total_xp: float
    xp_into_level: float
    xp_for_next_level: float
    #: RPE-Kalibrier-Faktor der Coaching-Last (§8); 1,0 = neutral/zu wenig Daten.
    rpe_calibration: float
    #: True, solange die Historie kürzer ist als die Form-Zeitkonstante (42 d):
    #: Form und Mana schwingen sich noch ein und lesen sich strukturell zu
    #: niedrig. Der Spiegel erklärt das ehrlich, statt die Zahl zu schönen (§3).
    form_ramp_up: bool
    #: Auto-Skilling (§12): Gesamt-Skillpunkte je Tree. GEMESSEN, nicht
    #: gewählt — Punkte fließen dahin, wo echte Arbeit erbracht wurde.
    skills: dict[str, float]
    #: Erklärter Fokus (§12) — der Wunsch, nicht die Messung. Lenkt nur, welche
    #: Quests kommen, nie das Auto-Skilling. null = nicht festgelegt.
    focus: str | None
    #: Vorschlag, wohin die Arbeit bisher floss — damit statt eines leeren
    #: Formulars etwas dasteht. Beobachtung, keine Vorschrift; null, solange
    #: es nichts zu beobachten gibt.
    suggested_focus: str | None
    #: Abgeleitetes Revier (§9 Gelände-Boss): "flach" | "huegelig". null =
    #: unbekannt (nur Bestandsfahrten ohne Höhendaten). Bestimmt, ob der harte
    #: Slot „am Anstieg" oder „gegen den Wind" heißt.
    terrain: str | None
    #: Median-Höhenmeter je km, auf denen das Revier beruht — macht die
    #: Ableitung nachprüfbar (§3). null wie oben.
    terrain_median_m_per_km: float | None
    #: Anzahl Fahrten MIT Höhendaten, aus denen das Revier stammt (≤ 10).
    #: 0 = noch keine — dann ist terrain null.
    terrain_sample_size: int
    #: Wöchentliche Verfügbarkeit (§9): 7 Flags Mo…So. Immer voll besetzt —
    #: „nicht gesetzt" liefert der Server als „jeden Tag frei" ([true]*7).
    availability: list[bool]
    #: Ob eine Kalender-ICS-Adresse hinterlegt ist (§9). Nur der Zustand — die
    #: geheime URL selbst gibt der Server nie zurück.
    calendar_connected: bool
    #: E-Bike-Explorer (§13): kein Watt-Fitness-Rang, aber echte Progression aus
    #: Fahrzeit. Der Spiegel zeigt „Entdecker" statt „noch nicht eingestuft".
    is_ebike: bool = False
    #: Aufnahmeprüfung bestanden? Muskelrad über die Schwelle, E-Bike über die
    #: Dauer (3× ≥20 Min). Der Onboarding-Guard im Frontend hängt daran.
    onboarding_done: bool = False


class SeasonGoalIn(BaseModel):
    """Saisonziel setzen (core/season_goal): Name, Datum, Art."""

    name: str = Field(min_length=1, max_length=80)
    date: _dt.date
    kind: Literal["race", "climb", "tour"]


class SeasonGoalOut(BaseModel):
    name: str
    date: _dt.date
    kind: Literal["race", "climb", "tour"]
    #: Phase am heutigen Tag: base | build | recovery | taper | event
    phase: Literal["base", "build", "recovery", "taper", "event"] | None = None
    days_left: int


class WeeklyHoursIn(BaseModel):
    """Zeitbudget pro Woche [h]; null löscht es."""

    hours: float | None = Field(default=None, ge=1, le=40)


class AvailabilityIn(BaseModel):
    """Wöchentliche Verfügbarkeit setzen: genau 7 Flags Mo…So."""

    days: list[bool]

    @field_validator("days")
    @classmethod
    def _sieben(cls, value: list[bool]) -> list[bool]:
        if len(value) != 7:
            raise ValueError("Genau 7 Werte erwartet (Montag bis Sonntag).")
        return value


class AvailabilityOut(BaseModel):
    days: list[bool]


class CalendarIn(BaseModel):
    """Kalender verbinden (§9): die read-only ICS-Adresse eines Kalenders."""

    ics_url: str

    @field_validator("ics_url")
    @classmethod
    def _http_url(cls, value: str) -> str:
        v = value.strip()
        # webcal:// ist verbreitet (Apple) — es ist http(s) im Tarnmantel.
        if v.startswith("webcal://"):
            v = "https://" + v[len("webcal://") :]
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("Bitte eine http(s)- oder webcal-Adresse angeben.")
        if len(v) > 2048:
            raise ValueError("Adresse ist zu lang.")
        return v


class CalendarOut(BaseModel):
    """Nur der Verbunden-Zustand — nie die (geheime) URL selbst."""

    connected: bool


class PoiOut(BaseModel):
    """Ein POI auf der Entdecker-Karte (§10.1), aus Sicht des angemeldeten Nutzers.

    Fog of War: `name` ist nur gesetzt, wenn der Nutzer den Punkt schon entdeckt
    hat (oder ihn selbst angelegt hat) — unentdeckte OSM-Punkte bleiben ein
    Mystery-Marker mit Kategorie-Icon, aber ohne Namen. `has_photo` sagt, ob es
    zu DIESER Entdeckung ein Trophäen-Foto gibt."""

    id: int
    source: str  # "osm" | "custom"
    category: str
    latitude_deg: float
    longitude_deg: float
    discovered: bool
    name: str | None = None
    has_photo: bool = False


class PoiCreateIn(BaseModel):
    """Ein eigener POI (§10.1, hybride Quelle) — von Hand ergänzter Lieblingspunkt."""

    category: str = Field(min_length=1, max_length=32)
    name: str | None = Field(default=None, max_length=200)
    latitude_deg: float = Field(ge=-90, le=90)
    longitude_deg: float = Field(ge=-180, le=180)


class AreasOut(BaseModel):
    """Aufgedeckte Erkundungs-Felder im Kartenausschnitt (§10.1).

    `zoom` ist die Rasterstufe (AREA_TILE_ZOOM), `tiles` die (x, y)-Kacheln, die
    der Nutzer schon erkundet hat — das Frontend legt Grau über alle ANDEREN
    Felder im Ausschnitt. `total` ist die GESAMTzahl aufgedeckter Felder (nicht nur
    im Ausschnitt) — die zeigt die Karte im Titel."""

    zoom: int
    tiles: list[tuple[int, int]]
    #: Gesamtzahl aller aufgedeckten Felder des Nutzers (unabhängig vom Ausschnitt).
    total: int = 0


class RouteSuggestIn(BaseModel):
    """Anfrage für eine automatische Quest-Route (§10.2).

    `start_lat`/`start_lon` = Startpunkt (i. d. R. der Spieler-Standort).
    Zwei Wege zur Ziellänge, genau EINER wird gebraucht:
    - `target_km` = gewünschte Distanz direkt (hat Vorrang), oder
    - `minutes` = Ziel-Fahrzeit → Distanz = Dauer × Ø-Tempo.
    `intensity` (easy/moderate/hard) ist nur ein Label im GPX-Namen (die Distanz
    ist intensitäts-unabhängig)."""

    start_lat: float
    start_lon: float
    #: Ziel-Fahrzeit [min] — genutzt, wenn kein `target_km` gesetzt ist.
    minutes: float | None = Field(default=None, gt=0, le=1440)
    #: Ziel-Distanz [km] direkt — hat Vorrang vor `minutes`.
    target_km: float | None = Field(default=None, gt=0, le=300)
    intensity: str = "easy"


class RouteSuggestOut(BaseModel):
    """Fertige Routen-Empfehlung (§10.2).

    `coords` = wege-folgende Linie als (lat, lon) fürs Zeichnen; `gpx` = derselbe
    Track als GPX-1.1 für den Radcomputer. Die Eckdaten kommen aus BRouter
    (`length_km`, `duration_min`); `target_km` ist die aus dem Tempo abgeleitete
    Ziellänge. `poi_count` = eingebaute POI-Zwischenziele, `unexplored_count` =
    angesteuerte Neuland-Felder (Bias durch unerkundetes Terrain, §10.2)."""

    coords: list[tuple[float, float]]
    length_km: float
    duration_min: float
    target_km: float
    poi_count: int
    unexplored_count: int = 0
    gpx: str


class GeoResultOut(BaseModel):
    """Ein Geocoding-Treffer (Navigation, §10.2): Name, volle Bezeichnung, Ort."""

    name: str
    label: str
    lat: float
    lon: float


class RouteToIn(BaseModel):
    """Navigations-Anfrage: von Start zu einem gewählten Ziel (§10.2)."""

    start_lat: float
    start_lon: float
    dest_lat: float
    dest_lon: float
    dest_name: str = ""


class RouteToOut(BaseModel):
    """Fertige Navigations-Route (§10.2): Geometrie, Eckdaten, Zielname, GPX."""

    coords: list[tuple[float, float]]
    length_km: float
    duration_min: float
    dest_name: str
    gpx: str


class AppUpdateOut(BaseModel):
    """Antwort des In-App-Updaters (Android-Stufe 3).

    ``available`` = es gibt eine neuere, installierbare APK. Nur dann tragen
    ``token`` (kurzlebig, für den Download über den Pi) und ``apk_name`` einen Wert.
    ``latest`` steht auch mit, wenn kein Update nötig ist (zur Anzeige „aktuell").
    Ist das Feature aus (kein Token auf dem Server) oder gibt es kein Release,
    kommt schlicht ``available=false`` — die App bietet dann nichts an."""

    available: bool
    latest: str | None = None
    notes: str | None = None
    token: str | None = None
    apk_name: str | None = None


class AchievementOut(BaseModel):
    """Ein Abzeichen aus Sicht des Nutzers (§11): Wert, erreichte Stufe, Fortschritt.

    `tier` = null (noch nicht Bronze) | "bronze" … "diamant". `next_threshold` =
    null bei Diamant (dann läuft der Wert weiter, ohne Aufstieg). `thresholds`
    trägt alle fünf Stufengrenzen für die Anzeige."""

    id: str
    name: str
    description: str
    group: str
    unit: str
    value: float
    tier: str | None
    next_threshold: float | None
    progress: float
    thresholds: list[float]


class CampaignTitleOut(BaseModel):
    """Ein per Kampagne verdienter Titel (§10 Typ 3), zusammen mit den Abzeichen
    angezeigt. Anders als die 5-Stufen-Abzeichen ist das hier stapelbar: `count`
    zählt, wie oft die Kampagne komplett durchlaufen wurde (jeder Abschluss ein
    eigener CampaignRecord) — ehrlich verdient, kein Deckel."""

    campaign_id: str
    campaign_title: str
    title_reward: str
    count: int
    last_completed_at: str


class WeatherBackfillOut(BaseModel):
    """Ergebnis des Wetter-Nachladens (§11): wie viele Fahrten aktualisiert/übersprungen."""

    updated: int
    skipped: int


class ForecastDayOut(BaseModel):
    """Radwetter eines Tages (§9/§11): Vorhersage + Fahrbarkeits-Ampel.

    `rating`: "good" | "ok" | "bad" (🟢/🟡/🔴), `score` 0..100."""

    date: str
    weather_code: int
    temp_max_c: float | None
    temp_min_c: float | None
    precip_mm: float | None
    wind_max_ms: float | None
    score: int
    rating: str
    #: An diesem Tag sperren Kalender-Termine das Fahren (§9). False, wenn kein
    #: Kalender verbunden ist oder der Tag frei ist.
    calendar_busy: bool = False


class DiscoveryResultOut(BaseModel):
    """Ergebnis eines Live-Check-ins (§10.1).

    `within` = die Entdeckung zählt (frisch entdeckt ODER schon entdeckt);
    `reason` ist der Grund: "ok" | "already" | "too_far" | "accuracy_too_poor".
    `distance_m` ist der serverseitig gerechnete Abstand — die UI kann daraus
    „noch 120 m" machen. `poi` ist der aktualisierte Punkt (bei Erfolg mit Namen)."""

    within: bool
    reason: str
    distance_m: float
    poi: PoiOut


class AdminUserOut(BaseModel):
    """Ein Nutzer in der Verwaltungsliste (`GET /door/users`).

    Bewusst SPARSAM: nur, was ein Admin zum Zuordnen und Zurücksetzen braucht.
    KEIN `password_hash` (der verlässt die Datenbank nie), KEINE geheime
    Kalender-Feed-URL, keine Fahrten-Rohdaten — die Verwaltung ist kein
    Daten-Abfluss. Passwörter sind gehasht und lassen sich nicht anzeigen, nur
    zurücksetzen (§3, Ehrlichkeit über die eigenen Grenzen)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str | None = None
    username: str | None = None
    #: Anlage-Zeitpunkt (kann bei intern angelegten Alt-Nutzern fehlen).
    created_at: datetime | None = None
    #: Anzahl hochgeladener Fahrten — grobe Aktivitäts-Anzeige.
    ride_count: int = 0
    #: Ist dieser Nutzer selbst Admin (steht in der Allowlist)?
    is_admin: bool = False
    #: Gold-Kontostand (§11) — fürs Admin-Vergeben sichtbar.
    gold: int = 0


class TempPasswordOut(BaseModel):
    """Antwort des Admin-Passwort-Resets — das Einweg-Passwort, EINMALIG.

    Der Klartext existiert nur in dieser einen Antwort; gespeichert wird sofort
    nur sein Hash. Der Admin gibt ihn dem Nutzer weiter, der sich damit anmeldet
    und ihn umgehend ändert. Es gibt keinen zweiten Weg, ihn erneut zu sehen —
    ein weiterer Reset erzeugt ein neues."""

    temporary_password: str


# --- Aussehen (§ docs/charakter.md) + Gold (§11) ------------------------------

#: Erlaubte Aussehen-Slots. Bewusst geschlossen: unbekannte Slots werden
#: abgelehnt, damit der gespeicherte Blob nicht wuchert. Hautton/Haare/Augenfarbe/
#: Bart sind bewusst NICHT hier — die gehören zur freien Identität (character.py,
#: CharacterConfig), nicht zur Garderobe. Zwei Quellen für dieselbe Farbe wäre
#: genau die Dopplung, die wir vermeiden wollen.
APPEARANCE_SLOTS = frozenset(
    {
        "figure_base", "brows", "nose", "mouth", "ears",
        "helmet", "glasses", "lens", "top", "bottom", "shoes",
    }
)
#: Gültige Werte des figure_base-Slots (Basis-Silhouette).
FIGURE_BASES = frozenset({"male", "female"})

_TINT_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_ITEM_ID_RE = re.compile(r"^[a-z0-9_-]+$")


class SlotValue(BaseModel):
    """Ein Slot-Wert: gewähltes Teil (`item_id`) + optionale Färbung (`tint`).

    `item_id = None` heißt „keiner" (Helm/Brille/Bart aus) — ein normaler Wert.
    `tint` ist eine Hex-Farbe (#rrggbb): so deckt EIN Teil viele Farben ab, statt
    pro Farbe ein eigenes Item (§ docs/charakter.md, verhindert Katalog-Explosion)."""

    item_id: str | None = Field(default=None, max_length=40)
    tint: str | None = None

    @field_validator("item_id")
    @classmethod
    def _slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not _ITEM_ID_RE.match(value):
            raise ValueError("item_id: nur a–z, 0–9, _ und - erlaubt")
        return value

    @field_validator("tint")
    @classmethod
    def _hex(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _TINT_RE.match(value):
            raise ValueError("tint muss eine Hex-Farbe #rrggbb sein")
        return value.lower()


class AppearanceIn(BaseModel):
    """Gewähltes Aussehen (ERSETZT den gespeicherten Stand). Nur bekannte Slots."""

    slots: dict[str, SlotValue] = Field(default_factory=dict)

    @field_validator("slots")
    @classmethod
    def _known(cls, value: dict[str, SlotValue]) -> dict[str, SlotValue]:
        unknown = set(value) - APPEARANCE_SLOTS
        if unknown:
            raise ValueError(f"Unbekannte Slots: {', '.join(sorted(unknown))}")
        base = value.get("figure_base")
        if base is not None and base.item_id is not None and base.item_id not in FIGURE_BASES:
            raise ValueError("figure_base muss male oder female sein")
        return value


class AppearanceOut(BaseModel):
    """Gespeicherte Slots + der aufgelöste `figure_base` (aus `sex`, falls nicht gesetzt)."""

    slots: dict[str, SlotValue] = Field(default_factory=dict)
    resolved_figure_base: str


class GoldGrantIn(BaseModel):
    """Admin vergibt Gold: `amount` wird auf den Kontostand ADDIERT (darf negativ
    sein, um zu korrigieren). Das Ergebnis wird nie negativ (auf 0 geklemmt)."""

    amount: int = Field(ge=-1_000_000, le=1_000_000)


class CosmeticItemOut(BaseModel):
    """Ein Kosmetik-Teil aus dem Katalog, mit Besitz-Status für diesen Nutzer."""

    id: str
    slot: str
    name: str
    rarity: str
    #: "free" | "earned" | "gold".
    source: str
    #: Preis in Gold (nur source="gold").
    price: int = 0
    #: Ab diesem Level freigeschaltet (nur source="earned").
    unlock_level: int = 0
    #: Besitzt der Nutzer das Teil schon?
    owned: bool = False
    #: Wenn nicht: warum gesperrt — "gold" (kaufbar) oder erspielbar über
    #: "level", "badge" (Abzeichen-Stufe) bzw. "campaign" (Kampagnen-Abschluss).
    locked_reason: str | None = None
    #: Erspielbare Teile: wie man sie bekommt („Ab Level 5", „Abzeichen … in Gold").
    unlock_hint: str | None = None
    #: Rad-Umbau: Palettenfarbe (#rrggbb), Varianten-Name im Rad-Modell, Oberfläche.
    hex: str | None = None
    variant: str | None = None
    finish: str | None = None


class CosmeticsOut(BaseModel):
    """Der Katalog aus Nutzersicht: Kontostand, Level und alle Teile mit Status."""

    gold: int
    level: int
    items: list[CosmeticItemOut] = Field(default_factory=list)


class BuyResultOut(BaseModel):
    """Nach einem Kauf: neuer Gold-Stand + die vollständige Besitz-Liste (gekauft)."""

    gold: int
    unlocked: list[str] = Field(default_factory=list)


# --- Charakter-Identität (§ character.py, Creator 2D v1.0) --------------------
# Die KOSTENLOSE Identitäts-Schicht (Gesicht/Haut/Haare/…), getrennt von der
# Gold-Garderobe oben. Die Validierung gültiger frozen-IDs macht `character.py`
# gegen die eine autoritative Registry — hier ist der Vertrag bewusst schlank
# (ein {parameter: id}-Dict), damit IDs nie doppelt gepflegt werden.


class CharacterIn(BaseModel):
    """Gewählte Identität als {parameter: frozen-ID}-Map (ERSETZT den Stand).

    Inhaltlich geprüft wird gegen die Registry in der Route (unbekannte Parameter
    oder ungültige IDs → 422); hier nur die grobe Form."""

    config: dict[str, str] = Field(default_factory=dict)


class CharacterStateOut(BaseModel):
    """Der gespeicherte Identitäts-Stand: die Config, die abgeleiteten Farben
    (Brauen/Bart = Haarfarbe) und der Default (für „Zurücksetzen")."""

    config: dict[str, str]
    #: Abgeleitete Werte, KEINE eigenen Regler: eyebrow_color, facial_hair_color.
    derived: dict[str, str]
    #: Die neutrale Referenz-Config — das Frontend nutzt sie für „Reset".
    default: dict[str, str]
    #: Wurde die Identität je gespeichert? False → der Editor startet den
    #: Schritt-für-Schritt-Assistenten (erstes Gestalten nach der Registrierung).
    created: bool = False


class CharacterOptionOut(BaseModel):
    """Eine wählbare Option eines Parameters (mit Hex nur bei Farb-Parametern)."""

    id: str
    label: str
    order: int
    hex: str | None = None


class CharacterParamOut(BaseModel):
    """Ein Parameter mit seinen Optionen (die UI wird daraus erzeugt)."""

    key: str
    label: str
    order: int
    default: str
    is_color: bool
    options: list[CharacterOptionOut]


class CharacterCategoryOut(BaseModel):
    """Eine Creator-Kategorie (Character/Hair/Eyes/Nose/Mouth/Chin) mit Parametern."""

    category: str
    params: list[CharacterParamOut]


# --- Community: Freunde (§20 Social-Layer) ------------------------------------


class FriendCodeOut(BaseModel):
    """Der eigene teilbare Freundes-Code (§20). Kanonische Form „SQ-XXXX-XXXX".

    Das Frontend zeigt ihn zum Vorlesen/Kopieren und rendert daraus den QR-Code
    (die App scannt ihn per Kamera). Rotieren gibt einen neuen zurück; der alte
    ist danach nicht mehr auflösbar (Widerruf)."""

    code: str


class FriendRequestIn(BaseModel):
    """Eine Freundschaftsanfrage per Code (§20). Großzügig beim Lesen — Groß-/
    Kleinschreibung, Leerzeichen, Bindestriche und fehlendes Präfix sind egal
    (die inhaltliche Prüfung macht core/social.normalize_friend_code)."""

    code: str = Field(min_length=1, max_length=40)


class PublicRiderMixin(BaseModel):
    """Gemeinsame öffentliche Fahrer-Felder (Beziehungs-ID + minimales Profil).

    Bewusst SPARSAM im ersten Wurf (§3/Privacy): nur die Beziehungs-ID (für
    Bestätigen/Entfernen), die Nutzer-ID und der Anzeigename. Keine E-Mail, kein
    Nutzername, keine Statistiken — abgestufte Statistik-Freigabe kommt als
    eigener Schritt (Sichtbarkeits-Einstellungen)."""

    #: ID der Freundschafts-/Anfrage-Zeile — Adresse für Accept/Delete.
    friendship_id: int
    #: Nutzer-ID des ANDEREN Fahrers (nicht des Abrufenden).
    id: int
    #: Anzeigename des anderen Fahrers.
    name: str


class FriendItemOut(PublicRiderMixin):
    """Ein bestätigter Freund in der Liste (§20)."""


class FriendRequestItemOut(PublicRiderMixin):
    """Eine offene Anfrage (§20) — eingehend (wartet auf mich) oder ausgehend."""

    #: Wann die Anfrage gestellt wurde (UTC-markiert wie RideOut.start_time).
    created_at: datetime

    @field_serializer("created_at")
    def _ser_created_at(self, value: datetime) -> str:
        aware = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
        return aware.astimezone(timezone.utc).isoformat()


class FriendsOverviewOut(BaseModel):
    """Die Freundes-Seite in einem Abruf (§20): bestätigte Freunde + offene
    Anfragen in beide Richtungen. Mutationen geben dieselbe Sicht frisch zurück,
    damit die UI mit einem Aufruf aktuell ist (wie die Kampagnen-Übersicht)."""

    friends: list[FriendItemOut] = Field(default_factory=list)
    #: Andere haben MIR eine Anfrage geschickt — wartet auf meine Bestätigung.
    incoming: list[FriendRequestItemOut] = Field(default_factory=list)
    #: ICH habe angefragt — wartet auf ihre Bestätigung.
    outgoing: list[FriendRequestItemOut] = Field(default_factory=list)


class SendFriendRequestOut(BaseModel):
    """Ergebnis einer gestellten Anfrage (§20).

    `status` = "requested" (Anfrage liegt jetzt vor) oder "accepted" (der andere
    hatte MIR schon geschrieben → sofort befreundet). `name` ist der Anzeigename
    des anderen Fahrers — für die Rückmeldung („Anfrage an … gesendet")."""

    status: str
    name: str


# --- Community Schritt 2: Statistik-Sichtbarkeit + Freund-Statistiken (§20) ----


class StatsVisibilityOut(BaseModel):
    """Was bestätigte Freunde von mir sehen (§20) — je Kategorie ein Schalter,
    vollständig aufgelöst (fehlende Kategorien auf Default). Kategorien:
    profile, activity, exploration, badges, capacity."""

    visibility: dict[str, bool]


class StatsVisibilityIn(BaseModel):
    """Sichtbarkeit (teil-)ändern. Nur bekannte Kategorien wirken; unbekannte
    Schlüssel werden serverseitig verworfen (core/social)."""

    visibility: dict[str, bool] = Field(default_factory=dict)


class FriendProfileStatsOut(BaseModel):
    """Profil-Basis eines Freundes (das „Spiel-Ich")."""

    level: int
    form_stufe: str | None = None
    form_division: int | None = None
    focus: str | None = None
    is_ebike: bool = False


class FriendActivityStatsOut(BaseModel):
    """Aktivität eines Freundes: letzte 7 Tage + aktuelle Fahr-Serie."""

    week_distance_km: float
    week_ascent_m: float
    week_ride_count: int
    streak_days: int


class FriendExplorationStatsOut(BaseModel):
    """Erkundungs-Stand eines Freundes."""

    explored_area_count: int
    discovered_poi_count: int


class FriendCapacityStatsOut(BaseModel):
    """Form/Kapazität eines Freundes (die sensiblen Watt-Zahlen) — nur, wenn er
    diese Kategorie bewusst freigegeben hat."""

    ftp_w: float | None = None
    wkg_age_graded: float | None = None


class FriendStatsOut(BaseModel):
    """Die Statistik eines Freundes (§20). Jede Kategorie ist ``null``, wenn der
    Freund sie NICHT freigegeben hat — die UI zeigt sie dann gar nicht. Sichtbar
    ist immer nur, was der andere teilt (seine Einstellung, nicht meine)."""

    id: int
    name: str
    profile: FriendProfileStatsOut | None = None
    activity: FriendActivityStatsOut | None = None
    exploration: FriendExplorationStatsOut | None = None
    #: Die VOLLE Abzeichen-Liste (wie /me/achievements) — die Profilseite rendert
    #: sie 1:1 wie beim eigenen Spiegel. None, wenn nicht freigegeben.
    badges: list[AchievementOut] | None = None
    capacity: FriendCapacityStatsOut | None = None


# --- Community Schritt 3: geplante gemeinsame Ausfahrten (§20) -----------------


class PlannedRideCreateIn(BaseModel):
    """Eine geplante Ausfahrt anlegen (§20). Der Treffpunkt (`meetup_*`) ist ein
    vom Organisator gewählter öffentlicher Ort; er bestimmt die grobe Region, über
    die eine öffentliche Ausfahrt auffindbar ist. `start_time` als ISO-Datum mit
    Zeitzone. `invite_user_ids` lädt bestätigte Freunde ein (Fremde werden
    serverseitig verworfen)."""

    title: str = Field(min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=500)
    meetup_lat: float = Field(ge=-90, le=90)
    meetup_lon: float = Field(ge=-180, le=180)
    meetup_name: str = Field(min_length=1, max_length=160)
    start_time: datetime
    visibility: str = Field(pattern="^(public|private)$")
    distance_km: float | None = Field(default=None, gt=0, le=1000)
    invite_user_ids: list[int] = Field(default_factory=list, max_length=100)


class RideAttendeeOut(BaseModel):
    """Ein Teilnehmer/Organisator einer Ausfahrt — minimal (id + Name)."""

    id: int
    name: str


class PlannedRideOut(BaseModel):
    """Eine geplante Ausfahrt aus Sicht des Betrachters (§20).

    `my_role` (organizer | joined | invited | none) steuert die Buttons in der UI.
    `attendees` = Organisator + Zusagen; `invited_count` = noch offene Einladungen
    (nur für den Organisator/Beteiligte interessant). Der Treffpunkt kommt mit —
    für öffentliche Ausfahrten ist das der ganze Sinn (wo man sich trifft)."""

    id: int
    title: str
    note: str | None = None
    meetup_lat: float
    meetup_lon: float
    meetup_name: str
    start_time: datetime
    visibility: str
    distance_km: float | None = None
    organizer: RideAttendeeOut
    attendees: list[RideAttendeeOut] = Field(default_factory=list)
    attendee_count: int
    invited_count: int = 0
    my_role: str

    @field_serializer("start_time")
    def _ser_start(self, value: datetime) -> str:
        aware = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
        return aware.astimezone(timezone.utc).isoformat()


class MyPlannedRidesOut(BaseModel):
    """Die eigene Ausfahrten-Übersicht (§20): organisiert, zugesagt, eingeladen."""

    organizing: list[PlannedRideOut] = Field(default_factory=list)
    joined: list[PlannedRideOut] = Field(default_factory=list)
    invited: list[PlannedRideOut] = Field(default_factory=list)


# --- GPX-Export über kurzlebigen Download-Link (§10.2) ------------------------


class GpxStoreIn(BaseModel):
    """Eine fertige GPX-Route zum Abholen hinterlegen (§10.2 Export).

    Die App schickt den im Client erzeugten GPX hierher; der Server gibt einen
    kurzlebigen Token zurück, unter dem der System-Browser die Datei lädt (nativ,
    ohne App-Cookie). `name` wird zum Dateinamen (bereinigt)."""

    gpx: str = Field(min_length=1, max_length=4_000_000)
    name: str = Field(default="route", max_length=80)


class GpxTokenOut(BaseModel):
    """Token für den GPX-Download-Link (kurzlebig)."""

    token: str


# --- Home-Bildschirm-Widget (Opt-in-Feed, 17.12.2026) -------------------------


class WidgetSettingsOut(BaseModel):
    """Eigene Widget-Einstellung: Feed an/aus und ob schon ein Porträt da ist."""

    enabled: bool
    username: str | None
    has_portrait: bool


class WidgetSettingsIn(BaseModel):
    enabled: bool


class WidgetQuestOut(BaseModel):
    """Eine Quest, so knapp wie das Widget sie zeigt."""

    #: "daily" | "weekly" | "exploration" | "campaign"
    kind: str
    title: str
    detail: str
    done: bool
    #: Zähler/Ziel (Wochenfahrten, Kampagnen-Kapitel) oder null.
    count: int | None
    target: int | None


class WidgetFeedOut(BaseModel):
    """Der öffentliche Feed — nur bei eingeschaltetem Widget, ohne Orte/Watt/Gesundheit."""

    username: str | None
    level: int
    xp_into_level: float
    xp_for_next_level: float
    #: Zeitstempel des Porträts (für den Cache-Busting-Parameter) oder null.
    portrait_version: int | None
    quests: list[WidgetQuestOut]


# --- Werkstatt (Konzept 06.12.2026) ----------------------------------------------


class MaintenanceEventIn(BaseModel):
    """Wartung eintragen: Aufgabe + Ergebnis, Datum optional (Default jetzt)."""

    task: Literal["lube", "check", "service", "inspect"]
    result: Literal["ok", "worn_soon", "replaced"] = "ok"
    done_at: datetime | None = None
    note: str | None = Field(default=None, max_length=500)
    #: Nur bei „getauscht": Name/Modell des neuen Teils („KMC X11").
    new_label: str | None = Field(default=None, max_length=80)


class ComponentUpdateIn(BaseModel):
    label: str | None = Field(default=None, max_length=80)
    #: {Aufgabe: {km|hours|months: Wert}}; überschreibt nur die genannten Aufgaben.
    interval_overrides: dict[str, dict[str, float]] | None = None
    reset_intervals: bool = False
    hidden: bool | None = None
    start_offset_km: float | None = Field(default=None, ge=0, le=200_000)
    #: „Später erinnern" für diese Aufgabe (7 Tage keine Quest).
    snooze_task: str | None = None


class ComponentIn(BaseModel):
    kind: str = Field(default="custom", max_length=32)
    label: str | None = Field(default=None, max_length=80)
    interval_km: float | None = Field(default=None, gt=0, le=200_000)
    interval_months: float | None = Field(default=None, gt=0, le=120)
    #: Reifen/Beläge: "front" oder "rear" (Pflicht), sonst leer.
    position: Literal["front", "rear"] | None = None


class ChainLubeIn(BaseModel):
    """Kettenschmierung eines Rads: "oil", "drip_wax", "hot_wax" oder null (keine
    Angabe, zählt wie Öl)."""

    chain_lube: Literal["oil", "drip_wax", "hot_wax"] | None = None


class WorkshopRemindersIn(BaseModel):
    """Werkstatt-Erinnerungen aufs Handy an/aus."""

    enabled: bool


class WorkshopSetupEntryIn(BaseModel):
    component_id: int
    state: Literal["new", "km", "unknown", "absent"]
    km: float | None = Field(default=None, ge=0, le=200_000)


class WorkshopSetupIn(BaseModel):
    entries: list[WorkshopSetupEntryIn]
