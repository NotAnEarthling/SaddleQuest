// Einstellungen (/einstellungen) — alles Änderbare an einem Ort.
//
// Bewusst in der bestehenden Bildsprache gebaut, nicht als eigener Design-
// Entwurf: Die Seite ist Klempnerei (Formulare, ein Löschen-Knopf), und die
// vorhandenen Bausteine (sq-input, sq-label, btn, Karten) tragen das ohne einen
// weiteren Hin-und-Her-Schritt. Ein Redesign in Claude Design bleibt möglich.
//
// Vier Abschnitte: Ausrüstung, Einstufung, Konto, Darstellung. Der Fokus fehlt
// hier absichtlich — er ist eine Spielentscheidung und sitzt im Spiegel richtig.

import { useEffect, useState, type FormEvent } from "react";
import * as api from "../api";
import LanguageSwitcher from "../components/LanguageSwitcher";
import ThemeToggle from "../components/ThemeToggle";
import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { useDash } from "../hooks/useDash";
import { useT } from "../i18n";

type Ton = "ok" | "fehler";
interface Meldung {
  ton: Ton;
  text: string;
}

export default function Einstellungen() {
  const user = useCurrentUser();
  const { reload, deleteAccount } = useAuth();
  const { refresh } = useDash();
  const t = useT();

  return (
    <>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>{t("settings.title")}</div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
          {t("settings.subtitle")}
        </div>
      </div>

      <SpracheKarte />
      <AusruestungKarte onSaved={refresh} onReload={reload} />
      <VerfuegbarkeitKarte />
      <KalenderKarte />
      <EinstufungKarte onReload={reload} />
      <KontoKarte email={user.email ?? null} username={user.username ?? null} onReload={reload} />
      <DarstellungKarte />
      <GefahrenzoneKarte onDelete={deleteAccount} />
    </>
  );
}

// --- Sprache: App-Sprache wählen (i18n) -----------------------------------------

function SpracheKarte() {
  const t = useT();
  return (
    <section className="card sq-settings">
      <h2>🌍 {t("language.title")}</h2>
      <p className="reason">{t("language.hint")}</p>
      <LanguageSwitcher />
    </section>
  );
}

// --- Verfügbarkeit: welche Wochentage kann ich fahren? (§9) ---------------------
//
// Sieben Umschalter Mo…So. Das Backend hält die Flags am Nutzer; der „bester
// Fahrtag"-Vorschlag (Quests) klammert dann die nicht-freien Tage aus. Ohne
// Angabe gilt jeder Tag als frei (availability = [true × 7]).

const WOCHENTAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"];

