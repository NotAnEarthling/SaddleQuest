// Landingpage (/) — Kurzerklaerung + kombinierte Anmelde-/Registriermaske.
// Uebernommen aus design/Landing.dc.html.
//
// Zwei Festlegungen, die vom Entwurf abweichen:
//
// 1. Heldenname UND Nutzername waeren doppelt gemoppelt — entschieden am
//    23.07.2026: Es gibt nur noch den Benutzernamen, er ist zugleich der
//    Anzeigename. Das Backend hat weiterhin beide Felder (`username` fuers
//    Anmelden, `name` fuers Anzeigen); wir schicken schlicht denselben Wert.
//    Preis dieser Vereinfachung: `username` laesst nur Buchstaben, Zahlen,
//    - und _ zu (api/schemas.py), Leerzeichen und Umlaute fallen damit weg.
//
// 2. Das Registrieren ist zweistufig. Der Entwurf fragt Gewicht, Geschlecht
//    und Geburtsjahr nicht ab, die API braucht sie aber — und PROJECT.md §16
//    nennt das Gewicht ausdruecklich Pflichtfeld, weil es der groesste Hebel
//    im Watt-Modell ist. Schritt 1 ist der Entwurf, Schritt 2 holt den
//    Steckbrief nach, damit die Physik nicht auf Annahmen laufen muss.

import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import ConsentChecks, { consentFromForm } from "../components/ConsentChecks";
import { useAuth } from "../hooks/useAuth";
import { skillTrees } from "../labels";
import { useT } from "../i18n";

type Mode = "login" | "register";
type Step = "credentials" | "profile";

