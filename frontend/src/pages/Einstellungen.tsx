// Einstellungen (/einstellungen) — alles Änderbare an einem Ort.
//
// Bewusst in der bestehenden Bildsprache gebaut, nicht als eigener Design-
// Entwurf: Die Seite ist Klempnerei (Formulare, ein Löschen-Knopf), und die
// vorhandenen Bausteine (sq-input, sq-label, btn, Karten) tragen das ohne einen
// weiteren Hin-und-Her-Schritt. Alle sichtbaren Texte laufen über i18n (t()).

import { useEffect, useState, type FormEvent } from "react";
import * as api from "../api";
import LanguageSwitcher from "../components/LanguageSwitcher";
import UnitsSwitcher from "../components/UnitsSwitcher";
import ThemeToggle from "../components/ThemeToggle";
import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { useDash } from "../hooks/useDash";
import { localeTag, useI18n, useT } from "../i18n";
import type { VersionInfo } from "../types";

type Ton = "ok" | "fehler";
interface Meldung {
  ton: Ton;
  text: string;
}

const WEEKDAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;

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
      <EinheitenKarte />
      <AusruestungKarte onSaved={refresh} onReload={reload} />
      <VerfuegbarkeitKarte />
      <KalenderKarte />
      <EinstufungKarte onReload={reload} />
      <KontoKarte email={user.email ?? null} username={user.username ?? null} onReload={reload} />
      <DarstellungKarte />
      <GefahrenzoneKarte onDelete={deleteAccount} />
      <VersionKarte />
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

// --- Einheiten: metrisch/imperial wählen ----------------------------------------

function EinheitenKarte() {
  const t = useT();
  return (
    <section className="card sq-settings">
      <h2>📏 {t("units.title")}</h2>
      <p className="reason">{t("units.hint")}</p>
      <UnitsSwitcher />
    </section>
  );
}

// --- Verfügbarkeit: welche Wochentage kann ich fahren? (§9) ---------------------