function VerfuegbarkeitKarte() {
  const { status, refresh } = useDash();
  const [days, setDays] = useState<boolean[]>(
    status?.availability?.length === 7
      ? status.availability
      : [true, true, true, true, true, true, true],
  );
  const [meldung, setMeldung] = useState<Meldung | null>(null);
  const [busy, setBusy] = useState(false);

  // Wenn der Status (nach)lädt, die Umschalter mit den gespeicherten Flags
  // synchronisieren — sonst stünde bis zum ersten Speichern „alles frei".
  useEffect(() => {
    if (status?.availability?.length === 7) setDays(status.availability);
  }, [status?.availability]);

  function toggle(i: number) {
    setDays((d) => d.map((v, k) => (k === i ? !v : v)));
    setMeldung(null);
  }

  async function save() {
    setBusy(true);
    setMeldung(null);
    try {
      await api.setAvailability(days);
      await refresh();
      setMeldung({ ton: "ok", text: "Gespeichert." });
    } catch (err) {
      setMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card sq-settings">
      <h2>🗓️ Verfügbarkeit</h2>
      <p className="reason">
        An welchen Wochentagen kannst du fahren? Der „bester Fahrtag"-Vorschlag in den Quests
        berücksichtigt dann nur deine freien Tage.
      </p>
      <div className="sq-weekdays">
        {WOCHENTAGE.map((label, i) => (
          <button
            key={label}
            type="button"
            className={`sq-weekday${days[i] ? " on" : ""}`}
            aria-pressed={days[i]}
            onClick={() => toggle(i)}
          >
            {label}
          </button>
        ))}
      </div>
      {meldung && <p className={meldung.ton === "ok" ? "sq-ok" : "error"}>{meldung.text}</p>}
      <button
        type="button"
        className="btn btn-primary"
        style={{ alignSelf: "flex-start", marginTop: 12 }}
        disabled={busy}
        onClick={() => void save()}
      >
        {busy ? "Speichere…" : "Verfügbarkeit speichern"}
      </button>
    </section>
  );
}

// --- Kalender: ICS-Feed für die Termin-Verfügbarkeit (§9) -----------------------
//
// Ergänzt die Wochentags-Verfügbarkeit um echte Termine: Tage mit belegten
// Kalendereinträgen fallen aus dem „bester Fahrtag"-Vorschlag. Verbunden wird
// über die read-only ICS-Adresse (Google/Apple/Nextcloud geben sie pro Kalender
// aus) — kein OAuth, kein Schreibzugriff. Die Adresse selbst zeigt der Server
// nie wieder her; hier ist nur der Verbunden-Zustand sichtbar.

function KalenderKarte() {
  const { status, refresh } = useDash();
  const connected = status?.calendar_connected ?? false;
  const [url, setUrl] = useState("");
  const [meldung, setMeldung] = useState<Meldung | null>(null);
  const [busy, setBusy] = useState(false);

  async function connect() {
    setBusy(true);
    setMeldung(null);
    try {
      await api.connectCalendar(url.trim());
      await refresh();
      setUrl("");
      setMeldung({ ton: "ok", text: "Kalender verbunden." });
    } catch (err) {
      setMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setBusy(false);
    }
  }

  async function disconnect() {
    setBusy(true);
    setMeldung(null);
    try {
      await api.disconnectCalendar();
      await refresh();
      setMeldung({ ton: "ok", text: "Kalender getrennt." });
    } catch (err) {
      setMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card sq-settings">
      <h2>📅 Kalender</h2>
      <p className="reason">
        Verbinde einen Kalender über seine private ICS-Adresse — Tage mit Terminen fallen dann aus
        dem „bester Fahrtag"-Vorschlag. Nur-Lese-Zugriff, kein Schreiben. Die Adresse findest du in
        deinem Kalender unter „Freigeben/Exportieren → geheime Adresse im iCal-Format" (Google) bzw.
        „Öffentlicher Kalender → webcal-Link" (Apple/Nextcloud).
      </p>
      {connected ? (
        <>
          <p className="sq-ok">✓ Ein Kalender ist verbunden.</p>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ alignSelf: "flex-start" }}
            disabled={busy}
            onClick={() => void disconnect()}
          >
            {busy ? "Trenne…" : "Kalender trennen"}
          </button>
        </>
      ) : (
        <>
          <label>
            <span className="sq-label">ICS-Adresse (privat/geheim)</span>
            <input
              className="sq-input"
              type="url"
              inputMode="url"
              autoComplete="off"
              placeholder="https://…/basic.ics  oder  webcal://…"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
          </label>
          <button
            type="button"
            className="btn btn-primary"
            style={{ alignSelf: "flex-start" }}
            disabled={busy || url.trim().length === 0}
            onClick={() => void connect()}
          >
            {busy ? "Prüfe…" : "Kalender verbinden"}
          </button>
        </>
      )}
      {meldung && <p className={meldung.ton === "ok" ? "sq-ok" : "error"}>{meldung.text}</p>}
    </section>
  );
}

// --- Ausrüstung: Gewicht, Radgewicht, Radtyp (§8/§16) ---------------------------