export default function Landing() {
  const { login, register } = useAuth();
  const tf = useT();
  const SKILL_TREES = skillTrees(tf);
  const [mode, setMode] = useState<Mode>("login");
  const [step, setStep] = useState<Step>("credentials");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [forgot, setForgot] = useState(false);
  const [forgotUser, setForgotUser] = useState(false);
  // „Eingeloggt bleiben" ist im Entwurf vorbelegt (state.rememberMe = true).
  const [remember, setRemember] = useState(true);
  // Nur für den Eltern-Hinweis an den Zustimmungs-Häkchen (ConsentChecks).
  const [birthYear, setBirthYear] = useState<number | null>(null);

  // Schritt 1 des Registrierens haelt seine Werte, bis Schritt 2 abschickt.
  const [draft, setDraft] = useState({ username: "", email: "", password: "" });

  const isLogin = mode === "login";

  function switchMode(next: Mode) {
    setMode(next);
    setStep("credentials");
    setError(null);
    setForgot(false);
    setForgotUser(false);
  }

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await login({
        identifier: String(data.get("identifier")),
        password: String(data.get("password")),
        // Steuert serverseitig, ob es ein dauerhaftes Cookie gibt oder nur
        // eines bis zum Schliessen des Browsers (api/routes/common.py _issue_session).
        remember_me: remember,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  function handleCredentials(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setDraft({
      username: String(data.get("username")).trim(),
      email: String(data.get("email")),
      password: String(data.get("password")),
    });
    setError(null);
    setStep("profile");
  }

  async function handleProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const focus = String(data.get("focus") ?? "");
    setBusy(true);
    setError(null);
    try {
      await register({
        email: draft.email,
        password: draft.password,
        // Ein Name, zwei Felder: `username` meldet an, `name` steht in der
        // Oberflaeche. Beide bekommen denselben Wert (siehe Kopfkommentar).
        username: draft.username,
        name: draft.username,
        rider_weight_kg: Number(data.get("rider_weight_kg")),
        bike_weight_kg: Number(data.get("bike_weight_kg")),
        bike_type: String(data.get("bike_type")),
        sex: String(data.get("sex")),
        birth_year: Number(data.get("birth_year")),
        focus: focus === "" ? null : focus,
        is_ebike: data.get("is_ebike") === "on",
        ...consentFromForm(data),
      });
      // Weiterleitung nach /onboarding macht der Guard in App.tsx: der frische
      // Nutzer hat 0 Fahrten, also ist die Aufnahmepruefung offen.
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      // Zurueck auf Schritt 1 waere gemein — die Eingaben blieben ja gueltig.
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="sq-landing">
      <div className="sq-landing-row">
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 10,
            fontFamily: "var(--font-heading)",
            fontSize: 23,
            color: "var(--color-accent)",
          }}
        >
          <span aria-hidden>🚴</span> Saddlequest
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 22, fontSize: 15 }}>
          <a href="#features">{tf("landing.howItWorks")}</a>
          <a href="#auth" style={{ fontWeight: 600 }} onClick={() => switchMode("login")}>
            {tf("landing.signIn")}
          </a>
        </div>
      </div>

      {/* Titelbild: das Rad als Miniatur-Diorama bei Nacht, ein fertiges Standbild aus Blender
          (art/3d/hero_scene.py). Rein dekorativ, daher alt="". Am Handy der quadratische
          Ausschnitt, damit das Rad nicht winzig wird. */}
      <picture className="sq-landing-hero" aria-hidden>
        <source media="(max-width: 899px)" srcSet="/hero/titelbild-quadrat-900.webp" />
        <img
          src="/hero/titelbild-1280.webp"
          srcSet="/hero/titelbild-1280.webp 1280w, /hero/titelbild-2560.webp 2560w"
          sizes="100vw"
          alt=""
          decoding="async"
          fetchPriority="high"
        />
      </picture>

      <div className="sq-landing-grid">
        {/* Erklärung */}
        <div style={{ display: "flex", flexDirection: "column", gap: 26 }}>
          <span
            style={{
              alignSelf: "flex-start",
              background: "var(--color-accent-2-100)",
              color: "var(--color-accent-2-800)",
              border: "1.5px solid var(--color-accent-2-300)",
              fontSize: 13,
              fontWeight: 700,
              padding: "6px 16px",
              borderRadius: 999,
            }}
          >
            {tf("landing.badge")}
          </span>
          <h1 className="sq-landing-claim">{tf("landing.claim")}</h1>
          <p
            style={{
              fontSize: 18,
              lineHeight: 1.55,
              color: "var(--color-neutral-700)",
              maxWidth: 520,
              margin: 0,
              textWrap: "pretty",
            }}
          >
            {tf("landing.lead")}
          </p>

          <div
            id="features"
            style={{ display: "flex", flexDirection: "column", gap: 14, marginTop: 4 }}
          >
            <Feature
              icon="🪞"
              title={tf("landing.f1title")}
              text={tf("landing.f1text")}
            />
            <Feature
              icon="⚔️"
              title={tf("landing.f2title")}
              text={tf("landing.f2text")}
            />
            <Feature
              icon="📈"
              title={tf("landing.f3title")}
              text={tf("landing.f3text")}
            />
          </div>
        </div>

        {/* Login / Registrieren */}
        <div id="auth" className="sq-auth-card">
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              gap: 6,
              marginBottom: 22,
            }}
          >
            <AuthCrest />
            <div style={{ fontFamily: "var(--font-heading)", fontSize: 22 }}>
              {isLogin ? tf("landing.welcomeBack") : tf("landing.createHero")}
            </div>
            <div
              style={{ fontSize: 14, color: "var(--color-neutral-600)", textAlign: "center" }}
            >
              {isLogin ? tf("landing.loginSub") : tf("landing.registerSub")}
            </div>
          </div>

          <div className="sq-seg" style={{ marginBottom: 22 }}>
            <button
              type="button"
              className={`sq-seg-opt${isLogin ? " active" : ""}`}
              onClick={() => switchMode("login")}
            >
              {tf("landing.signIn")}
            </button>
            <button
              type="button"
              className={`sq-seg-opt${isLogin ? "" : " active"}`}
              onClick={() => switchMode("register")}
            >
              {tf("landing.register")}
            </button>
          </div>

          {isLogin ? (
            forgot ? (
              <PasswordForgotten onBack={() => setForgot(false)} />
            ) : forgotUser ? (
              <UsernameForgotten onBack={() => setForgotUser(false)} />
            ) : (
              <form
                onSubmit={handleLogin}
                style={{ display: "flex", flexDirection: "column", gap: 14 }}
              >
                <Field label={tf("landing.emailOrUser")}>
                  <input
                    className="sq-input"
                    name="identifier"
                    type="text"
                    required
                    autoComplete="username"
                    placeholder={tf("landing.emailPlaceholder")}
                  />
                </Field>
                <Field label={tf("landing.password")}>
                  <input
                    className="sq-input"
                    name="password"
                    type="password"
                    required
                    autoComplete="current-password"
                    placeholder="••••••••"
                  />
                </Field>
                <div
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    gap: 10,
                    marginTop: -2,
                    alignItems: "flex-start",
                  }}
                >
                  <label className="sq-check">
                    <input
                      type="checkbox"
                      name="remember_me"
                      checked={remember}
                      onChange={(event) => setRemember(event.target.checked)}
                    />
                    <span className="box" aria-hidden>
                      <svg
                        width="13"
                        height="13"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="#fff"
                        strokeWidth="3.5"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      >
                        <polyline points="20 6 9 17 4 12" />
                      </svg>
                    </span>
                    <span>{tf("landing.stayLoggedIn")}</span>
                  </label>
                  <div style={{ display: "flex", gap: 16 }}>
                    <button
                      type="button"
                      className="btn btn-ghost"
                      style={{ fontSize: 13, padding: 0 }}
                      onClick={() => setForgot(true)}
                    >
                      {tf("landing.forgotPassword")}
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost"
                      style={{ fontSize: 13, padding: 0 }}
                      onClick={() => setForgotUser(true)}
                    >
                      {tf("landing.forgotUsername")}
                    </button>
                  </div>
                </div>
                {error && <p className="error">{error}</p>}
                <button
                  type="submit"
                  className="btn btn-primary btn-block"
                  style={{ marginTop: 4 }}
                  disabled={busy}
                >
                  {busy ? tf("landing.loggingIn") : tf("landing.signIn")}
                </button>
                <SwitchHint
                  hint={tf("landing.noAccount")}
                  action={tf("landing.registerNow")}
                  onClick={() => switchMode("register")}
                />
              </form>
            )
          ) : step === "credentials" ? (
            <form
              onSubmit={handleCredentials}
              style={{ display: "flex", flexDirection: "column", gap: 14 }}
            >
              <Field label={tf("landing.username")}>
                <input
                  className="sq-input"
                  name="username"
                  type="text"
                  required
                  minLength={3}
                  maxLength={40}
                  pattern="[A-Za-z0-9_\-]+"
                  autoComplete="username"
                  defaultValue={draft.username}
                  placeholder={tf("landing.usernamePlaceholder")}
                  title={tf("landing.usernameTitle")}
                />
                <span className="field-hint">
                  {tf("landing.usernameHintA")} <code>-</code> {tf("landing.usernameHintAnd")}{" "}
                  <code>_</code>.
                </span>
              </Field>
              <Field label={tf("landing.email")}>
                <input
                  className="sq-input"
                  name="email"
                  type="email"
                  required
                  autoComplete="email"
                  defaultValue={draft.email}
                  placeholder={tf("landing.emailPlaceholder")}
                />
              </Field>
              <Field label={tf("landing.password")}>
                <input
                  className="sq-input"
                  name="password"
                  type="password"
                  required
                  minLength={8}
                  autoComplete="new-password"
                  placeholder="••••••••"
                />
              </Field>
              {error && <p className="error">{error}</p>}
              <button type="submit" className="btn btn-primary btn-block" style={{ marginTop: 4 }}>
                {tf("landing.next")}
              </button>
              <SwitchHint
                hint={tf("landing.alreadyIn")}
                action={tf("landing.signIn")}
                onClick={() => switchMode("login")}
              />
            </form>
          ) : (
            <form
              onSubmit={handleProfile}
              style={{ display: "flex", flexDirection: "column", gap: 14 }}
            >
              <div style={{ fontSize: 14, color: "var(--color-neutral-700)" }}>
                {tf("landing.profileIntro")}
              </div>
              <Field label={tf("settings.equipment.weight")}>
                <input
                  className="sq-input"
                  name="rider_weight_kg"
                  type="number"
                  step="0.1"
                  min="30"
                  max="200"
                  required
                />
              </Field>
              <Field label={tf("settings.equipment.bikeWeight")}>
                <input
                  className="sq-input"
                  name="bike_weight_kg"
                  type="number"
                  step="0.1"
                  min="5"
                  max="30"
                  defaultValue="10"
                />
              </Field>
              <Field label={tf("settings.equipment.bikeType")}>
                <select className="sq-input" name="bike_type" defaultValue="gravel">
                  <option value="road">{tf("settings.equipment.road")}</option>
                  <option value="gravel">{tf("settings.equipment.gravel")}</option>
                  <option value="mtb">{tf("settings.equipment.mtb")}</option>
                </select>
              </Field>
              <label className="sq-checkline">
                <input type="checkbox" name="is_ebike" />
                <span>🔋 {tf("settings.equipment.ebike")}</span>
              </label>
              <Field label={tf("settings.grading.sex")}>
                <select className="sq-input" name="sex" defaultValue="male">
                  <option value="male">{tf("settings.grading.male")}</option>
                  <option value="female">{tf("settings.grading.female")}</option>
                </select>
              </Field>
              <Field label={tf("settings.grading.birthYear")}>
                <input
                  className="sq-input"
                  name="birth_year"
                  type="number"
                  min="1900"
                  max="2100"
                  required
                  onChange={(e) => setBirthYear(Number(e.target.value) || null)}
                />
              </Field>
              <Field label={tf("landing.focusLabel")}>
                <select className="sq-input" name="focus" defaultValue="">
                  <option value="">{tf("landing.focusDefault")}</option>
                  {SKILL_TREES.map((tree) => (
                    <option key={tree.key} value={tree.key}>
                      {tree.icon} {tree.goal}
                    </option>
                  ))}
                </select>
              </Field>
              <ConsentChecks birthYear={birthYear} />
              {error && <p className="error">{error}</p>}
              <button
                type="submit"
                className="btn btn-primary btn-block"
                style={{ marginTop: 4 }}
                disabled={busy}
              >
                {busy ? tf("landing.creating") : tf("landing.createAccount")}
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => {
                  setStep("credentials");
                  setError(null);
                }}
              >
                {tf("landing.back")}
              </button>
            </form>
          )}
        </div>
      </div>

      <div style={{ marginTop: "auto", borderTop: "1px solid var(--color-accent-200)" }}>
        <div
          className="sq-landing-row"
          style={{ flexWrap: "wrap", gap: 12, fontSize: 13, color: "var(--color-neutral-600)" }}
        >
          <span>© 2026 Saddlequest</span>
          <div style={{ display: "flex", gap: 20 }}>
            <Link to="/impressum">{tf("landing.footerImprint")}</Link>
            <Link to="/datenschutz">{tf("landing.footerPrivacy")}</Link>
            <Link to="/nutzungsbedingungen">{tf("landing.footerTerms")}</Link>
            <Link to="/impressum#kontakt">{tf("landing.footerContact")}</Link>
          </div>
        </div>
      </div>
    </section>
  );
}

