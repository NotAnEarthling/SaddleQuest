"""SQLAlchemy-Tabellen: Nutzerprofil und verbuchte Fahrten.

Bewusst schmal (MLP): genau die Felder, die Onboarding (§7), Einstufung (§6)
und Formkurve (§9) brauchen. Die Watt-Serien selbst werden nicht gespeichert —
nur die abgeleiteten Kennzahlen; die Rohdatei kann jederzeit neu verrechnet
werden, wenn sich Modell-Konstanten ändern.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    false,
    func,
    text,
    true,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    #: Login-Daten (api/security.py). NULLABLE, weil profil-only angelegte Nutzer
    #: (interne/Test-Anlage via POST /users) keine Credentials tragen — echte
    #: Registrierung (POST /auth/register) setzt alle drei. E-Mail bleibt vorerst
    #: unverifiziert (SMTP/Resend erst zum Go-Live mit echter Domain). Mehrere
    #: NULLs sind unter einem UNIQUE-Index erlaubt.
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    #: Wann die E-Mail-Adresse per Link bestätigt wurde (adapters/mail.py, §17).
    #: NULL = unbestätigt. Für NEUE Konten (verification_exempt=False) ein
    #: echtes Nutzungs-Gate (api/routes/common.get_current_user) UND eine Löschfrist
    #: (db/cleanup.py) — für ausgenommene Bestandskonten reine Anzeige/Courtesy
    #: (z. B. nach einem E-Mail-Wechsel), nie ein Gate.
    email_verified_at: Mapped[datetime | None] = mapped_column(nullable=True)
    #: Ausgenommen von der Pflicht-Verifizierung (Login-Gate UND Lösch-Frist) —
    #: "Alte haben Glück" (Nutzerentscheidung 08.10.2026). Einmalig beim Rollout
    #: für alle zu dem Zeitpunkt bestehenden Konten gesetzt (Migration
    #: 6fe467fb2d5b) und danach NIE wieder verändert — bewusst UNABHÄNGIG von
    #: `email_verified_at` (das ein späterer E-Mail-Wechsel zurücksetzen darf,
    #: ohne dass ein Bestandskonto dadurch plötzlich gesperrt oder gelöscht wird).
    verification_exempt: Mapped[bool] = mapped_column(default=False)
    username: Mapped[str | None] = mapped_column(String(40), nullable=True)
    #: Wann zuletzt eine "Nutzername vergessen"-Mail verschickt wurde (§17).
    #: Reiner Abkühl-Zeitstempel (wie `last_weekly_gold_week` bei Gold) gegen
    #: Spam auf ein fremdes Postfach über den unangemeldeten Endpunkt — NULL =
    #: noch nie angefordert.
    username_recovery_sent_at: Mapped[datetime | None] = mapped_column(nullable=True)
    #: scrypt-Hash (nie Klartext), Format siehe api/security.hash_password.
    password_hash: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(nullable=True)
    #: Teilbarer Freundes-Code (§20 Social-Layer, core/social.py) in kanonischer
    #: Form „SQ-XXXX-XXXX". Der EINZIGE Weg, sich zu befreunden: kein durchsuchbares
    #: Nutzer-Verzeichnis (Privacy, §3) — nur wer diesen Code hat (per Text/QR),
    #: kann eine Anfrage stellen. NULLABLE + lazy: wird beim ersten Abruf erzeugt.
    #: Rotierbar/widerrufbar (neuer Code → alter greift nicht mehr). Mehrere NULLs
    #: sind unter einem UNIQUE-Index erlaubt.
    friend_code: Mapped[str | None] = mapped_column(String(24), nullable=True)
    #: Was bestätigte Freunde von diesem Nutzer sehen (§20 Schritt 2): pro
    #: Statistik-Kategorie (core/social.STATS_CATEGORIES) ein Schalter. NULL/leer =
    #: Standard (core/social.DEFAULT_STATS_VISIBILITY: „Spiel-Ich" an, Watt aus).
    #: Nur die Abweichungen vom Default müssen hier stehen; das Deuten übernimmt
    #: resolve_stats_visibility. Steuert ausschließlich die Freund-Sicht, nie die
    #: eigenen Werte.
    stats_visibility: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=None)
    # Benannte Unique-Constraints (wie Ride): SQLite-Batch-Migrationen verlangen
    # Namen — unbenanntes unique=True bricht dort ("Constraint must have a name").
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        UniqueConstraint("username", name="uq_users_username"),
        UniqueConstraint("friend_code", name="uq_users_friend_code"),
        # Nutzernamen sind OHNE Rücksicht auf Groß-/Kleinschreibung eindeutig:
        # „MaxMuster" und „maxmuster" sind derselbe Name (sonst
        # Verwechslung/Nachahmung, auch beim Login). Gespeichert bleibt die
        # gewählte Schreibweise; die DB erzwingt die Eindeutigkeit selbst
        # (funktionaler Index) — kein Prüf-Rennen in der API.
        Index("uq_users_username_lower", func.lower(text("username")), unique=True),
    )
    name: Mapped[str] = mapped_column(String(80))
    rider_weight_kg: Mapped[float]  # Fahrer allein — für die W/kg-Einstufung (§6)
    #: Wann das Gewicht zuletzt bestätigt wurde (core/checkin.py, §16) — bei
    #: JEDEM Profil-Save neu gesetzt, nicht nur bei geänderter Zahl ("ja, stimmt
    #: noch" zählt als Bestätigung). NULL = Bestandskonto von vor dieser
    #: Funktion; gilt als fällig (core.checkin.weight_checkin_due), keine
    #: falsche Sicherheit vortäuschen (§3).
    rider_weight_updated_at: Mapped[datetime | None] = mapped_column(nullable=True)
    sex: Mapped[str] = mapped_column(String(8))  # Sex.value
    birth_year: Mapped[int]  # fürs Age-Grading; zählt NIE im Watt-Modell (§16)
    #: Fokus-Deklaration (§12): SkillTree.value oder None — lenkt nur die
    #: Quest-Auswahl, nie die Punkte-Vergabe (die bleibt Auto-Skilling).
    focus: Mapped[str | None] = mapped_column(String(16), nullable=True)
    #: Der Stall (§13): Radtyp, Radgewicht und E-Bike-Flag hängen NICHT mehr am
    #: Nutzer, sondern an je einem Bike hier. Ein Nutzer kann Renn- UND E-Bike
    #: haben und je Fahrt wechseln; die gewählte Fahrt entscheidet Physik (Crr/CdA,
    #: Masse) und Liga (E-Bike → Watt unterdrückt, §8). Genau ein Rad trägt
    #: is_default=True (die Vorbelegung beim Upload).
    #: Erkundungs-Historie (§10 Typ 4): schon befahrene Gravel-Rasterzellen als
    #: [lat_idx, lon_idx]-Paare (JSON kennt keine Tupel/Sets). Wächst monoton;
    #: verhindert, dass dieselbe Schotterstraße zweimal als „neu" zählt.
    explored_cells: Mapped[list] = mapped_column(JSON, default=list)
    #: Aufgedeckte Erkundungs-Felder (§10.1, graue Karte) als [x, y]-Slippy-Map-
    #: Kacheln bei AREA_TILE_ZOOM. Wächst monoton (eine Vereinigung, reihenfolge-
    #: unabhängig): ein Feld ist aufgedeckt, sobald eine Position — live oder aus
    #: einer Fahrt — darin lag. Getrennt von explored_cells: anderes Raster
    #: (grobe Felder statt 50-m-Gravel-Zellen), andere Bedeutung.
    explored_areas: Mapped[list] = mapped_column(JSON, default=list)
    #: Wöchentliche Verfügbarkeit (§9): 7 Flags Mo…So, an welchen Wochentagen der
    #: Nutzer fahren kann. Lenkt die „bester Fahrtag"-Empfehlung (nur freie Tage).
    #: Leer = nicht gesetzt → gilt als „jeden Tag frei" (kein Eingriff).
    availability: Mapped[list] = mapped_column(JSON, default=list)
    #: Saisonziel (core/season_goal): ein Ereignis mit Datum (Rennen, Bergtour,
    #: Radreise), auf das die Quests rückwärts hinplanen (Erholungswochen,
    #: Tapering). Alle drei NULL = kein Ziel gesetzt.
    goal_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    goal_date: Mapped[date | None] = mapped_column(nullable=True)
    goal_kind: Mapped[str | None] = mapped_column(String(16), nullable=True)
    #: Zeitbudget [h pro Woche] für die Wochenvorschau; NULL = nicht gesetzt.
    #: Deckelt die Dauer lockerer Einheiten, nie die Gates.
    weekly_hours: Mapped[float | None] = mapped_column(nullable=True)
    #: Werkstatt-Erinnerungen aufs Handy (iOS-/Android-App, lokale Mitteilung,
    #: kein Push-Dienst). Standard an; Schalter in der Werkstatt.
    workshop_reminders: Mapped[bool] = mapped_column(default=True, server_default=true())
    #: „Geheime" ICS-Feed-URL eines Kalenders (§9, Kalender-Anbindung). Tage mit
    #: belegten Terminen fallen aus der „bester Fahrtag"-Empfehlung. NULL = nicht
    #: verbunden. Read-only-Adresse (kein OAuth); wird nie an den Client zurück-
    #: gegeben, nur der Verbunden-Zustand.
    calendar_ics_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    #: Persönlicher API-Schlüssel für intervals.icu (Workout-Export in den
    #: Trainingskalender, von dort auf Garmin, Wahoo, Coros, Karoo …). NULL =
    #: nicht verbunden. Wie die ICS-Adresse: wird nie an den Client oder in den
    #: Datenexport gegeben, nur der Verbunden-Zustand.
    intervals_api_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    #: Aktive Kampagne (§10 Typ 3), höchstens eine. JSON-Zustand:
    #: {"campaign_id", "chapter_index", "chapter_started_at" (ISO),
    #: "xp_granted_chapters": [int]}. NULL = keine Kampagne aktiv. Der
    #: Fortschritt selbst wird aus der Fahrten-Historie neu berechnet — hier
    #: steht nur, WELCHES Kapitel seit WANN läuft und welche XP schon flossen.
    #: Ein Kampagnen-Wechsel verwirft diesen Zustand (Fortschritt verfällt).
    active_campaign: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=None)
    #: Kumulierte Kampagnen-Belohnungs-XP (§10 Typ 3). BEWUSSTE §5-Ausnahme: Diese
    #: XP fließen in die Level-Achse, obwohl §5 „nur durch echtes Fahren" fordert —
    #: gerechtfertigt, weil ein Kapitel NUR durch verifiziertes Fahren abschließbar
    #: ist (der Bonus ist ein Meilenstein-Aufschlag auf echte Arbeit, kein
    #: Shortcut). Persistent, weil nicht aus den Fahrten rückrechenbar; wächst nur.
    campaign_bonus_xp: Mapped[float] = mapped_column(default=0.0)
    #: Gewähltes Aussehen der Spiegel-Figur (§ docs/charakter.md). Map
    #: `slot → {item_id, tint}` als JSON: figure_base (male/female, Default aus
    #: `sex`), skin, hair, brows, eyes, beard, helmet, glasses, jersey. `item_id`
    #: = None heißt „keiner" (Helm/Brille/Bart aus). NULL/leer = Starter-Look aus
    #: `sex`. BEWUSST reine Kosmetik (Ausdrucks-Ökonomie, §11) — nie ein Vorteil.
    appearance: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    #: „Gold" — die weiche Ausdrucks-Währung (§11, Arbeitstitel „Proviant"). Wird
    #: erspielt (später: Quests/Abzeichen) und für Kosmetik ausgegeben; ein Admin
    #: kann sie über /door vergeben. Kandiszucker, NIE ein Spielvorteil (§11/§3).
    gold: Mapped[int] = mapped_column(default=0)
    #: Montag der Woche, für die der Wochen-Konsistenz-Gold-Bonus (core/quests.py
    #: WEEKLY_CONSISTENCY_GOLD) schon ausgezahlt wurde — Idempotenz-Ledger, kein
    #: zweiter Wahrheitsspeicher über den Fortschritt selbst (der bleibt aus den
    #: Fahrten ableitbar). NULL = noch nie ausgezahlt.
    last_weekly_gold_week: Mapped[date | None] = mapped_column(nullable=True)
    #: Mit Gold GEKAUFTE Kosmetik-Item-IDs (§ cosmetics.py). Freie und erspielte
    #: (level-basierte) Teile stehen NICHT hier — die leitet der Server aus dem
    #: Katalog bzw. dem Level ab. Nur die käuflichen Freischaltungen sind Zustand.
    unlocked_cosmetics: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    #: Charakter-Identität (§ character.py, Creator 2D v1.0): die KOSTENLOSE
    #: Identitäts-Schicht (Gesicht/Haut/Haare/Augen/Nase/Mund/Kinn/Bart) als
    #: JSON-Map {parameter: frozen-ID}, getrennt von der Gold-Garderobe
    #: (`appearance`/`unlocked_cosmetics`). NULL/leer = neutrale Referenz
    #: (character.default_config()). Nur stabile IDs — dieselbe Config ist später
    #: unverändert Eingabe für den 3D-Avatar. Reiner Ausdruck (§11), nie Vorteil.
    character: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=None)
    #: Hat der Nutzer das Willkommens-Tutorial (Schritt-für-Schritt-Einführung)
    #: schon gesehen? False bei neuen Konten → das Frontend zeigt es EINMAL
    #: automatisch, danach nur noch auf Wunsch (Einstellungen). server_default
    #: false für die Migration (NOT NULL). Reine UI-Führung, kein Spielzustand.
    tutorial_seen: Mapped[bool] = mapped_column(default=False, server_default=false())
    #: Rechtliche Zustimmungen (Start-Vorbereitung 11/2026). Alle drei NULL bei
    #: Bestandskonten von davor → das Frontend zeigt einmalig das Zustimmungs-
    #: Fenster (``consent_required``). ``terms_version`` = Fassung der Nutzungs-
    #: bedingungen/Datenschutzerklärung, der zugestimmt wurde (saddlequest/legal.py).
    #: ``health_consent_at``: ausdrückliche Einwilligung nach Art. 9 Abs. 2 lit. a
    #: DSGVO für Gesundheitsdaten (Körpergewicht, Herzfrequenz/Leistung aus Dateien).
    #: Home-Bildschirm-Widget (Opt-in, 17.12.2026): Darf der öffentliche Feed
    #: ``GET /widget/{username}`` Level, Quests und das Avatar-Porträt OHNE Login
    #: ausliefern? Ein Widget kann sich nicht anmelden und soll kein Passwort oder
    #: Sitzungs-Token tragen — darum ein bewusst eingeschalteter, schmaler Feed
    #: (keine Orte, keine Watt, keine Gesundheitswerte). Default aus.
    widget_public: Mapped[bool] = mapped_column(default=False, server_default=false())
    terms_accepted_at: Mapped[datetime | None] = mapped_column(nullable=True)
    terms_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
    health_consent_at: Mapped[datetime | None] = mapped_column(nullable=True)

    @property
    def is_admin(self) -> bool:
        """Darf dieser Nutzer die interne Verwaltung (`/door`) sehen?

        KEIN DB-Feld: Die Rolle kommt aus der Server-Umgebung
        (`SADDLEQUEST_ADMIN_EMAILS`, siehe ``saddlequest.admin``), nicht aus den
        Nutzerdaten — so kann sich niemand durch Schreiben in die DB selbst
        befördern. Berechnet, nicht gespeichert; wandert automatisch in `UserOut`.

        Zusätzlich muss die Adresse BESTÄTIGT sein: Sonst könnte ein von der
        Pflicht-Verifizierung ausgenommenes Bestandskonto per E-Mail-Wechsel
        (setzt `email_verified_at` zurück, sperrt es aber nicht) einfach die
        Admin-Adresse eintragen und wäre sofort Admin — ohne je das Postfach
        besessen zu haben.
        """
        from ..admin import is_admin_email

        return self.email_verified_at is not None and is_admin_email(self.email)

    @property
    def email_verified(self) -> bool:
        """Komfort-Flag fürs Frontend, wie `is_admin`/`weight_checkin_due`:
        kein eigenes DB-Feld, nur die Ableitung aus `email_verified_at`."""
        return self.email_verified_at is not None

    @property
    def verification_required(self) -> bool:
        """Greift das Pflicht-Gate (api/routes/common.get_current_user) GERADE für
        dieses Konto? Dieselbe Bedingung wie dort, hier noch einmal berechnet
        statt dupliziert zu pflegen — das Frontend prüft damit exakt denselben
        Zustand wie der Server (§17), nicht nur `email_verified` allein (ein
        ausgenommenes Bestandskonto kann unbestätigt UND trotzdem unlocked
        sein, z. B. nach einem E-Mail-Wechsel)."""
        return not self.verification_exempt and self.email_verified_at is None

    @property
    def consent_required(self) -> bool:
        """Fehlt die Zustimmung zur AKTUELLEN Fassung der Rechtstexte oder die
        Gesundheitsdaten-Einwilligung? KEIN DB-Feld — das Frontend zeigt dann das
        Zustimmungs-Fenster (wie `verification_required` fürs Bestätigen)."""
        from ..legal import TERMS_VERSION

        return self.terms_version != TERMS_VERSION or self.health_consent_at is None

    @property
    def weight_checkin_due(self) -> bool:
        """Ist die Gewichts-Bestätigung fällig (core/checkin.py, §16)? KEIN
        DB-Feld — reine Anzeige-Hilfe fürs Erinnerungs-Band im Frontend, kein
        Gate. Berechnet aus `rider_weight_updated_at`; wandert automatisch in
        `UserOut`, wie `is_admin`. Naives UTC wie die gespeicherten Zeitstempel
        (§ Konvention: `datetime.now(timezone.utc).replace(tzinfo=None)`)."""
        from datetime import timezone

        from ..core.checkin import weight_checkin_due as _due

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        return _due(self.rider_weight_updated_at, now)

    rides: Mapped[list["Ride"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    #: Abgeschlossene Kampagnen (die Chronik/Hall of Fame). Löschen kaskadiert.
    campaign_records: Mapped[list["CampaignRecord"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    #: Eingefrorene Tages-Quests (§9 Gedächtnis). Löschen kaskadiert (ORM, greift
    #: auch auf SQLite ohne PRAGMA — wie rides/campaign_records).
    daily_quests: Mapped[list["DailyQuest"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    #: Der Stall (§13): alle Räder des Nutzers, aktive wie archivierte. Löschen
    #: kaskadiert (ORM, greift auch auf SQLite ohne PRAGMA — wie rides).
    bikes: Mapped[list["Bike"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    #: Porträt des 3D-Avatars fürs Widget (höchstens eins). Löschen kaskadiert
    #: (ORM, greift auch auf SQLite ohne PRAGMA — wie rides).
    widget_portrait: Mapped["WidgetPortrait | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )


class Bike(Base):
    """Ein Rad im Stall des Nutzers (§13 „Der Stall").

    Der Radtyp (Crr/CdA-Startwerte) UND die Liga-Zuordnung (E-Bike separat) sitzen
    hier, nicht mehr am Nutzer: Viele Leute haben Renn- *und* E-Bike und wechseln je
    Fahrt. Jede Fahrt merkt sich ihr Rad (`Ride.bike_id`); die gewählte Fahrt
    entscheidet Physik und ob Watt unterdrückt werden (§8).

    `is_ebike` ist BEWUSST ein eigenes Flag, nicht aus `bike_type` ableitbar: Ein
    E-Rennrad ist Typ „road" (Sitzposition/CdA wie ein Rennrad), fährt aber mit
    Motor — Physik und Liga sind orthogonal (core/constants: BikeType kennt keine
    E-Variante).

    Löschen ist ein SANFTES Archivieren (`archived=True`), kein echtes Entfernen:
    Alte Fahrten behalten so ihre Rad-Zuordnung und damit ihre E-Bike-Etikette
    (§3: die Historie bleibt wahr). Nur nicht-archivierte Räder erscheinen im
    Upload-Picker und zählen für die Liga-Frage „ist der ganze Stall E-Bike?".
    """

    __tablename__ = "bikes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    #: Anzeigename im Stall („Mein Rennrad", „E-Bike"). Frei wählbar.
    name: Mapped[str] = mapped_column(String(80))
    bike_type: Mapped[str] = mapped_column(String(16))  # BikeType.value (Crr/CdA)
    bike_weight_kg: Mapped[float]  # geht nur in die Physik-Gesamtmasse ein
    #: „Dieses Rad ist ein E-Bike" (§6/§8): Fahrten damit ohne Powermeter/HF
    #: bekommen keinen Watt-Rang. server_default=false für die Migration (NOT NULL).
    is_ebike: Mapped[bool] = mapped_column(default=False, server_default=false())
    #: Genau ein Rad je Nutzer ist das Standard-Rad — die Vorbelegung beim Upload.
    is_default: Mapped[bool] = mapped_column(default=False, server_default=false())
    #: Sanft gelöscht (aus dem Stall genommen), aber wegen alter Fahrten behalten.
    archived: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[datetime | None] = mapped_column(nullable=True)
    #: Rad-Umbau (Werkstatt-Reiter „Umbau"): JSON {fach: item_id} aus dem Kosmetik-
    #: Katalog (cosmetics.BIKE_SLOTS) — Lack, Akzent, Lenkerband, Laufräder … PRO RAD
    #: (docs/charakter.md). NULL/leer = Standard-Ausstattung. Reine Ausdrucks-
    #: Ökonomie (§11): ändert nie Physik oder Wertung, die hängen an `bike_type`.
    look: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=None)
    #: Kettenschmierung (Werkstatt, 28.12.2026): "oil", "drip_wax", "hot_wax"
    #: (core.constants.CHAIN_LUBES). NULL = noch nicht gefragt, zählt wie Öl. Wachs
    #: verlängert Kette-, Kassetten- und Kettenblatt-Intervalle (core/maintenance).
    chain_lube: Mapped[str | None] = mapped_column(String(16), nullable=True, default=None)

    user: Mapped[User] = relationship(back_populates="bikes")
    #: Fahrten auf diesem Rad. KEIN Cascade-Delete: Ein Rad wird archiviert, nicht
    #: gelöscht — und selbst ein echtes Löschen dürfte nie Fahrten mitreißen.
    rides: Mapped[list["Ride"]] = relationship(back_populates="bike")
    #: Die Werkstatt (Konzept 06.12.2026): eingebaute Teile samt Serviceheft.
    #: Löschen kaskadiert (ORM, greift auch auf SQLite ohne PRAGMA).
    components: Mapped[list["BikeComponent"]] = relationship(
        back_populates="bike", cascade="all, delete-orphan"
    )


class Ride(Base):
    __tablename__ = "rides"

    #: Dieselbe Fahrt darf nie zweimal zaehlen (§15.1) — sonst waeren XP und
    #: Formkurve per Mehrfach-Upload erschleichbar (§3: unkaeuflich). Die
    #: Anwendung prueft vorher und antwortet freundlich mit 409; diese
    #: Constraints sind der Riegel dahinter, der auch bei zwei gleichzeitigen
    #: Uploads haelt. Namen explizit, weil SQLite sie im Batch-Modus braucht.
    __table_args__ = (
        UniqueConstraint("user_id", "file_hash", name="uq_rides_user_file_hash"),
        UniqueConstraint("user_id", "start_time", name="uq_rides_user_start_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    #: Das Rad aus dem Stall (§13), mit dem gefahren wurde. Bestimmt beim Upload
    #: Physik (Crr/CdA, Masse) und ob Watt unterdrückt werden. NULL nur für
    #: Bestandsfahrten aus der Ein-Rad-Zeit ohne Zuordnung; SET NULL beim (seltenen)
    #: echten Löschen eines Rads, damit die Fahrt bleibt. Der Watt-/E-Bike-Zustand
    #: der Fahrt ist ohnehin beim Upload eingefroren (services.process_upload).
    bike_id: Mapped[int | None] = mapped_column(
        ForeignKey("bikes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_format: Mapped[str] = mapped_column(String(8))
    #: Sportart, wie die Datei sie deklarierte — ROHWERT, unnormalisiert
    #: ("racebike", "mtb_easy", "Biking", "cycling"). None = die Datei sagte
    #: nichts, oder die Fahrt wurde vor der Einführung verbucht.
    #: Warum überhaupt speichern, wo Nicht-Rad doch abgelehnt wird (§3,
    #: core/activity.py)? Weil die Spalte nicht konstant ist: Ihr dritter
    #: Zustand — NULL, also „unbekanntes Vokabular durchgewunken" — ist die
    #: einzige Datenbasis, um zu prüfen, ob die Annahme „Unbekanntes ist Rad"
    #: in freier Wildbahn trägt. Ohne sie ließe sich die Stichwortliste nur
    #: blind erweitern (§21: Feinjustierung mit echten Nutzerdaten). Später
    #: zugleich das E-Bike-Signal (Komoot "e_racebike", Strava "EBikeRide"),
    #: das §8/§13 für die eigene Liga brauchen.
    sport: Mapped[str | None] = mapped_column(String(32), nullable=True)
    #: Zeit in Bewegung [s] — Ampeln und Bäckerei-Stopps raus. Grundlage des
    #: Netto-Schnitts (distance_m / moving_time_s): Die Bruttodauer
    #: (`duration_s` = Ende − Start) sagt über das Fahren wenig, eine halbe
    #: Stunde Pause halbiert sie, ohne dass jemand langsamer gefahren wäre.
    moving_time_s: Mapped[float | None] = mapped_column(nullable=True)
    #: Höchstgeschwindigkeit [m/s] als bestes 5-Sekunden-Mittel, NICHT als roher
    #: Maximalwert: Ein einzelner Satelliten-Aussetzer erzeugte sonst 90 km/h im
    #: Log (§3). Entspricht dem, was Radcomputer faktisch anzeigen.
    #:
    #: Beide Felder sind nullable und bleiben für Bestandsfahrten LEER — die
    #: hochgeladene Datei wird nach dem Verbuchen gelöscht
    #: (`NamedTemporaryFile` + unlink), es gibt also nichts nachzurechnen. Sie
    #: nachträglich zu schätzen wäre eine Behauptung über Daten, die wir nicht
    #: mehr haben.
    top_speed_mps: Mapped[float | None] = mapped_column(nullable=True)
    #: Summe der Anstiege [m] dieser Fahrt, mit Totband gegen GPS-Höhenrauschen
    #: (core/skills.total_ascent_m). Grundlage der Revier-Ableitung (core/terrain):
    #: Höhenmeter/km trennt flaches von hügeligem Terrain und entscheidet, ob der
    #: harte Slot als „am Anstieg" oder „gegen den Wind" verpackt wird (§9/§12).
    #: Warum nötig, wo skill_points schon einen climb_share tragen? Der ist ein
    #: Anteil, kein absoluter Höhenmeter-Wert — hm/km ließe sich daraus nicht
    #: zurückrechnen. Und die Trackpunkte sind nach dem Upload gelöscht.
    #:
    #: None hat ZWEI Bedeutungen, beide ehrlich: Bestandsfahrt (vor der
    #: Einführung verbucht, Datei weg) ODER neue Fahrt ganz ohne Höhendaten —
    #: in keinem Fall dürfen wir „0 hm = flach" behaupten. Nur eine Fahrt MIT
    #: Höhenaufzeichnung trägt hier eine Zahl (0.0 = gemessen flach). Die
    #: Revier-Ableitung lässt None-Fahrten darum außen vor.
    ascent_m: Mapped[float | None] = mapped_column(nullable=True)
    #: SHA-256 der hochgeladenen Rohdatei (Hex) — faengt die exakt gleiche Datei.
    #: Dieselbe Fahrt aus anderer Quelle (Komoot-GPX vs. BSC300T-FIT) hat einen
    #: anderen Hash, aber dieselbe Startzeit; darum beide Constraints (§15.1).
    #: None fuer Fahrten, die vor der Einfuehrung verbucht wurden.
    file_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    start_time: Mapped[datetime]  # UTC (naiv gespeichert)
    duration_s: Mapped[float]
    distance_m: Mapped[float]
    best_5min_w: Mapped[float | None]  # None: Fahrt kürzer als das Fenster
    best_20min_w: Mapped[float | None]
    #: Beste 20-Min-Herzfrequenz [bpm] (§15) — Basis der LTHR-Schätzung;
    #: None, wenn die Fahrt keine (ausreichende) HF-Aufzeichnung hat.
    best_20min_hr: Mapped[float | None] = mapped_column(nullable=True)
    # None, solange noch keine FTP schätzbar ist (alle Fahrten < 5 min):
    normalized_power_w: Mapped[float | None]
    intensity_factor: Mapped[float | None]
    effort_score: Mapped[float | None]
    #: Selbsteinschätzung „Wie hart war das?" (1–10, §8); None = noch nicht beantwortet.
    rpe: Mapped[int | None]
    #: Woher die Watt-Serie kam (§15): "power" = Powermeter (Goldstandard),
    #: "gps" = Physik-Schätzung. Transparenz statt Schein-Präzision.
    score_source: Mapped[str | None] = mapped_column(String(8), nullable=True)
    #: GEMESSENE Zeit in Zone 2 [s] (core/zones) — für die echte Prüfung der
    #: Zonen-Quests (Entscheidung 18.12.2026). Nur mit Powermeter (gegen die FTP)
    #: oder Puls (gegen die LTHR) und erst ab bekannter Schwelle (nach der
    #: Aufnahmeprüfung). None = keine Messdaten (reine GPS-Fahrt, Bestandsfahrt)
    #: → die Quest gilt dann nur als „geschätzt" erfüllt. Beim Upload eingefroren,
    #: weil die Trackpunkte danach weg sind.
    zone2_s: Mapped[float | None] = mapped_column(nullable=True)
    #: Untergrund-Anteile, z. B. {"asphalt": 0.87, "gravel_compacted": 0.12, "unmatched": 0.01}
    surface_shares: Mapped[dict] = mapped_column(JSON, default=dict)
    #: Auto-Skilling (§12): Skillpunkte je Tree, z. B. {"climber": 12.5, "rouleur": 30.1};
    #: leer, solange keine FTP bekannt ist (dann gibt es auch keinen Score).
    skill_points: Mapped[dict] = mapped_column(JSON, default=dict)
    #: Neu befahrener Schotter dieser Fahrt [m] (§10 Typ 4) — gegen OSM-Untergrund
    #: UND die Historie verifiziert. None ohne OSM-Abgleich, 0.0 = nichts Neues.
    #: ABGELEITET aus `gravel_cells` aller Fahrten: wird nach jedem Upload für
    #: alle Fahrten neu bestimmt, weil eine nachgereichte ältere Fahrt die
    #: Antwort für spätere ändert.
    new_gravel_m: Mapped[float | None] = mapped_column(nullable=True)
    #: Schotter-Meter je Rasterzelle DIESER Fahrt, z. B. {"23400,2600": 812.4}
    #: (§10 Typ 4). Historienfrei und darum unveränderlich — erst der Vergleich
    #: über alle Fahrten macht daraus „neu" oder „schon bekannt". JSON kennt nur
    #: String-Schlüssel, daher "lat_idx,lon_idx". Leer für Fahrten ohne
    #: OSM-Abgleich und für die, die vor dieser Rechnung verbucht wurden.
    gravel_cells: Mapped[dict] = mapped_column(JSON, default=dict)
    #: Wetter-Zusammenfassung der Fahrt (§11, Achievements): Meter je Bedingung
    #: (clear/rain/snow/cloud) + Gegenwind-Meter + Temperaturspanne, beim Upload
    #: aus Open-Meteo geholt (opt-in, best-effort). Leer, wenn kein Wetterabruf
    #: lief — Netzfehler, use_weather=false, oder Fahrt vor der Einführung.
    weather: Mapped[dict] = mapped_column(JSON, default=dict)
    #: Heimtrainer-Fahrt (Zwift, Rolle; core/indoor.py), beim Upload
    #: eingefroren: keine Weltposition, also keine Karte, Erkundung, POIs,
    #: Wetter, Revier; `distance_m` ist die (virtuelle) Trainer-Distanz und
    #: zählt nur bei INDOOR_KM_IN_TOTALS in Summen über Fahrten.
    indoor: Mapped[bool] = mapped_column(default=False, server_default=false())

    user: Mapped[User] = relationship(back_populates="rides")
    bike: Mapped["Bike | None"] = relationship(back_populates="rides")
    #: Verdichtete Zeitreihe (Karte + Kurven, §3), eigene Tabelle statt Spalte —
    #: der Blob soll NICHT bei jeder Fahrtenliste mitgeladen werden (list_rides),
    #: nur die Detailansicht holt ihn. None für Bestandsfahrten (vor der
    #: Einführung verbucht, Datei gelöscht). Löschen kaskadiert über die
    #: Beziehung (delete-orphan), damit es auch auf SQLite ohne FK-PRAGMA greift.
    track: Mapped["RideTrack | None"] = relationship(
        back_populates="ride", uselist=False, cascade="all, delete-orphan"
    )

    @property
    def is_ebike(self) -> bool:
        """E-Bike? Abgeleitet aus der DATEI-Angabe (`sport`) ODER dem zugeordneten
        Rad aus dem Stall (`bike.is_ebike`, §13) — bewusst KEINE eigene Spalte: Die
        Deutung (core/activity.is_ebike_sport) kann sich mit neuen Anbieter-
        Vokabeln ändern, und das Rad-Flag soll der aktuellen Wahrheit folgen — der
        Rohwert bleibt, die Ableitung folgt. Die Watt-Unterdrückung selbst ist beim
        Upload eingefroren (services.process_upload); das hier ist nur die
        Anzeige-Etikette. Ohne zugeordnetes Rad (Bestandsfahrt) zählt nur die
        Datei-Angabe."""
        from ..core.activity import is_ebike_sport

        return is_ebike_sport(self.sport) or bool(self.bike and self.bike.is_ebike)


class AuthSession(Base):
    """Serverseitige Login-Sitzung: Cookie trägt nur das Token, alles andere hier.

    Serverseitig statt signiertem Cookie, weil das echtes Logout (Zeile löschen)
    und eine kontrollierbare „angemeldet bleiben"-Laufzeit gibt — ohne ein
    Signatur-Geheimnis verwalten zu müssen. `expires_at` in naivem UTC wie
    `rides.start_time` (Konvention des Projekts)."""

    __tablename__ = "sessions"

    #: SHA-256 des Cookie-Tokens (api/security.hash_token), NICHT das Token
    #: selbst — eine geleakte DB-Kopie öffnet so keine fremden Sitzungen.
    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime]
    #: Ablauf: „angemeldet bleiben" setzt weit in die Zukunft, sonst kurz.
    expires_at: Mapped[datetime]

    user: Mapped[User] = relationship()


class EmailVerificationToken(Base):
    """Einmaliges, befristetes Token zum Bestätigen der E-Mail-Adresse (§17).

    Dasselbe Muster wie `AuthSession`: Der Mail-Link trägt ein hochentropisches
    Token (api/security.new_session_token), die Spalte `token` (Primärschlüssel)
    nur dessen SHA-256 (api/security.hash_token). Echtes Einlösen = Zeile
    löschen (kein zweiter „schon benutzt"-Zustand, der auseinanderlaufen könnte)."""

    __tablename__ = "email_verification_tokens"

    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]

    user: Mapped[User] = relationship()


class PasswordResetToken(Base):
    """Einmaliges, befristetes Token fürs Passwort-Zurücksetzen per Mail-Link
    (§17). Gleiches Muster wie `EmailVerificationToken`/`AuthSession`."""

    __tablename__ = "password_reset_tokens"

    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]

    user: Mapped[User] = relationship()