function AusruestungKarte({
  onSaved,
  onReload,
}: {
  onSaved: () => Promise<void>;
  onReload: () => Promise<void>;
}) {
  const user = useCurrentUser();
  const [meldung, setMeldung] = useState<Meldung | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setMeldung(null);
    try {
      await api.updateProfile({
        rider_weight_kg: Number(data.get("rider_weight_kg")),
        bike_weight_kg: Number(data.get("bike_weight_kg")),
        bike_type: String(data.get("bike_type")),
        // Geschlecht/Geburtsjahr aus dem eigenen Abschnitt unverändert mitsenden,
        // weil das Backend das ganze Profil erwartet.
        sex: user.sex,
        birth_year: user.birth_year,
      });
      await onReload();
      await onSaved();
      setMeldung({ ton: "ok", text: "Gespeichert. Gilt ab deiner nächsten Fahrt." });
    } catch (err) {
      setMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card sq-settings" onSubmit={handleSubmit}>
      <h2>🎒 Ausrüstung</h2>
      <p className="reason">
        Gewicht und Radtyp stecken im Watt-Modell. Sie sind der größte Hebel für die Genauigkeit —
        und wirken erst ab der nächsten Fahrt, nie rückwirkend.
      </p>
      <label>
        <span className="sq-label">Dein Gewicht (kg)</span>
        <input
          className="sq-input"
          name="rider_weight_kg"
          type="number"
          step="0.1"
          min="30"
          max="200"
          defaultValue={user.rider_weight_kg}
          required
        />
      </label>
      <label>
        <span className="sq-label">Radgewicht (kg)</span>
        <input
          className="sq-input"
          name="bike_weight_kg"
          type="number"
          step="0.1"
          min="5"
          max="30"
          defaultValue={user.bike_weight_kg}
          required
        />
      </label>
      <label>
        <span className="sq-label">Radtyp</span>
        <select className="sq-input" name="bike_type" defaultValue={user.bike_type}>
          <option value="road">Rennrad</option>
          <option value="gravel">Gravel</option>
          <option value="mtb">MTB</option>
        </select>
      </label>
      {meldung && <p className={meldung.ton === "ok" ? "sq-ok" : "error"}>{meldung.text}</p>}
      <button type="submit" className="btn btn-primary" style={{ alignSelf: "flex-start" }} disabled={busy}>
        {busy ? "Speichere…" : "Ausrüstung speichern"}
      </button>
    </form>
  );
}

// --- Einstufung: Geschlecht, Geburtsjahr (§6, nur Age-Grading) ------------------

function EinstufungKarte({ onReload }: { onReload: () => Promise<void> }) {
  const user = useCurrentUser();
  const { refresh } = useDash();
  const [meldung, setMeldung] = useState<Meldung | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setMeldung(null);
    try {
      await api.updateProfile({
        rider_weight_kg: user.rider_weight_kg,
        bike_weight_kg: user.bike_weight_kg,
        bike_type: user.bike_type,
        sex: String(data.get("sex")),
        birth_year: Number(data.get("birth_year")),
      });
      await onReload();
      // Die Einstufung kann sich sofort verschieben -> Spiegel neu laden.
      await refresh();
      setMeldung({ ton: "ok", text: "Gespeichert. Deine Einstufung ist neu berechnet." });
    } catch (err) {
      setMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card sq-settings" onSubmit={handleSubmit}>
      <h2>⚖️ Einstufung</h2>
      <p className="reason">
        Geschlecht und Geburtsjahr zählen ausschließlich für die faire Einstufung (Age-Grading),
        nie fürs Watt-Modell. Eine Änderung stuft dich sofort neu ein.
      </p>
      <label>
        <span className="sq-label">Geschlecht</span>
        <select className="sq-input" name="sex" defaultValue={user.sex}>
          <option value="male">männlich</option>
          <option value="female">weiblich</option>
        </select>
      </label>
      <label>
        <span className="sq-label">Geburtsjahr</span>
        <input
          className="sq-input"
          name="birth_year"
          type="number"
          min="1900"
          max="2100"
          defaultValue={user.birth_year}
          required
        />
      </label>
      {meldung && <p className={meldung.ton === "ok" ? "sq-ok" : "error"}>{meldung.text}</p>}
      <button type="submit" className="btn btn-primary" style={{ alignSelf: "flex-start" }} disabled={busy}>
        {busy ? "Speichere…" : "Einstufung speichern"}
      </button>
    </form>
  );
}

// --- Konto: E-Mail, Passwort ----------------------------------------------------