function Feature({ icon, title, text }: { icon: string; title: string; text: string }) {
  return (
    <div style={{ display: "flex", gap: 14, alignItems: "center" }}>
      <span className="sq-feat-ic" aria-hidden>
        {icon}
      </span>
      <div>
        <div style={{ fontWeight: 700 }}>{title}</div>
        <div style={{ fontSize: 14, color: "var(--color-neutral-700)" }}>{text}</div>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label style={{ display: "block" }}>
      <span className="sq-label">{label}</span>
      {children}
    </label>
  );
}

function SwitchHint({
  hint,
  action,
  onClick,
}: {
  hint: string;
  action: string;
  onClick: () => void;
}) {
  return (
    <div
      style={{
        textAlign: "center",
        fontSize: 14,
        color: "var(--color-neutral-600)",
        marginTop: 4,
      }}
    >
      {hint}{" "}
      <button type="button" className="btn btn-ghost" style={{ fontWeight: 600 }} onClick={onClick}>
        {action}
      </button>
    </div>
  );
}

// Das Wappen ueber der Maske: derselbe Ring und dieselbe Rad-Silhouette wie auf
// dem Spiegel — nur klein. Der Ring steht hier fix, weil es vor der Anmeldung
// noch keinen Fortschritt zu zeigen gibt.
function AuthCrest() {
  return (
    <div style={{ position: "relative", width: 96, height: 96 }}>
      <div
        style={{
          position: "absolute",
          inset: 0,
          borderRadius: 999,
          background:
            "conic-gradient(var(--color-accent-2-300) 0% 47%, var(--color-accent) 47% 100%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: 7,
          borderRadius: 999,
          background: "var(--color-accent-2-100)",
          display: "flex",
          alignItems: "flex-end",
          justifyContent: "center",
          overflow: "hidden",
        }}
      >
        <svg viewBox="0 0 240 170" style={{ width: "86%", marginBottom: 4 }} aria-hidden>
          <circle className="sq-figure-wheel" cx="58" cy="126" r="34" />
          <circle className="sq-figure-wheel" cx="182" cy="126" r="34" />
          <path
            className="sq-figure-frame"
            d="M58 126 L106 120 L96 90 L106 120 L168 98 L96 90 M168 98 L182 126 M168 98 L176 90"
          />
          <path className="sq-figure-rider" d="M96 90 L140 54 L176 96 M96 90 L112 118 L98 126" />
          <circle cx="150" cy="43" r="12" style={{ fill: "var(--color-accent)" }} />
        </svg>
      </div>
    </div>
  );
}