class Friendship(Base):
    """Eine Freundschafts-Beziehung zwischen zwei Nutzern (§20 Social-Layer).

    Eine EINZIGE Zeile je Paar, nicht zwei: `requester_id` hat die Anfrage
    gestellt, `addressee_id` sie erhalten. `status` ist „pending" (angefragt,
    noch nicht bestätigt) oder „accepted" (beidseitig — die Richtung ist dann
    egal, beide sind befreundet). Ablehnen oder Zurückziehen LÖSCHT die Zeile
    (kein „declined"-Zustand im ersten Wurf — hält es schlank; Blocken kommt
    später). Freundschaft ist also immer beidseitig gewollt (§3/Privacy: niemand
    landet ungefragt in fremden Listen).

    Die „wer sind meine Freunde?"-Abfrage geht über beide Spalten (requester ODER
    addressee = ich, status = accepted), darum ist jede indiziert. Der
    UNIQUE-Constraint auf das geordnete Paar verhindert doppelte Anfragen in
    dieselbe Richtung; die Gegenrichtung fängt die Service-Schicht ab (eine
    offene Gegenanfrage wird zur Bestätigung, statt eine zweite Zeile zu legen).
    """

    __tablename__ = "friendships"

    __table_args__ = (
        UniqueConstraint(
            "requester_id", "addressee_id", name="uq_friendships_requester_addressee"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    #: Wer die Anfrage gestellt hat. CASCADE: Löscht sich ein Nutzer, verschwinden
    #: seine Freundschaften mit (die eigentliche Löschgarantie gibt _purge_user in
    #: der API — SQLite kaskadiert ohne PRAGMA nicht, wie im ganzen Projekt).
    requester_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    #: Wer die Anfrage erhalten hat.
    addressee_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    #: "pending" (angefragt) oder "accepted" (bestätigt). Kein Enum-Typ in der DB
    #: (Portabilität), die Gültigkeit erzwingt die Service-Schicht.
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime]
    #: Wann bestätigt wurde; NULL, solange die Anfrage offen ist.
    responded_at: Mapped[datetime | None] = mapped_column(nullable=True)

    requester: Mapped[User] = relationship(foreign_keys=[requester_id])
    addressee: Mapped[User] = relationship(foreign_keys=[addressee_id])


class PlannedRide(Base):
    """Eine geplante gemeinsame Ausfahrt (§20 Schritt 3): Treffpunkt + Termin.

    Zwei Sichtbarkeiten (§3, Privacy):
    - ``public``: über die REGION auffindbar, in der ein Sucher gerade ist —
      bewusst grob (``region_x``/``region_y`` bei core/social.REGION_ZOOM, eine
      stadt-große Kachel), NIE über die exakte Position. So heißt es „Ausfahrt in
      deiner Nähe", nicht „an dieser Adresse".
    - ``private``: NUR für eingeladene Freunde (RideParticipant, invited/joined);
      taucht in keiner öffentlichen Liste auf.

    Der Treffpunkt (``meetup_*``) setzt der Organisator selbst — ein öffentlicher
    Ort (Café, Bahnhof), NICHT aus jemandes Heimat/Routen abgeleitet. Der Termin
    ``start_time`` ist naives UTC (Projekt-Konvention, wie rides.start_time).

    Eine vollständige Route/GPX hängt bewusst noch NICHT dran (die Routen-Engine
    lässt sich später einklinken) — Schritt 3 ist Treffpunkt + Termin + Zusagen.
    """

    __tablename__ = "planned_rides"

    id: Mapped[int] = mapped_column(primary_key=True)
    #: Wer die Ausfahrt angelegt hat. CASCADE: mit dem Organisator verschwindet
    #: die Ausfahrt (Löschgarantie gibt _purge_user — SQLite ohne PRAGMA).
    organizer_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(120))
    #: Freitext-Notiz (Tempo, Strecke, „Regenjacke mit"). NULL = keine.
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    #: Treffpunkt — vom Organisator gewählter öffentlicher Ort.
    meetup_lat: Mapped[float]
    meetup_lon: Mapped[float]
    #: Anzeigename des Treffpunkts (z. B. „Bahnhof Potsdam"). Frei wählbar.
    meetup_name: Mapped[str] = mapped_column(String(160))
    #: Grobe Regions-Kachel des Treffpunkts (core/social.REGION_ZOOM) — der
    #: Discovery-Schlüssel für öffentliche Ausfahrten. Beim Anlegen aus dem
    #: Treffpunkt berechnet und gespeichert, damit die Suche einfach nach
    #: (region_x, region_y) filtern kann (statt jede Ausfahrt neu zu rechnen).
    region_x: Mapped[int] = mapped_column(index=True)
    region_y: Mapped[int] = mapped_column(index=True)
    #: Wann die Ausfahrt startet (naives UTC).
    start_time: Mapped[datetime] = mapped_column(index=True)
    #: "public" (regional auffindbar) oder "private" (nur eingeladene Freunde).
    visibility: Mapped[str] = mapped_column(String(8))
    #: Optionale geplante Distanz [km]; NULL = nicht angegeben.
    distance_km: Mapped[float | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime]

    organizer: Mapped[User] = relationship()
    #: Teilnehmer (eingeladen/zugesagt). Löschen kaskadiert (ORM, greift auch auf
    #: SQLite ohne PRAGMA — wie rides/campaign_records).
    participants: Mapped[list["RideParticipant"]] = relationship(
        back_populates="planned_ride", cascade="all, delete-orphan"
    )


