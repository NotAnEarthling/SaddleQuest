// Saddlequest als Website (§18): Router-Schale mit Navigation + eigenen Seiten.
//
// Struktur (Schritt c): Eine Layout-Schale haelt Anmeldung + die gemeinsam
// genutzten Daten (Status/Quests/Fahrten, einmal geladen) und reicht sie ueber
// den Outlet-Context an die Seiten. Die Seiten selbst — Spiegel (/), Quests
// (/quests), Analyse (/analyse), Fahrten (/fahrten), Fahrt-Detail
// (/fahrten/:id), Profil (/profil) — rendern nur ihren Ausschnitt und rufen
// bei Aenderungen refresh() auf. Identitaet + Daten kommen aus der Session
// (/auth/me, /me/*), nie aus einer id in der URL.

import { useCallback, useEffect, useState } from "react";
import {
  BrowserRouter,
  NavLink,
  Outlet,
  Route,
  Routes,
  useNavigate,
  useOutletContext,
  useParams,
} from "react-router-dom";
import * as api from "./api";
import MirrorFigure from "./MirrorFigure";
import ProgressCharts from "./ProgressCharts";
import type { LoginPayload, Quests, RegisterPayload, Ride, Status, User } from "./types";

const STUFEN_NAMEN: Record<string, string> = {
  NEULING: "Neuling",
  WANDERER: "Wanderer",
  PFADFINDER: "Pfadfinder",
  VETERAN: "Veteran",
  GRENZGAENGER: "Grenzgänger",
  LEGENDE: "Legende",
};

const QUEST_ICONS: Record<string, string> = {
  onboarding: "🗺️",
  recovery: "🏕️",
  zone2_patrol: "🐎",
  hill_boss: "⚔️",
  sprint_ambush: "⚡",
  exploration: "🧭",
};

// Die drei Skill-Trees (§12). Zwei Beschriftungen, weil dieselben drei Trees an
// zwei Stellen zwei verschiedene Dinge bedeuten:
//   `label` — im Spiegel: was du BIST. Gemessen, allein vom Auto-Skilling vergeben.
//   `goal`  — beim Fokus: was du WERDEN willst. Deklariert, lenkt nur die Quests.
// Die `key`-Werte sind der Vertrag zum Backend-Enum und dürfen nicht wandern.
const SKILL_TREES = [
  { key: "climber", label: "Berg", goal: "Am Berg stärker werden", icon: "🏔️" },
  { key: "sprinter", label: "Antritt", goal: "Antritt & Spritzigkeit", icon: "⚡" },
  { key: "rouleur", label: "Ausdauer", goal: "Ausdauer & Grundlage", icon: "🛞" },
] as const;

// Unterstufen (§6) zählen absteigend wie in League/Rocket League: III -> II -> I.
const ROEMISCH: Record<number, string> = { 1: "I", 2: "II", 3: "III" };

