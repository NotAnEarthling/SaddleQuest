// Einstellungen (/einstellungen) — alles Änderbare an einem Ort.
//
// Bewusst in der bestehenden Bildsprache gebaut, nicht als eigener Design-
// Entwurf: Die Seite ist Klempnerei (Formulare, ein Löschen-Knopf), und die
// vorhandenen Bausteine (sq-input, sq-label, btn, Karten) tragen das ohne einen
// weiteren Hin-und-Her-Schritt. Alle sichtbaren Texte laufen über i18n (t()).

import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import LanguageSwitcher from "../components/LanguageSwitcher";
import UnitsSwitcher from "../components/UnitsSwitcher";
import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { useDash } from "../hooks/useDash";
import { localeTag, useI18n, useT } from "../i18n";
import { useTutorial } from "../components/Tutorial";
import { useAvatarLook } from "../hooks/useAvatarLook";
import { uploadPortrait } from "../widgetPortrait";
import type { VersionInfo } from "../types";
import { useGfxLevel } from "../hooks/useGfxLevel";

type Ton = "ok" | "fehler";
interface Meldung {
  ton: Ton;
  text: string;
}

const WEEKDAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;

export default function Einstellungen() {
  const user = useCurrentUser();
  const { reload, deleteAccount } = useAuth();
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
      <GrafikKarte />
      <TutorialKarte />
      <VerfuegbarkeitKarte />
      <KalenderKarte />
      <WidgetKarte />
      <EinstufungKarte onReload={reload} />
      <KontoKarte email={user.email ?? null} username={user.username ?? null} onReload={reload} />
      <DatenKarte />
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

// --- Tutorial: die Einführung erneut ansehen ------------------------------------

function TutorialKarte() {
  const t = useT();
  const { open } = useTutorial();
  return (
    <section className="card sq-settings">
      <h2>🎓 {t("tutorial.reopenTitle")}</h2>
      <p className="reason">{t("tutorial.reopenHint")}</p>
      <button type="button" className="btn btn-secondary" onClick={open}>
        {t("tutorial.reopenBtn")}
      </button>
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

// --- Grafik: detailreich / klassisch (lib/gfx3d.ts) ----------------------------

function GrafikKarte() {
  const t = useT();
  const [level, setLevel] = useGfxLevel();
  return (
    <section className="card sq-settings">
      <h2>✨ {t("graphics.title")}</h2>
      <p className="reason">{t("graphics.hint")}</p>
      <div className="sq-langs">
        {(["rich", "classic"] as const).map((l) => (
          <button
            key={l}
            type="button"
            className={`sq-lang${l === level ? " on" : ""}`}
            aria-pressed={l === level}
            onClick={() => setLevel(l)}
          >
            {t(`graphics.${l}`)}
          </button>
        ))}
      </div>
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

// --- Home-Bildschirm-Widget: öffentlicher Opt-in-Feed (17.12.2026) ------------

function WidgetKarte() {
  const t = useT();
  const look = useAvatarLook();
  const [settings, setSettings] = useState<api.WidgetSettings | null>(null);
  const [meldung, setMeldung] = useState<Meldung | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    api
      .getWidgetSettings()
      .then((s) => alive && setSettings(s))
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);

  async function run(step: () => Promise<api.WidgetSettings>, ok?: string) {
    setBusy(true);
    setMeldung(null);
    try {
      setSettings(await step());
      if (ok) setMeldung({ ton: "ok", text: ok });
    } catch (err) {
      setMeldung({ ton: "fehler", text: fehlerText(err) });
    } finally {
      setBusy(false);
    }
  }

  // Einschalten lädt gleich das Bild der Figur hoch, damit das Widget sofort etwas zeigt.
  const enable = () =>
    run(async () => {
      const on = await api.setWidgetEnabled(true);
      return look ? uploadPortrait(look) : on;
    }, t("settings.widget.portraitOk"));
  const refreshPortrait = () => run(() => uploadPortrait(look!), t("settings.widget.portraitOk"));
  const disable = () => run(() => api.setWidgetEnabled(false));

  if (!settings) return null;
  const feed = `https://saddlequest.de/api/widget/${settings.username ?? ""}`;
  return (
    <section className="card sq-settings">
      <h2>📱 {t("settings.widget.title")}</h2>
      <p className="reason">{t("settings.widget.reason")}</p>
      {settings.enabled ? (
        <>
          <p className="sq-ok">✓ {t("settings.widget.on")}</p>
          <label>
            <span className="sq-label">{t("settings.widget.address")}</span>
            <input className="sq-input" readOnly value={feed} onFocus={(e) => e.target.select()} />
          </label>
          {!settings.has_portrait && <p className="reason">{t("settings.widget.noPortrait")}</p>}
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn btn-primary"
              disabled={busy || !look}
              onClick={() => void refreshPortrait()}
            >
              {busy ? t("settings.widget.busy") : t("settings.widget.refresh")}
            </button>
            <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => void disable()}>
              {t("settings.widget.disable")}
            </button>
          </div>
        </>
      ) : (
        <>
          <p className="reason">{t("settings.widget.off")}</p>
          <button
            type="button"
            className="btn btn-primary"
            style={{ alignSelf: "flex-start" }}
            disabled={busy || !settings.username}
            onClick={() => void enable()}
          >
            {busy ? t("settings.widget.busy") : t("settings.widget.enable")}
          </button>
        </>
      )}
      {meldung && <p className={meldung.ton === "ok" ? "sq-ok" : "error"}>{meldung.text}</p>}
    </section>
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
      const vorherGold = user.gold ?? 0;
      const aktualisiert = await api.updateProfile({
        rider_weight_kg: Number(data.get("rider_weight_kg")),
        sex: String(data.get("sex")),
        birth_year: Number(data.get("birth_year")),
      });
      await onReload();
      await refresh();
      // Gewichts-Check-in-Bonus (§16): am gestiegenen Gold erkennbar, kein
      // eigenes Response-Feld noetig — PATCH /me/profile ist der einzige
      // Selbstbedienungs-Weg, der Gold aendert.
      const gewonnen = (aktualisiert.gold ?? 0) - vorherGold;
      setMeldung(
        gewonnen > 0
          ? { ton: "ok", text: t("settings.grading.savedWithBonus", { gold: gewonnen }) }
          : { ton: "ok", text: t("settings.grading.saved") },
      );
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
    const form = event.currentTarget;
    const data = new FormData(form);
    setMailBusy(true);
    setMailMeldung(null);
    try {
      // Nur mit aktuellem Passwort (Backend: 403 wrong_password) — die Adresse
      // ist der Weg zu „Passwort vergessen".
      await api.updateEmail(String(data.get("email")), String(data.get("current_password")));
      const pw = form.elements.namedItem("current_password");
      if (pw instanceof HTMLInputElement) pw.value = "";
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

// Darstellung (Hell/Dunkel) ist vorerst deaktiviert: Das Hell-Design ist noch
// nicht fertig (die Neon-Karte ignoriert es), darum bleibt die App fest dunkel
// (useTheme). Die Karte, der Umschalter und die i18n-Keys bleiben im Code, damit
// sich das Feature später mit einem Flag wieder einschalten lässt.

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

// --- Meine Daten: Export (Art. 15/20 DSGVO) + Rechtstexte -----------------------

function DatenKarte() {
  const t = useT();
  return (
    <section className="card sq-settings">
      <h2>📦 {t("settings.export.title")}</h2>
      <p className="reason">{t("settings.export.reason")}</p>
      <a className="btn btn-secondary" style={{ alignSelf: "flex-start" }} href={api.exportUrl()} download>
        {t("settings.export.submit")}
      </a>
      <p className="reason" style={{ marginTop: 8 }}>
        <Link to="/datenschutz">{t("nav.privacy")}</Link>
        {" · "}
        <Link to="/nutzungsbedingungen">{t("nav.terms")}</Link>
        {" · "}
        <Link to="/impressum">{t("nav.imprint")}</Link>
      </p>
    </section>
  );
}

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