function KontoKarte({
  email,
  username,
  onReload,
}: {
  email: string | null;
  username: string | null;
  onReload: () => Promise<void>;
}) {
  const [mailMeldung, setMailMeldung] = useState<Meldung | null>(null);
  const [mailBusy, setMailBusy] = useState(false);
  const [pwMeldung, setPwMeldung] = useState<Meldung | null>(null);
  const [pwBusy, setPwBusy] = useState(false);

  async function handleEmail(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setMailBusy(true);
    setMailMeldung(null);
    try {
      await api.updateEmail(String(data.get("email")));
      await onReload();
      setMailMeldung({ ton: "ok", text: "E-Mail geändert." });
    } catch (err) {
      setMailMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setMailBusy(false);
    }
  }

  async function handlePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setPwBusy(true);
    setPwMeldung(null);
    try {
      await api.updatePassword(
        String(data.get("current_password")),
        String(data.get("new_password")),
      );
      form.reset();
      setPwMeldung({ ton: "ok", text: "Passwort geändert." });
    } catch (err) {
      setPwMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setPwBusy(false);
    }
  }

  return (
    <div className="card sq-settings">
      <h2>🔐 Konto</h2>
      <dl className="profil">
        <dt>Benutzername</dt>
        <dd>{username ?? "—"}</dd>
      </dl>

      <form onSubmit={handleEmail} className="sq-settings">
        <label>
          <span className="sq-label">E-Mail</span>
          <input
            className="sq-input"
            name="email"
            type="email"
            defaultValue={email ?? ""}
            required
            autoComplete="email"
          />
        </label>
        {mailMeldung && (
          <p className={mailMeldung.ton === "ok" ? "sq-ok" : "error"}>{mailMeldung.text}</p>
        )}
        <button type="submit" className="btn btn-secondary" style={{ alignSelf: "flex-start" }} disabled={mailBusy}>
          {mailBusy ? "Speichere…" : "E-Mail ändern"}
        </button>
      </form>

      <hr className="hr" />

      <form onSubmit={handlePassword} className="sq-settings">
        <label>
          <span className="sq-label">Aktuelles Passwort</span>
          <input
            className="sq-input"
            name="current_password"
            type="password"
            required
            autoComplete="current-password"
          />
        </label>
        <label>
          <span className="sq-label">Neues Passwort (mind. 8 Zeichen)</span>
          <input
            className="sq-input"
            name="new_password"
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
          />
        </label>
        {pwMeldung && <p className={pwMeldung.ton === "ok" ? "sq-ok" : "error"}>{pwMeldung.text}</p>}
        <button type="submit" className="btn btn-secondary" style={{ alignSelf: "flex-start" }} disabled={pwBusy}>
          {pwBusy ? "Ändere…" : "Passwort ändern"}
        </button>
      </form>
    </div>
  );
}

// --- Darstellung: Hell/Dunkel ---------------------------------------------------

function DarstellungKarte() {
  const t = useT();
  return (
    <div className="card sq-settings">
      <h2>{t("settings.appearance.title")}</h2>
      <p className="reason">{t("settings.appearance.reason")}</p>
      <div style={{ alignSelf: "flex-start" }}>
        <ThemeToggle />
      </div>
    </div>
  );
}

// --- Gefahrenzone: Konto löschen ------------------------------------------------

function GefahrenzoneKarte({ onDelete }: { onDelete: () => Promise<void> }) {
  return (
    <div className="card sq-settings" style={{ borderColor: "var(--fatigue)" }}>
      <h2>Konto löschen</h2>
      <p className="reason">
        Löscht Konto, alle Fahrten und Tracks unwiderruflich. Das lässt sich nicht rückgängig
        machen.
      </p>
      <button
        className="btn"
        style={{
          alignSelf: "flex-start",
          background: "var(--fatigue)",
          color: "#fff",
        }}
        onClick={() => {
          if (
            window.confirm(
              "Konto und ALLE Fahrten unwiderruflich löschen? Das lässt sich nicht rückgängig machen.",
            )
          ) {
            void onDelete();
          }
        }}
      >
        Konto endgültig löschen
      </button>
    </div>
  );
}

function fehlerText(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}