// „Passwort vergessen" (§17). Der Server bestaetigt immer, egal ob die Adresse
// existiert — sonst waere das Formular ein Verzeichnis aller Konten.
function PasswordForgotten({ onBack }: { onBack: () => void }) {
  const tf = useT();
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await api.requestPasswordReset(String(data.get("email")));
      setSent(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  if (sent) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <p style={{ fontSize: 14, color: "var(--color-neutral-700)", margin: 0 }}>
          {tf("landing.forgot.sentText")}
        </p>
        <button type="button" className="btn btn-secondary btn-block" onClick={onBack}>
          {tf("landing.forgot.backToLogin")}
        </button>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <p style={{ fontSize: 14, color: "var(--color-neutral-700)", margin: 0 }}>
        {tf("landing.forgot.intro")}
      </p>
      <Field label={tf("landing.email")}>
        <input className="sq-input" name="email" type="email" required autoComplete="email" />
      </Field>
      {error && <p className="error">{error}</p>}
      <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
        {busy ? tf("landing.forgot.sending") : tf("landing.forgot.requestLink")}
      </button>
      <button type="button" className="btn btn-ghost" onClick={onBack}>
        {tf("landing.forgot.backToLogin")}
      </button>
    </form>
  );
}

// „Nutzername vergessen" (§17): gleiches Muster wie PasswordForgotten — der
// Server bestaetigt immer, egal ob die Adresse existiert.
function UsernameForgotten({ onBack }: { onBack: () => void }) {
  const tf = useT();
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await api.requestUsernameRecovery(String(data.get("email")));
      setSent(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  if (sent) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <p style={{ fontSize: 14, color: "var(--color-neutral-700)", margin: 0 }}>
          {tf("landing.forgotUser.sentText")}
        </p>
        <button type="button" className="btn btn-secondary btn-block" onClick={onBack}>
          {tf("landing.forgot.backToLogin")}
        </button>
      </div>
    );
  }

  return (
    <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <p style={{ fontSize: 14, color: "var(--color-neutral-700)", margin: 0 }}>
        {tf("landing.forgotUser.intro")}
      </p>
      <Field label={tf("landing.email")}>
        <input className="sq-input" name="email" type="email" required autoComplete="email" />
      </Field>
      {error && <p className="error">{error}</p>}
      <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
        {busy ? tf("landing.forgot.sending") : tf("landing.forgotUser.requestLink")}
      </button>
      <button type="button" className="btn btn-ghost" onClick={onBack}>
        {tf("landing.forgot.backToLogin")}
      </button>
    </form>
  );
}