export default function App() {
  // undefined = Anmeldung wird noch geprüft (/auth/me), null = nicht angemeldet.
  const [user, setUser] = useState<User | null | undefined>(undefined);

  useEffect(() => {
    api.me().then(setUser).catch(() => setUser(null));
  }, []);

  if (user === undefined) {
    return (
      <main className="onboarding">
        <h1>🚴 Saddlequest</h1>
        <p className="tagline">Lade…</p>
      </main>
    );
  }
  if (user === null) {
    return <AuthGate onAuthed={setUser} />;
  }
  return (
    <BrowserRouter>
      <Routes>
        <Route
          element={
            <Layout
              onLogout={() => void api.logout().finally(() => setUser(null))}
              onDelete={() => void api.deleteAccount().finally(() => setUser(null))}
            />
          }
        >
          <Route index element={<HomePage />} />
          <Route path="quests" element={<QuestsPage />} />
          <Route path="analyse" element={<AnalysePage />} />
          <Route path="fahrten" element={<FahrtenPage />} />
          <Route path="fahrten/:id" element={<FahrtDetailPage />} />
          <Route path="profil" element={<ProfilPage />} />
          <Route path="*" element={<HomePage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

// --- Anmeldung / Registrierung ----------------------------------------------------

function AuthGate({ onAuthed }: { onAuthed: (user: User) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  return mode === "login" ? (
    <Login onAuthed={onAuthed} toRegister={() => setMode("register")} />
  ) : (
    <Onboarding onCreated={onAuthed} toLogin={() => setMode("login")} />
  );
}

function Login({
  onAuthed,
  toRegister,
}: {
  onAuthed: (user: User) => void;
  toRegister: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const payload: LoginPayload = {
      identifier: String(data.get("identifier")),
      password: String(data.get("password")),
      remember_me: data.get("remember_me") === "on",
    };
    setBusy(true);
    setError(null);
    try {
      onAuthed(await api.login(payload));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="onboarding">
      <h1>🚴 Saddlequest</h1>
      <p className="tagline">Willkommen zurück — steig wieder in den Sattel.</p>
      <form onSubmit={handleSubmit} className="card form">
        <label>
          E-Mail oder Nutzername
          <input name="identifier" required autoComplete="username" />
        </label>
        <label>
          Passwort
          <input name="password" type="password" required autoComplete="current-password" />
        </label>
        <label className="check">
          <input name="remember_me" type="checkbox" defaultChecked />
          Angemeldet bleiben
        </label>
        <button type="submit" disabled={busy}>
          {busy ? "Melde an…" : "Anmelden"}
        </button>
        {error && <p className="error">{error}</p>}
      </form>
      <p className="switch">
        Noch kein Konto?{" "}
        <button type="button" className="linklike" onClick={toRegister}>
          Jetzt registrieren
        </button>
      </p>
    </main>
  );
}

function Onboarding({
  onCreated,
  toLogin,
}: {
  onCreated: (user: User) => void;
  toLogin: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const focus = String(data.get("focus") ?? "");
    const payload: RegisterPayload = {
      email: String(data.get("email")),
      username: String(data.get("username")),
      password: String(data.get("password")),
      name: String(data.get("name")),
      rider_weight_kg: Number(data.get("rider_weight_kg")),
      bike_weight_kg: Number(data.get("bike_weight_kg")),
      bike_type: String(data.get("bike_type")),
      sex: String(data.get("sex")),
      birth_year: Number(data.get("birth_year")),
      focus: focus === "" ? null : focus,
    };
    setBusy(true);
    setError(null);
    try {
      onCreated(await api.register(payload));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="onboarding">
      <h1>🚴 Saddlequest</h1>
      <p className="tagline">
        Deine echten Touren werden eine Heldenreise. Erzähl uns, wer da in den Sattel steigt.
      </p>
      <form onSubmit={handleSubmit} className="card form">
        <label>
          E-Mail
          <input name="email" type="email" required autoComplete="email" />
          <span className="field-hint">
            Wird noch nicht verifiziert — dient als Anmeldung und späterer
            Wiederherstellungskontakt.
          </span>
        </label>
        <label>
          Nutzername
          <input name="username" required minLength={3} maxLength={40} autoComplete="username" />
        </label>
        <label>
          Passwort
          <input name="password" type="password" required minLength={8} autoComplete="new-password" />
        </label>
        <label>
          Name
          <input name="name" required maxLength={80} placeholder="Held:in" />
        </label>
        <label>
          Dein Gewicht (kg) — der größte Hebel fürs Watt-Modell
          <input name="rider_weight_kg" type="number" step="0.1" min="30" max="200" required />
        </label>
        <label>
          Radgewicht (kg)
          <input name="bike_weight_kg" type="number" step="0.1" min="5" max="30" defaultValue="10" />
        </label>
        <label>
          Radtyp
          <select name="bike_type" defaultValue="gravel">
            <option value="road">Rennrad</option>
            <option value="gravel">Gravel</option>
            <option value="mtb">MTB</option>
          </select>
        </label>
        <label>
          Geschlecht (für die faire Einstufung)
          <select name="sex" defaultValue="male">
            <option value="male">männlich</option>
            <option value="female">weiblich</option>
          </select>
        </label>
        <label>
          Geburtsjahr (fürs Age-Grading — nie fürs Watt-Modell)
          <input name="birth_year" type="number" min="1900" max="2100" required />
        </label>
        <label>
          Worauf willst du dich konzentrieren? (optional)
          <select name="focus" defaultValue="">
            <option value="">Noch keine Ahnung — entscheide ich später</option>
            {SKILL_TREES.map((tree) => (
              <option key={tree.key} value={tree.key}>
                {tree.icon} {tree.goal}
              </option>
            ))}
          </select>
          <span className="field-hint">
            Deine Wahl, nicht unsere Messung — sie lenkt später, welche Bosse dich finden.
            Die ersten drei Fahrten sind für alle gleich: Das ist die Aufnahmeprüfung, und
            sie muss vergleichbar bleiben. Danach greift dein Fokus. Änderbar ist er jederzeit.
          </span>
        </label>
        <button type="submit" disabled={busy}>
          {busy ? "Erstelle…" : "Heldenreise beginnen"}
        </button>
        {error && <p className="error">{error}</p>}
      </form>
      <p className="switch">
        Schon ein Konto?{" "}
        <button type="button" className="linklike" onClick={toLogin}>
          Anmelden
        </button>
      </p>
    </main>
  );
}

// --- Layout-Schale: Navigation + gemeinsam geladene Daten -------------------------

// Was die Seiten aus dem Outlet-Context bekommen. Einmal in der Schale geladen,
// damit ein Seitenwechsel nicht jedes Mal neu holt; refresh() nach jeder
// Aenderung (Upload, RPE, Fokus).
interface DashContext {
  user: User;
  status: Status | null;
  quests: Quests | null;
  rides: Ride[];
  error: string | null;
  refresh: () => Promise<void>;
}

function useDash(): DashContext {
  return useOutletContext<DashContext>();
}

const NAV = [
  { to: "/", label: "Spiegel", icon: "🪞", end: true },
  { to: "/quests", label: "Quests", icon: "📜", end: false },
  { to: "/analyse", label: "Analyse", icon: "📈", end: false },
  { to: "/fahrten", label: "Fahrten", icon: "🚵", end: false },
  { to: "/profil", label: "Profil", icon: "🎽", end: false },
] as const;

function Layout({ onLogout, onDelete }: { onLogout: () => void; onDelete: () => void }) {
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [quests, setQuests] = useState<Quests | null>(null);
  const [rides, setRides] = useState<Ride[]>([]);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [u, s, q, r] = await Promise.all([
        api.me(),
        api.getStatus(),
        api.getQuests(),
        api.listRides(),
      ]);
      setUser(u);
      setStatus(s);
      setQuests(q);
      setRides(r);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  if (!user) {
    return (
      <main className="dashboard">
        <p>{error ?? "Lade…"}</p>
      </main>
    );
  }

  const ctx: DashContext = { user, status, quests, rides, error, refresh };

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">🚴 Saddlequest</div>
        <nav className="mainnav">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => `navlink${isActive ? " navlink-active" : ""}`}
            >
              <span aria-hidden>{item.icon}</span> {item.label}
            </NavLink>
          ))}
        </nav>
        <button className="linkish" onClick={onLogout}>
          abmelden
        </button>
      </header>
      <main className="dashboard">
        {error && <p className="error">{error}</p>}
        <Outlet context={{ ...ctx, onDelete }} />
      </main>
    </div>
  );
}

// --- Seite: Spiegel (/) -----------------------------------------------------------

function HomePage() {
  const { user, status, refresh } = useDash();
  const [error, setError] = useState<string | null>(null);

  async function handleFocus(tree: string) {
    setError(null);
    try {
      await api.setFocus(status?.focus === tree ? null : tree);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  const stufe = status?.form_stufe
    ? `${STUFEN_NAMEN[status.form_stufe] ?? status.form_stufe}${
        status.form_division ? ` ${ROEMISCH[status.form_division]}` : ""
      }`
    : null;

  if (!status) {
    return <p>Lade Spiegel…</p>;
  }

  return (
    <>
      {error && <p className="error">{error}</p>}
      <section className="card">
        <div className="hero">
          <span className="hero-name">{user.name}</span>
          <span className={`badge ${stufe ? "badge-stufe" : "badge-neu"}`}>
            {stufe ?? "Noch nicht eingestuft"}
          </span>
        </div>
        <h2>Dein Spiegel</h2>
        <div className="mirror-layout">
          <MirrorFigure status={status} />
          <div className="mirror-data">
            <div className="level-row">
              <span className="level-big">⭐ Level {status.level}</span>
              <span className="level-total">{Math.round(status.total_xp)} XP gesamt</span>
            </div>
            <div className="bar-row">
              <span className="bar-label">Nächstes Level</span>
              <div className="bar-track">
                <div
                  className="bar-fill bar-xp"
                  style={{
                    width: `${Math.max(
                      2,
                      Math.min(100, (status.xp_into_level / status.xp_for_next_level) * 100),
                    )}%`,
                  }}
                />
              </div>
              <span className="bar-value bar-value-wide">
                {Math.round(status.xp_into_level)}/{Math.round(status.xp_for_next_level)} XP
              </span>
            </div>
            <p className="reason">
              Woher deine Stärke kommt — gemessen aus jeder Fahrt, nicht gewählt: Berg zählt
              echte Hubarbeit, Antritt echte Spitzen, Ausdauer den Rest.
            </p>
            <div className="bars">
              {SKILL_TREES.map((tree) => {
                const value = status.skills[tree.key] ?? 0;
                const max = Math.max(1, ...SKILL_TREES.map((t) => status.skills[t.key] ?? 0));
                return (
                  <div className="bar-row" key={tree.key}>
                    <span className="bar-label">
                      {tree.icon} {tree.label}
                    </span>
                    <div className="bar-track">
                      <div className="bar-fill bar-skill" style={{ width: `${(value / max) * 100}%` }} />
                    </div>
                    <span className="bar-value">{Math.round(value)}</span>
                  </div>
                );
              })}
            </div>
            <p className="revier">
              {status.terrain
                ? `Dein Revier: ${
                    status.terrain === "huegelig" ? "hügelig" : "flach"
                  } — im Schnitt ${status.terrain_median_m_per_km ?? 0} Höhenmeter je km über ${
                    status.terrain_sample_size
                  } ${status.terrain_sample_size === 1 ? "Fahrt" : "Fahrten"}. ${
                    status.terrain === "huegelig"
                      ? "Der Boss ruft dich an den Anstieg."
                      : "Der Boss schickt dich auf die lange Gerade, nicht an einen Berg, den es hier nicht gibt."
                  }`
                : "Dein Revier ist noch unbekannt — sobald eine Fahrt mit Höhendaten da ist, erkennt Saddlequest flaches von hügeligem Gelände und passt den harten Boss daran an."}
            </p>
            <div className="focus-row">
              <span className="bar-label">Ich will …</span>
              {SKILL_TREES.map((tree) => (
                <button
                  key={tree.key}
                  className={`focus-btn ${status.focus === tree.key ? "focus-active" : ""}`}
                  onClick={() => void handleFocus(tree.key)}
                  title={tree.goal}
                >
                  {tree.icon} {tree.goal}
                  {!status.focus && status.suggested_focus === tree.key ? " ·  Vorschlag" : ""}
                </button>
              ))}
            </div>
            <p className="reason">
              {status.focus
                ? status.form_stufe
                  ? "Dein Fokus lenkt die harten Quests — Punkte fließen weiter dorthin, wo du wirklich fährst."
                  : "Gemerkt. Er greift, sobald die Aufnahmeprüfung durch ist: Die ersten drei Fahrten sind für alle gleich, sonst wäre die Einstufung nicht vergleichbar."
                : status.suggested_focus
                  ? `Dein Fahren zeigt bisher vor allem ${
                      SKILL_TREES.find((t) => t.key === status.suggested_focus)?.label ?? ""
                    } — such dir aus, ob du das ausbauen oder etwas anderes werden willst.`
                  : "Optional: Sag, was du werden willst — es lenkt, welche Bosse dich finden. Ohne Fokus geht es auch."}
            </p>
          </div>
        </div>
        {status.ftp_w ? (
          <p>
            Schwelle <strong>{Math.round(status.ftp_w)} W</strong>
            {" · "}
            <strong>{status.wkg_age_graded?.toFixed(2)} W/kg</strong> (age-graded)
            {" · "}
            {status.ride_count} {status.ride_count === 1 ? "Fahrt" : "Fahrten"}
            {status.lthr_bpm ? (
              <>
                {" · "}
                <strong>❤️ {Math.round(status.lthr_bpm)} bpm</strong> Schwellen-HF
              </>
            ) : null}
          </p>
        ) : (
          <p>Noch keine Schwelle — fahre die Aufnahmeprüfung (mind. 20 Minuten am Stück).</p>
        )}
        {status.form_progress !== null && (
          <div className="bar-row">
            <span className="bar-label">Form-XP</span>
            <div className="bar-track">
              <div className="bar-fill bar-form" style={{ width: `${Math.max(2, status.form_progress * 100)}%` }} />
            </div>
            <span className="bar-value">{Math.round(status.form_progress * 100)} %</span>
          </div>
        )}
        {status.fitness !== null && status.fatigue !== null && status.freshness !== null && (
          <div className="bars">
            <Bar label="Form" value={status.fitness} max={barMax(status)} tone="form" />
            <Bar label="Ermüdung" value={status.fatigue} max={barMax(status)} tone="fatigue" />
            {status.mana !== null && (
              <>
                <div className="bar-row">
                  <span className="bar-label">Mana</span>
                  <div className="bar-track">
                    <div
                      className={`bar-fill ${status.mana >= 0.5 ? "bar-mana" : "bar-mana-low"}`}
                      style={{ width: `${Math.max(2, status.mana * 100)}%` }}
                    />
                  </div>
                  <span className="bar-value">{Math.round(status.mana * 100)} %</span>
                </div>
                <p className={status.mana >= 0.5 ? "mana mana-ok" : "mana mana-low"}>{manaWort(status.mana)}</p>
                {status.form_ramp_up && (
                  <p className="mana-hinweis">
                    Deine Werte schwingen sich noch ein: Die Form baut sich über ~6 Wochen auf —
                    so lange liest sich das Mana etwas strenger, als dein Körper es ist.
                  </p>
                )}
              </>
            )}
          </div>
        )}
      </section>
    </>
  );
}

// --- Seite: Quests (/quests) ------------------------------------------------------

function QuestsPage() {
  const { quests } = useDash();
  if (!quests) {
    return <p>Lade Quests…</p>;
  }
  return (
    <>
      <section className="card quest">
        <h2>
          {QUEST_ICONS[quests.daily.quest_type] ?? "📜"} Heutige Quest: {quests.daily.title}
        </h2>
        <p>{quests.daily.narrative}</p>
        <p className="reason">{quests.daily.reason}</p>
        <details>
          <summary>Was steckt dahinter?</summary>
          <p>{quests.daily.workout}</p>
        </details>
      </section>

      {quests.weekly && (
        <section className="card">
          <h2>🏹 {quests.weekly.title}</h2>
          <p>{quests.weekly.narrative}</p>
          <p>
            Fortschritt: <strong>{quests.weekly.rides_done}/{quests.weekly.rides_target}</strong>{" "}
            Ausfahrten · <strong>{quests.weekly.hard_rides_done}/{quests.weekly.hard_rides_target}</strong>{" "}
            Bossfights
          </p>
        </section>
      )}

      {quests.exploration && (
        <section className="card quest">
          <h2>
            {QUEST_ICONS.exploration} {quests.exploration.quest.title}
            {quests.exploration.completed && (
              <span className="badge badge-stufe explored-badge">✓ entdeckt</span>
            )}
          </h2>
          <p>{quests.exploration.quest.narrative}</p>
          <p className="reason">{quests.exploration.quest.reason}</p>
          <p>
            Bisher erkundet: <strong>{quests.exploration.explored_cell_count}</strong> Schotter-Felder
            {quests.exploration.last_new_gravel_m !== null && (
              <>
                {" · "}zuletzt{" "}
                <strong>{Math.round(quests.exploration.last_new_gravel_m)} m</strong> Neuland
              </>
            )}
          </p>
          <details>
            <summary>Was steckt dahinter?</summary>
            <p>{quests.exploration.quest.workout}</p>
          </details>
        </section>
      )}
    </>
  );
}

// --- Seite: Analyse (/analyse) ----------------------------------------------------

function AnalysePage() {
  const { rides } = useDash();
  if (rides.length === 0) {
    return (
      <section className="card">
        <h2>📈 Analyse</h2>
        <p>Noch keine Fahrten — lade unter „Fahrten“ deine erste Tour hoch, dann wächst hier die Kurve.</p>
      </section>
    );
  }
  return <ProgressCharts />;
}

// --- Seite: Fahrten (/fahrten): Upload + Liste ------------------------------------

function FahrtenPage() {
  const { rides, refresh } = useDash();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [useOsm, setUseOsm] = useState(true);
  const [rpeAsk, setRpeAsk] = useState<Ride | null>(null);

  async function handleUpload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const ride = await api.uploadRide(file, useOsm);
      await refresh();
      setRpeAsk(ride);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setUploading(false);
    }
  }

  async function handleRpe(ride: Ride, rpe: number) {
    setError(null);
    try {
      await api.setRideRpe(ride.id, rpe);
      setRpeAsk(null);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    <>
      {error && <p className="error">{error}</p>}

      {rpeAsk && (
        <section className="card quest">
          <h2>🔥 Wie hart war das?</h2>
          <p>
            {rpeAsk.name ?? "Deine Fahrt"} · {Math.round(rpeAsk.duration_s / 60)} min — dein Gefühl
            zählt: 1 = ganz locker, 10 = alles gegeben.
          </p>
          <div className="rpe-scale">
            {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => (
              <button key={n} className="rpe-btn" onClick={() => void handleRpe(rpeAsk, n)}>
                {n}
              </button>
            ))}
          </div>
          <p className="reason">
            Deine Antwort schärft die Belastungs-Schätzung — GPS allein sieht nicht alles.
          </p>
          <button className="linkish" onClick={() => setRpeAsk(null)}>
            später beantworten
          </button>
        </section>
      )}

      <section className="card">
        <h2>Fahrt importieren</h2>
        <label className="upload">
          <input type="file" accept=".gpx,.fit,.tcx" onChange={handleUpload} disabled={uploading} />
          {uploading ? "Verarbeite Fahrt…" : "GPX-, FIT- oder TCX-Datei wählen"}
        </label>
        <label className="osm-toggle">
          <input type="checkbox" checked={useOsm} onChange={(e) => setUseOsm(e.target.checked)} />
          Untergrund via OpenStreetMap erkennen (braucht Internet)
        </label>
      </section>

      {rides.length > 0 && (
        <section className="card">
          <h2>Fahrtenlog</h2>
          <table>
            <thead>
              <tr>
                <th>Datum</th>
                <th>Name</th>
                <th>km</th>
                <th>Dauer</th>
                <th>Score</th>
                <th>Quelle</th>
                <th>Neuland</th>
                <th>RPE</th>
              </tr>
            </thead>
            <tbody>
              {[...rides].reverse().map((ride) => (
                <tr
                  key={ride.id}
                  className="ride-row"
                  onClick={() => navigate(`/fahrten/${ride.id}`)}
                  title="Zur Traineranalyse"
                >
                  <td>{new Date(ride.start_time).toLocaleDateString("de-DE")}</td>
                  <td>{ride.name ?? "—"}</td>
                  <td>{(ride.distance_m / 1000).toFixed(1)}</td>
                  <td>{Math.round(ride.duration_s / 60)} min</td>
                  <td>{ride.effort_score !== null ? Math.round(ride.effort_score) : "—"}</td>
                  <td
                    title={
                      (ride.is_ebike
                        ? "E-Bike: ohne Powermeter keine Watt-Kennzahlen — die Physik kann Motor und Beine nicht trennen (§6). "
                        : "") +
                      (ride.score_source === "power"
                        ? "Powermeter (Goldstandard)"
                        : ride.score_source === "hr"
                          ? "Herzfrequenz (innere Last)"
                          : "Physik-Schätzung aus GPS")
                    }
                  >
                    {ride.is_ebike ? "🔋 " : ""}
                    {ride.score_source === "power"
                      ? "⚡ Watt"
                      : ride.score_source === "hr"
                        ? "❤️ HF"
                        : "GPS"}
                  </td>
                  <td title="Neu befahrener Schotter (§10)">
                    {ride.new_gravel_m ? `🧭 ${Math.round(ride.new_gravel_m)} m` : "—"}
                  </td>
                  <td onClick={(e) => e.stopPropagation()}>
                    {ride.rpe !== null ? (
                      ride.rpe
                    ) : (
                      <button className="linkish" onClick={() => setRpeAsk(ride)}>
                        beantworten
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </>
  );
}

// --- Seite: Fahrt-Detail (/fahrten/:id): Traineranalyse ---------------------------

function FahrtDetailPage() {
  const { rides } = useDash();
  const navigate = useNavigate();
  const { id } = useParams();
  const ride = rides.find((r) => String(r.id) === id);

  if (!ride) {
    return (
      <section className="card">
        <p>Diese Fahrt gibt es nicht (mehr).</p>
        <button className="linkish" onClick={() => navigate("/fahrten")}>
          zurück zu den Fahrten
        </button>
      </section>
    );
  }

  const netto =
    ride.moving_time_s && ride.moving_time_s > 0
      ? (ride.distance_m / ride.moving_time_s) * 3.6
      : null;

  return (
    <>
      <button className="linkish" onClick={() => navigate("/fahrten")}>
        ← Fahrten
      </button>
      <section className="card">
        <h2>
          {ride.is_ebike ? "🔋 " : "🚴 "}
          {ride.name ?? "Fahrt"}{" "}
          <span className="hero-name">{new Date(ride.start_time).toLocaleDateString("de-DE")}</span>
        </h2>
        <div className="kennzahlen">
          <Kennzahl label="Distanz" value={`${(ride.distance_m / 1000).toFixed(1)} km`} />
          <Kennzahl label="Dauer (brutto)" value={`${Math.round(ride.duration_s / 60)} min`} />
          {netto !== null && <Kennzahl label="Netto-Schnitt" value={`${netto.toFixed(1)} km/h`} />}
          {ride.top_speed_mps !== null && (
            <Kennzahl label="Spitze (5 s)" value={`${(ride.top_speed_mps * 3.6).toFixed(1)} km/h`} />
          )}
          {ride.effort_score !== null && (
            <Kennzahl label="Effort-Score" value={`${Math.round(ride.effort_score)}`} />
          )}
          {ride.best_20min_w !== null && (
            <Kennzahl label="Beste 20 min" value={`${Math.round(ride.best_20min_w)} W`} />
          )}
          {ride.normalized_power_w !== null && (
            <Kennzahl label="Normalized Power" value={`${Math.round(ride.normalized_power_w)} W`} />
          )}
          {ride.best_20min_hr != null && (
            <Kennzahl label="Beste 20 min HF" value={`${Math.round(ride.best_20min_hr)} bpm`} />
          )}
          {ride.new_gravel_m ? (
            <Kennzahl label="Neuland" value={`🧭 ${Math.round(ride.new_gravel_m)} m`} />
          ) : null}
          <Kennzahl label="RPE" value={ride.rpe !== null ? `${ride.rpe}/10` : "—"} />
        </div>
      </section>

      {Object.keys(ride.skill_points).length > 0 && (
        <section className="card">
          <h2>Skillpunkte dieser Fahrt (§12)</h2>
          <div className="bars">
            {SKILL_TREES.map((tree) => {
              const value = ride.skill_points[tree.key] ?? 0;
              const max = Math.max(1, ...SKILL_TREES.map((t) => ride.skill_points[t.key] ?? 0));
              return (
                <div className="bar-row" key={tree.key}>
                  <span className="bar-label">
                    {tree.icon} {tree.label}
                  </span>
                  <div className="bar-track">
                    <div className="bar-fill bar-skill" style={{ width: `${(value / max) * 100}%` }} />
                  </div>
                  <span className="bar-value">{Math.round(value)}</span>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Karte + Höhen-/Watt-/Puls-Kurven kommen mit den gespeicherten
          Zeitreihen (Schritt d). Bis dahin — und für Altfahrten, deren
          Trackpunkte nach dem Upload gelöscht wurden — bleiben es die
          Kennzahlen oben (§3: nichts behaupten, was es nicht gibt). */}
      <section className="card muted">
        <h2>🗺️ Karte & Kurven</h2>
        <p className="reason">
          Deine gefahrene Route auf der Karte sowie Höhen-, Watt- und Puls-Kurven folgen, sobald
          Saddlequest die verdichtete Zeitreihe jeder Fahrt speichert (in Arbeit). Fahrten, die
          davor hochgeladen wurden, zeigen dauerhaft nur die Kennzahlen — ihre Trackpunkte wurden
          nach dem Upload gelöscht und lassen sich nicht nachträglich rekonstruieren.
        </p>
      </section>
    </>
  );
}

function Kennzahl({ label, value }: { label: string; value: string }) {
  return (
    <div className="kennzahl">
      <span className="kennzahl-label">{label}</span>
      <span className="kennzahl-value">{value}</span>
    </div>
  );
}

// --- Seite: Profil / Stall (/profil) ----------------------------------------------

function ProfilPage() {
  const { user, status } = useDash();
  // onDelete steckt zusaetzlich im Outlet-Context (Layout reicht es durch).
  const { onDelete } = useOutletContext<DashContext & { onDelete: () => void }>();

  return (
    <section className="card">
      <h2>🎽 Dein Stall</h2>
      <dl className="profil">
        <dt>Name</dt>
        <dd>{user.name}</dd>
        <dt>Nutzername</dt>
        <dd>{user.username ?? "—"}</dd>
        <dt>E-Mail</dt>
        <dd>{user.email ?? "—"}</dd>
        <dt>Gewicht</dt>
        <dd>{user.rider_weight_kg} kg (Fahrer) · {user.bike_weight_kg} kg (Rad)</dd>
        <dt>Radtyp</dt>
        <dd>{user.bike_type}</dd>
        <dt>Fahrten</dt>
        <dd>{status?.ride_count ?? 0}</dd>
      </dl>
      <p className="reason">
        Fokus änderst du im Spiegel („Ich will …“). Die Einstellungen von Gewicht und Rad landen
        in einem späteren Ausbau hier — sie sind der größte Hebel fürs Watt-Modell.
      </p>
      <button
        className="linkish danger"
        onClick={() => {
          if (
            window.confirm(
              "Konto und ALLE Fahrten unwiderruflich löschen? Das lässt sich nicht rückgängig machen.",
            )
          ) {
            onDelete();
          }
        }}
      >
        Konto löschen
      </button>
    </section>
  );
}

// --- kleine Helfer ----------------------------------------------------------------

function manaWort(mana: number): string {
  if (mana >= 0.85) return "Mana voll — ein Boss wartet.";
  if (mana >= 0.5) return "Mana gefüllt — du bist bereit.";
  if (mana >= 0.25) return "Mana zehrt — halte es locker.";
  return "Mana leer — Zeit für die Rast am Lagerfeuer.";
}

function barMax(status: Status): number {
  return Math.max(20, status.fitness ?? 0, status.fatigue ?? 0);
}

function Bar({ label, value, max, tone }: { label: string; value: number; max: number; tone: string }) {
  const percent = Math.max(2, Math.min(100, (value / max) * 100));
  return (
    <div className="bar-row">
      <span className="bar-label">{label}</span>
      <div className="bar-track">
        <div className={`bar-fill bar-${tone}`} style={{ width: `${percent}%` }} />
      </div>
      <span className="bar-value">{value.toFixed(1)}</span>
    </div>
  );
}