function VerfuegbarkeitKarte() {
  const { status, refresh } = useDash();
  const t = useT();
  const [days, setDays] = useState<boolean[]>(
    status?.availability?.length === 7
      ? status.availability
      : [true, true, true, true, true, true, true],
  );
  const [meldung, setMeldung] = useState<Meldung | null>(null);
  const [busy, setBusy] = useState(false);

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
      setMeldung({ ton: "ok", text: t("settings.saved") });
    } catch (err) {
      setMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card sq-settings">
      <h2>🗓️ {t("settings.availability.title")}</h2>
      <p className="reason">{t("settings.availability.reason")}</p>
      <div className="sq-weekdays">
        {WEEKDAY_KEYS.map((key, i) => (
          <button
            key={key}
            type="button"
            className={`sq-weekday${days[i] ? " on" : ""}`}
            aria-pressed={days[i]}
            onClick={() => toggle(i)}
          >
            {t(`common.weekdayShort.${key}`)}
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
        {busy ? t("common.saving") : t("settings.availability.submit")}
      </button>
    </section>
  );
}

// --- Kalender: ICS-Feed für die Termin-Verfügbarkeit (§9) -----------------------

function KalenderKarte() {
  const { status, refresh } = useDash();
  const t = useT();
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
      setMeldung({ ton: "ok", text: t("settings.calendar.connectedMsg") });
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
      setMeldung({ ton: "ok", text: t("settings.calendar.disconnectedMsg") });
    } catch (err) {
      setMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card sq-settings">
      <h2>📅 {t("settings.calendar.title")}</h2>
      <p className="reason">{t("settings.calendar.reason")}</p>
      {connected ? (
        <>
          <p className="sq-ok">✓ {t("settings.calendar.connected")}</p>
          <button
            type="button"
            className="btn btn-secondary"
            style={{ alignSelf: "flex-start" }}
            disabled={busy}
            onClick={() => void disconnect()}
          >
            {busy ? t("settings.calendar.disconnecting") : t("settings.calendar.disconnect")}
          </button>
        </>
      ) : (
        <>
          <label>
            <span className="sq-label">{t("settings.calendar.label")}</span>
            <input
              className="sq-input"
              type="url"
              inputMode="url"
              autoComplete="off"
              placeholder="https://…/basic.ics  ·  webcal://…"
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
            {busy ? t("settings.calendar.checking") : t("settings.calendar.connect")}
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
  const t = useT();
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
        sex: user.sex,
        birth_year: user.birth_year,
        is_ebike: data.get("is_ebike") === "on",
      });
      await onReload();
      await onSaved();
      setMeldung({ ton: "ok", text: t("settings.savedForNextRide") });
    } catch (err) {
      setMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card sq-settings" onSubmit={handleSubmit}>
      <h2>🎒 {t("settings.equipment.title")}</h2>
      <p className="reason">{t("settings.equipment.reason")}</p>
      <label>
        <span className="sq-label">{t("settings.equipment.weight")}</span>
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
        <span className="sq-label">{t("settings.equipment.bikeWeight")}</span>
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
        <span className="sq-label">{t("settings.equipment.bikeType")}</span>
        <select className="sq-input" name="bike_type" defaultValue={user.bike_type}>
          <option value="road">{t("settings.equipment.road")}</option>
          <option value="gravel">{t("settings.equipment.gravel")}</option>
          <option value="mtb">{t("settings.equipment.mtb")}</option>
        </select>
      </label>
      <label className="sq-checkline">
        <input type="checkbox" name="is_ebike" defaultChecked={user.is_ebike} />
        <span>🔋 {t("settings.equipment.ebike")}</span>
      </label>
      <p className="reason" style={{ marginTop: -4 }}>{t("settings.equipment.ebikeHint")}</p>
      {meldung && <p className={meldung.ton === "ok" ? "sq-ok" : "error"}>{meldung.text}</p>}
      <button type="submit" className="btn btn-primary" style={{ alignSelf: "flex-start" }} disabled={busy}>
        {busy ? t("common.saving") : t("settings.equipment.submit")}
      </button>
    </form>
  );
}

// --- Einstufung: Geschlecht, Geburtsjahr (§6, nur Age-Grading) ------------------

function EinstufungKarte({ onReload }: { onReload: () => Promise<void> }) {
  const user = useCurrentUser();
  const { refresh } = useDash();
  const t = useT();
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
        is_ebike: user.is_ebike,
      });
      await onReload();
      await refresh();
      setMeldung({ ton: "ok", text: t("settings.grading.saved") });
    } catch (err) {
      setMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card sq-settings" onSubmit={handleSubmit}>
      <h2>⚖️ {t("settings.grading.title")}</h2>
      <p className="reason">{t("settings.grading.reason")}</p>
      <label>
        <span className="sq-label">{t("settings.grading.sex")}</span>
        <select className="sq-input" name="sex" defaultValue={user.sex}>
          <option value="male">{t("settings.grading.male")}</option>
          <option value="female">{t("settings.grading.female")}</option>
        </select>
      </label>
      <label>
        <span className="sq-label">{t("settings.grading.birthYear")}</span>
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
        {busy ? t("common.saving") : t("settings.grading.submit")}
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
  const t = useT();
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
      setMailMeldung({ ton: "ok", text: t("settings.account.emailChanged") });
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
      setPwMeldung({ ton: "ok", text: t("settings.account.passwordChanged") });
    } catch (err) {
      setPwMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setPwBusy(false);
    }
  }

  return (
    <div className="card sq-settings">
      <h2>🔐 {t("settings.account.title")}</h2>
      <dl className="profil">
        <dt>{t("settings.account.username")}</dt>
        <dd>{username ?? "—"}</dd>
      </dl>

      <form onSubmit={handleEmail} className="sq-settings">
        <label>
          <span className="sq-label">{t("settings.account.email")}</span>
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
          {mailBusy ? t("common.saving") : t("settings.account.changeEmail")}
        </button>
      </form>

      <hr className="hr" />

      <form onSubmit={handlePassword} className="sq-settings">
        <label>
          <span className="sq-label">{t("settings.account.currentPassword")}</span>
          <input
            className="sq-input"
            name="current_password"
            type="password"
            required
            autoComplete="current-password"
          />
        </label>
        <label>
          <span className="sq-label">{t("settings.account.newPassword")}</span>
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
          {pwBusy ? t("settings.account.changing") : t("settings.account.changePassword")}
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

// --- Version: welcher Commit + Build läuft hier? (§21) --------------------------
// Beim Deploy-Debugging fehlte genau das. Zeigt, was /api/version liefert;
// „unknown" bleibt stehen, wenn das Image ohne Build-Metadaten gebaut wurde —
// nie etwas Erfundenes (§3).
function VersionKarte() {
  const t = useT();
  const { lang } = useI18n();
  const [info, setInfo] = useState<VersionInfo | null>(null);
  const [fehler, setFehler] = useState(false);

  useEffect(() => {
    api.getVersion().then(setInfo).catch(() => setFehler(true));
  }, []);

  const buildText =
    info && info.build_time !== "unknown"
      ? new Date(info.build_time).toLocaleString(localeTag(lang), {
          dateStyle: "medium",
          timeStyle: "short",
        })
      : info?.build_time ?? "";

  return (
    <div className="card sq-settings">
      <h2>ℹ️ {t("settings.version.title")}</h2>
      {fehler ? (
        <p className="reason">{t("settings.version.error")}</p>
      ) : !info ? (
        <p className="reason">{t("settings.version.loading")}</p>
      ) : (
        <dl className="sq-version">
          <dt>{t("settings.version.commit")}</dt>
          <dd><code>{info.commit_short}</code></dd>
          <dt>{t("settings.version.build")}</dt>
          <dd>{buildText}</dd>
          <dt>{t("settings.version.release")}</dt>
          <dd>{info.version}</dd>
        </dl>
      )}
    </div>
  );
}

// --- Gefahrenzone: Konto löschen ------------------------------------------------

function GefahrenzoneKarte({ onDelete }: { onDelete: () => Promise<void> }) {
  const t = useT();
  return (
    <div className="card sq-settings" style={{ borderColor: "var(--fatigue)" }}>
      <h2>{t("settings.danger.title")}</h2>
      <p className="reason">{t("settings.danger.reason")}</p>
      <button
        className="btn"
        style={{ alignSelf: "flex-start", background: "var(--fatigue)", color: "#fff" }}
        onClick={() => {
          if (window.confirm(t("settings.danger.confirm"))) {
            void onDelete();
          }
        }}
      >
        {t("settings.danger.submit")}
      </button>
    </div>
  );
}

function fehlerText(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}