class RideParticipant(Base):
    """Ein Teilnehmer einer geplanten Ausfahrt (§20 Schritt 3).

    ``status``:
    - ``invited``: vom Organisator zu einer PRIVATEN Ausfahrt eingeladen — wartet
      auf Zu-/Absage. Absagen LÖSCHT die Zeile.
    - ``joined``: hat zugesagt (öffentliche Ausfahrt: direkt; private: nach
      Annahme der Einladung). Austreten LÖSCHT die Zeile.

    Der Organisator ist KEINE Teilnehmer-Zeile — er hängt über ``organizer_id`` an
    der Ausfahrt und ist immer dabei. Die UNIQUE-Regel (Ausfahrt, Nutzer) hält
    jeden höchstens einmal je Ausfahrt.
    """

    __tablename__ = "ride_participants"

    __table_args__ = (
        UniqueConstraint(
            "planned_ride_id", "user_id", name="uq_ride_participants_ride_user"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    planned_ride_id: Mapped[int] = mapped_column(
        ForeignKey("planned_rides.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    #: "invited" oder "joined" (siehe Klassen-Docstring). Kein DB-Enum
    #: (Portabilität); die Gültigkeit erzwingt die Service-Schicht.
    status: Mapped[str] = mapped_column(String(8))
    created_at: Mapped[datetime]

    planned_ride: Mapped[PlannedRide] = relationship(back_populates="participants")
    user: Mapped[User] = relationship()


class RideTrack(Base):
    """Verdichtete Zeitreihe einer Fahrt für die Detailansicht (Karte + Kurven, §3).

    1:1 zur Fahrt (`ride_id` ist zugleich Primär- und Fremdschlüssel). Bewusst
    eine EIGENE Tabelle statt einer JSON-Spalte auf `rides`: Der Blob ist mit
    Abstand das größte Feld einer Fahrt, und `list_rides` lädt ALLE Fahrten des
    Nutzers — läge er auf der Zeile, zöge jede Fahrtenliste jede Route mit. So
    holt ihn nur die Detailansicht (ein gezielter GET je Fahrt).

    Die Rohaufzeichnung wird bewusst NICHT gespeichert (models.py-Kopf: die
    Watt-Serie ist neu berechenbar). Hier liegt die für Karte und Kurven nötige
    GEOMETRIE, auf ~400 Punkte verdichtet (core/track.compress_track) — die
    Kennzahlen bleiben die Quelle der Wahrheit fürs Coaching.
    """

    __tablename__ = "ride_tracks"

    #: Zugleich PK und FK — jede Fahrt hat höchstens einen Track. ondelete
    #: CASCADE wie bei `sessions`; die eigentliche Löschgarantie gibt aber die
    #: ORM-Beziehung (Ride.track, delete-orphan), weil SQLite ohne PRAGMA keine
    #: FK-Kaskade fährt und das Projekt Abhängiges ohnehin über die ORM löscht.
    ride_id: Mapped[int] = mapped_column(
        ForeignKey("rides.id", ondelete="CASCADE"), primary_key=True
    )
    #: Parallele Arrays, kompakt (keine wiederholten Schlüssel je Punkt):
    #: {"t": [0, 5, …] (s seit Start), "lat": […], "lon": […],
    #:  "speed": […] (m/s), optional "ele" (m), "hr" (bpm), "power" (W)}.
    #: Ein in der Datei fehlender Kanal fehlt ganz (nicht mit Nullen aufgefüllt);
    #: ist er nur stellenweise da, steht dort null (§3: nichts erfinden).
    data: Mapped[dict] = mapped_column(JSON, default=dict)

    ride: Mapped[Ride] = relationship(back_populates="track")


class Poi(Base):
    """Ein Entdeckungspunkt der interaktiven Erkundungs-Karte (§10.1).

    GLOBAL, nicht pro Nutzer: derselbe Aussichtspunkt ist für alle derselbe Ort.
    Wer ihn schon entdeckt hat, steht in `PoiDiscovery` — die Trennung Punkt ↔
    Entdeckung ist dieselbe Idee wie Fahrt ↔ Erkundungs-Zelle (exploration.py):
    der Ort ändert sich nie, die Antwort „schon entdeckt?" hängt am Nutzer.
    """

    __tablename__ = "pois"

    #: Ein aus OSM importierter POI darf nie doppelt angelegt werden. `osm_ref`
    #: ist die OSM-Identität als "typ/id" (z. B. "node/240109189"); NULL für
    #: eigene, von Hand ergänzte Punkte. Mehrere NULLs sind unter einem
    #: UNIQUE-Index erlaubt — eigene POIs kollidieren also
    #: nicht miteinander. Name explizit, weil SQLite ihn im Batch-Modus braucht.
    __table_args__ = (UniqueConstraint("osm_ref", name="uq_pois_osm_ref"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    #: Herkunft: "osm" (automatisch aus Overpass) oder "custom" (eigener Punkt).
    source: Mapped[str] = mapped_column(String(16))
    #: OSM-Identität "typ/id"; NULL bei eigenen Punkten (siehe Constraint oben).
    osm_ref: Mapped[str | None] = mapped_column(String(48), nullable=True)
    #: Normalisierte Kategorie ("viewpoint", "peak", "historic", "tower", …),
    #: aus den OSM-Tags abgeleitet — steuert Icon und ggf. Standard-Radius.
    category: Mapped[str] = mapped_column(String(32))
    #: Anzeigename; NULL, wenn OSM keinen `name`-Tag trug (dann greift die UI auf
    #: die Kategorie zurück — nichts erfinden, §3).
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    latitude_deg: Mapped[float]
    longitude_deg: Mapped[float]
    #: Optionaler POI-eigener Entdeckungsradius [m]; NULL → globaler Default
    #: (POI_DISCOVERY_RADIUS_M). Ein weitläufiger Aussichtsberg darf großzügiger
    #: sein als ein exakter Grenzstein.
    discovery_radius_m: Mapped[float | None] = mapped_column(nullable=True)
    #: Wer den eigenen Punkt angelegt hat (Provenienz); NULL für OSM-Import.
    #: SET NULL statt CASCADE: ein von A angelegter POI bleibt bestehen, wenn A
    #: gelöscht wird — der Ort verschwindet nicht mit seinem Melder.
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime | None] = mapped_column(nullable=True)

    discoveries: Mapped[list["PoiDiscovery"]] = relationship(
        back_populates="poi", cascade="all, delete-orphan"
    )


class PoiDiscovery(Base):
    """Ein Nutzer hat einen POI entdeckt (§10.1) — höchstens einmal je Punkt.

    Zwei Wege führen hierher (beide landen in derselben Tabelle, das ist der
    Inklusions-Gewinn): `method="live_gps"` (Kamera + Standort vor Ort) oder
    `method="ride_track"` (eine importierte Fahrt kam vorbei). Die Felder
    `captured_*`/`distance_m` sind der Prüf-Beleg des Live-Check-ins; sie bleiben
    für den Track-Weg leer.
    """

    __tablename__ = "poi_discoveries"

    #: Ein POI zählt pro Nutzer nur einmal — der zweite Besuch bringt nichts Neues
    #: (wie „schon befahrene Zelle" in exploration.py). Riegel gegen doppeltes
    #: Verbuchen bei zwei schnellen Check-ins; Name explizit für SQLite-Batch.
    __table_args__ = (
        UniqueConstraint("user_id", "poi_id", name="uq_poi_discoveries_user_poi"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    poi_id: Mapped[int] = mapped_column(
        ForeignKey("pois.id", ondelete="CASCADE"), index=True
    )
    #: "live_gps" oder "ride_track" — wie die Entdeckung belegt wurde.
    method: Mapped[str] = mapped_column(String(16))
    #: Beim Track-Weg die Fahrt, die vorbeikam; NULL beim Live-Check-in. SET NULL,
    #: damit das Löschen einer Fahrt die Entdeckung nicht mitreißt (der Punkt
    #: WURDE entdeckt — die Trophäe bleibt).
    ride_id: Mapped[int | None] = mapped_column(
        ForeignKey("rides.id", ondelete="SET NULL"), nullable=True
    )
    #: Dateiname des Trophäen-Fotos im privaten Foto-Volume; NULL, wenn keins
    #: (z. B. Track-Entdeckung). Die Datei selbst liegt NICHT in der DB.
    photo_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    #: Gemeldete Spielerposition + Genauigkeit beim Live-Check-in — der Audit-Beleg
    #: der serverseitigen Abstandsprüfung. NULL beim Track-Weg.
    captured_latitude_deg: Mapped[float | None] = mapped_column(nullable=True)
    captured_longitude_deg: Mapped[float | None] = mapped_column(nullable=True)
    captured_accuracy_m: Mapped[float | None] = mapped_column(nullable=True)
    #: Serverseitig gerechneter Abstand Spieler↔POI [m] zum Zeitpunkt der
    #: Entdeckung (Nachvollziehbarkeit); NULL beim Track-Weg.
    distance_m: Mapped[float | None] = mapped_column(nullable=True)
    discovered_at: Mapped[datetime]

    user: Mapped[User] = relationship()
    poi: Mapped[Poi] = relationship(back_populates="discoveries")
    ride: Mapped[Ride | None] = relationship()


class CampaignRecord(Base):
    """Eine abgeschlossene Kampagne (§10 Typ 3) — die Chronik/Hall of Fame.

    Ein dauerhafter Eintrag pro durchgespieltem Bogen: der verdiente Titel und
    wann. Bewusst eine eigene Tabelle (nicht nur JSON am Nutzer): sie wächst
    monoton, ist die Grundlage einer späteren öffentlichen Bestenliste und
    überlebt jeden Kampagnen-Wechsel (anders als der aktive Zustand, der beim
    Wechsel verfällt).
    """

    __tablename__ = "campaign_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    #: Kampagnen-Kennung aus core/campaigns (z. B. "bergkoenigreich").
    campaign_id: Mapped[str] = mapped_column(String(32))
    #: Der verdiente Titel (z. B. „Bergkönig") — die kosmetische Belohnung.
    title: Mapped[str] = mapped_column(String(80))
    completed_at: Mapped[datetime]

    user: Mapped[User] = relationship(back_populates="campaign_records")


class DailyQuest(Base):
    """Der EINGEFRORENE Tages-Quest eines Nutzers (§9).

    Die Quest-Engine (core/quests.py) ist rein und rechnet jeden Aufruf neu. Ohne
    Gedächtnis kippte die Tages-Quest mitten am Tag um, sobald Kampagne oder Mana
    sich änderten — die erledigte Einheit „verschwand", eine neue erschien (am
    echten Account bemerkt). Darum wird die Quest beim ERSTEN Abruf des Tages hier
    festgeschrieben: erledigst du sie, steht den ganzen Tag „erledigt ✓";
    Kampagnen-Sprung und Mana-Wechsel wirken erst am nächsten Tag.

    Der Erledigt-Status selbst wird NICHT gespeichert — er ist aus den heutigen
    Fahrten ableitbar (§3: nachprüfbar, kein zweiter Wahrheitsspeicher, der
    auseinanderlaufen könnte). Gespeichert wird nur die Quest, wie sie an dem Tag
    erzeugt wurde (`payload`: Schlüssel + Zahlen + Prosa-Fallback).
    """

    __tablename__ = "daily_quests"
    __table_args__ = (
        UniqueConstraint("user_id", "quest_date", name="uq_daily_quests_user_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    #: Der Kalendertag (lokale Server-Zeit, wie date.today() in den Services), für
    #: den diese Quest gilt. Zusammen mit user_id eindeutig (ein Auftrag je Tag).
    quest_date: Mapped[date] = mapped_column(index=True)
    #: Eingefrorene Quest-Felder als JSON (quest_type, duration_min, intervals,
    #: *_key, params, Prosa-Fallback) — genau das, was das Frontend zum Rendern
    #: braucht. JSON, weil die Quest ohnehin aus Schlüssel + Zahlen entsteht.
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime]
    #: Wurde der Tages-Quest-Gold-Bonus (core/quests.py QUEST_DAILY_GOLD) für
    #: diesen Tag schon ausgezahlt? Reiner Idempotenz-Ledger (wie oben: der
    #: Erledigt-Status selbst bleibt aus den Fahrten ableitbar, nur die
    #: Auszahlung braucht ein Gedächtnis gegen doppeltes Gutschreiben).
    gold_granted: Mapped[bool] = mapped_column(default=False)

    user: Mapped[User] = relationship(back_populates="daily_quests")


class WidgetPortrait(Base):
    """Ein PNG-Porträt des eigenen 3D-Avatars für das Home-Bildschirm-Widget.

    Der Avatar wird nur im Browser/der App gerendert (three.js) — der Pi hat
    weder GPU noch Blender. Darum schickt das Frontend nach dem Rendern ein
    Standbild hoch; der öffentliche Widget-Feed liefert es nur aus, solange
    ``User.widget_public`` an ist. Eigene Tabelle, damit das Bild nicht bei
    jedem Laden des Nutzers mitkommt.
    """

    __tablename__ = "widget_portraits"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    png: Mapped[bytes] = mapped_column(LargeBinary)
    updated_at: Mapped[datetime]

    user: Mapped[User] = relationship(back_populates="widget_portrait")


class BikeComponent(Base):
    """Ein eingebautes Teil eines Rads (Werkstatt, Konzept 06.12.2026).

    Gespeichert wird nur, was der Nutzer TUT (eingebaut, ausgebaut, Intervall
    geändert). Der Kilometerstand wird NIE gespeichert, sondern bei jedem Abruf
    aus den Fahrten des Rads neu gerechnet (core/maintenance.py, §3: kein zweiter
    Wahrheitsspeicher). Ein Tausch schreibt `removed_at` ins alte Teil und legt
    ein neues an (`replaces_id`) — so bleibt die Historie wahr („deine letzte
    Kette hielt 3.400 km").
    """

    __tablename__ = "bike_components"

    id: Mapped[int] = mapped_column(primary_key=True)
    bike_id: Mapped[int] = mapped_column(ForeignKey("bikes.id", ondelete="CASCADE"), index=True)
    #: Schlüssel aus core.constants.MAINTENANCE_CATALOG (chain, brake_pads, …, custom).
    kind: Mapped[str] = mapped_column(String(32))
    #: Eigener Name („GP 5000"); leer = Katalogname.
    label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    #: "front"/"rear" bei Reifen und Belägen (Katalog `positions`), sonst NULL.
    #: Je Position ein eigenes Teil mit eigenem Zähler und eigener Historie.
    position: Mapped[str | None] = mapped_column(String(8), nullable=True)
    #: Ab hier zählen Fahrten auf diesem Rad (naives UTC, Projekt-Konvention).
    installed_at: Mapped[datetime]
    #: Ausgebaut (Tausch). NULL = aktiv eingebaut.
    removed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    #: Kilometer, die das Teil beim Erfassen schon hatte (Einrichtung „ca. ___ km").
    start_offset_km: Mapped[float] = mapped_column(default=0.0, server_default=text("0"))
    #: Eigene Intervalle je Aufgabe, z. B. {"check": {"km": 1200}}. NULL = Katalog.
    interval_overrides: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    #: „Später erinnern": {Aufgabe: ISO-Datum}, bis dahin keine Quest.
    snoozed_until: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    #: „Habe ich nicht" — ausgeblendet, erzeugt keine Quests.
    hidden: Mapped[bool] = mapped_column(default=False, server_default=false())
    #: Zustand beim Einrichten unbekannt („Weiß ich nicht") → einmalige
    #: Bestandsaufnahme-Quest ohne Gold; der erste Eintrag löscht das Flag.
    inventory_pending: Mapped[bool] = mapped_column(default=False, server_default=false())
    #: Das Teil, das dieses hier ersetzt hat (Tausch) — für die Lebensdauer-Bilanz
    #: und das Zurücknehmen eines Tauschs.
    replaces_id: Mapped[int | None] = mapped_column(
        ForeignKey("bike_components.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime]

    bike: Mapped[Bike] = relationship(back_populates="components")
    events: Mapped[list["MaintenanceEvent"]] = relationship(
        back_populates="component", cascade="all, delete-orphan"
    )


class MaintenanceEvent(Base):
    """Ein Eintrag im Serviceheft: „Kette geprüft — in Ordnung".

    `was_due` und `gold_granted` werden beim Eintragen EINGEFROREN: Gold zahlt nur,
    wer durch echtes Fahren fällig war (core/maintenance.gold_for_entry), und das
    ausgezahlte Gold ist ein reiner Idempotenz-Ledger (wie DailyQuest.gold_granted)
    — Zurücknehmen zieht genau diesen Betrag wieder ab.
    """

    __tablename__ = "maintenance_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    component_id: Mapped[int] = mapped_column(
        ForeignKey("bike_components.id", ondelete="CASCADE"), index=True
    )
    #: Aufgabe aus dem Katalog: lube, check, service, inspect.
    task: Mapped[str] = mapped_column(String(16))
    #: ok, worn_soon (noch gut genug), replaced.
    result: Mapped[str] = mapped_column(String(16))
    #: Vom Nutzer wählbar (nicht in der Zukunft), naives UTC.
    done_at: Mapped[datetime]
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    was_due: Mapped[bool] = mapped_column(default=False, server_default=false())
    gold_granted: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(index=True)

    component: Mapped[BikeComponent] = relationship(back_populates="events")
