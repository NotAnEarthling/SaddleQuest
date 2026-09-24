// Willkommens-Tutorial — interaktiv wie in Spielen/Apps üblich (Nutzerwunsch,
// 24.09.2026; löst den früheren reinen Info-Karussell ab).
//
// Statt Screens nur zu BESCHREIBEN, markiert es echte Bedienelemente (Spotlight:
// abgedunkelte Umgebung, ein heller Ring ums Ziel) und verlangt den ECHTEN Tap
// darauf, um weiterzukommen — kein „Weiter"-Knopf. Der Tap löst dabei ganz normal
// die reale Aktion aus (Menü öffnet, Seite wechselt); das Tutorial hängt sich nur
// als globaler Klick-Listener mit dran und zählt einen Schritt weiter, wenn der
// Klick auf dem aktuellen Ziel-Element landet.
//
// Nach jeder Navigation folgt ein "look"-Schritt (Nutzerwunsch, 24.09.2026): erst
// wenn die neue Seite einmal durchgescrollt wurde (runter bis zum Ende, wieder
// hoch), geht die Tour zum nächsten Ziel weiter — kein Wegklicken, ohne die Seite
// überhaupt gesehen zu haben. Seiten ohne eigenen Scroll (z. B. die Karte) zählen
// sofort als „gesehen".
//
// Ziele werden über `data-tutorial="<key>"` gefunden (AppShell, MapHome). Da
// Desktop (Sidebar, immer offen) und Handy (Hamburger-Dropdown) denselben Link
// zweimal rendern, aber nie beide gleichzeitig sichtbar, sucht der Resolver die
// SICHTBARE Kopie. Taucht ein Ziel gar nicht auf (z. B. der Menü-Knopf existiert
// am Desktop nicht, weil die Sidebar immer offen ist), überspringt ein Timeout
// den Schritt automatisch — niemand bleibt hängen.
//
// Es zeigt sich EINMAL automatisch, sobald ein neuer Nutzer die Aufnahmeprüfung
// besteht (vorher sind die meisten Ziele ohnehin gesperrt/nicht anklickbar) und
// ist danach über die Einstellungen erneut aufrufbar (useTutorial().open).

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { markTutorialSeen } from "../api";
import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { isOnboardingDone, useDash } from "../hooks/useDash";
import { useT } from "../i18n";

type Step =
  | { kind: "intro"; icon: string; titleKey: string; bodyKey: string }
  | { kind: "target"; key: string; icon: string; titleKey: string; bodyKey: string }
  | { kind: "look"; icon: string; titleKey: string; bodyKey: string }
  | { kind: "outro"; icon: string; titleKey: string; bodyKey: string };

// Ziele, die im (mobilen) Hamburger-Dropdown stecken — dafür klappt der Resolver
// das Menü nötigenfalls automatisch auf, bevor er sucht.
const NAV_MENU_KEYS = new Set([
  "tut-nav-analysis",
  "tut-nav-explore",
  "tut-nav-badges",
  "tut-nav-friends",
  "tut-nav-map",
]);

// Ein Ziel-Schritt, gefolgt von einem "look"-Schritt fürs Durchscrollen der Seite,
// auf der er landet — reine Wiederverwendung, damit das unten nicht neunmal
// dasselbe Muster wiederholt.
function withLook(target: { key: string; icon: string; titleKey: string; bodyKey: string }): Step[] {
  return [
    { kind: "target", ...target },
    { kind: "look", icon: "👀", titleKey: "tutorial.lookT", bodyKey: "tutorial.lookB" },
  ];
}

const STEPS: Step[] = [
  { kind: "intro", icon: "👋", titleKey: "tutorial.introT", bodyKey: "tutorial.introB" },
  { kind: "target", key: "tut-menu", icon: "☰", titleKey: "tutorial.menuT", bodyKey: "tutorial.menuB" },
  ...withLook({ key: "tut-nav-analysis", icon: "📈", titleKey: "tutorial.analyseT", bodyKey: "tutorial.analyseB" }),
  ...withLook({
    key: "tut-nav-explore",
    icon: "🌫️",
    titleKey: "tutorial.erkundungT",
    bodyKey: "tutorial.erkundungB",
  }),
  ...withLook({ key: "tut-nav-badges", icon: "🏅", titleKey: "tutorial.abzeichenT", bodyKey: "tutorial.abzeichenB" }),
  ...withLook({ key: "tut-nav-friends", icon: "👥", titleKey: "tutorial.freundeT", bodyKey: "tutorial.freundeB" }),
  ...withLook({
    key: "tut-nav-map",
    icon: "🗺️",
    titleKey: "tutorial.zurueckKarteT",
    bodyKey: "tutorial.zurueckKarteB",
  }),
  ...withLook({ key: "tut-quests", icon: "🎯", titleKey: "tutorial.questsT", bodyKey: "tutorial.questsB" }),
  ...withLook({ key: "tut-close", icon: "↩️", titleKey: "tutorial.closeQuestsT", bodyKey: "tutorial.closeB" }),
  ...withLook({ key: "tut-avatar", icon: "🪞", titleKey: "tutorial.spiegelT", bodyKey: "tutorial.spiegelB" }),
  ...withLook({ key: "tut-close", icon: "↩️", titleKey: "tutorial.closeAvatarT", bodyKey: "tutorial.closeB" }),
  { kind: "outro", icon: "🎉", titleKey: "tutorial.outroT", bodyKey: "tutorial.outroB" },
];

interface TutorialApi {
  open: () => void;
}

const TutorialContext = createContext<TutorialApi | null>(null);

export function TutorialProvider({ children }: { children: ReactNode }) {
  const user = useCurrentUser();
  const { reload } = useAuth();
  const { status } = useDash();
  const [visible, setVisible] = useState(false);
  const [step, setStep] = useState(0);
  // Nur EINMAL je Sitzung automatisch anspringen — sonst würde jedes erneute
  // Nachladen von `status` (z. B. nach einer Fahrt) es wieder aufreißen, falls
  // der Server das Flag noch nicht zurückgemeldet hat.
  const autoShown = useRef(false);

  useEffect(() => {
    if (autoShown.current || user.tutorial_seen !== false) return;
    // Vor der Aufnahmeprüfung sind fast alle Ziele gesperrt (§7) — erst zeigen,
    // wenn wirklich alles antippbar ist.
    if (isOnboardingDone(status) !== true) return;
    autoShown.current = true;
    setStep(0);
    setVisible(true);
  }, [status, user.tutorial_seen]);

  const open = useCallback(() => {
    setStep(0);
    setVisible(true);
  }, []);

  const finish = useCallback(() => {
    setVisible(false);
    void markTutorialSeen()
      .then(() => reload())
      .catch(() => {});
  }, [reload]);

  const advance = useCallback(() => {
    setStep((s) => Math.min(STEPS.length - 1, s + 1));
  }, []);

  const value = useMemo<TutorialApi>(() => ({ open }), [open]);

  return (
    <TutorialContext.Provider value={value}>
      {children}
      {visible && <TutorialOverlay step={step} onAdvance={advance} onFinish={finish} />}
    </TutorialContext.Provider>
  );
}

export function useTutorial(): TutorialApi {
  const ctx = useContext(TutorialContext);
  if (!ctx) throw new Error("useTutorial() braucht einen TutorialProvider darüber.");
  return ctx;
}

function TutorialOverlay({
  step,
  onAdvance,
  onFinish,
}: {
  step: number;
  onAdvance: () => void;
  onFinish: () => void;
}) {
  const t = useT();
  const s = STEPS[step];

  // Escape = überspringen, von jedem Schritt aus.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onFinish();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onFinish]);

  const showSkip = s.kind !== "outro";

  return (
    <>
      {s.kind === "intro" && (
        <CenteredCard icon={s.icon} titleKey={s.titleKey} bodyKey={s.bodyKey}>
          <button type="button" className="btn btn-primary" onClick={onAdvance}>
            {t("tutorial.start")}
          </button>
        </CenteredCard>
      )}
      {s.kind === "outro" && (
        <CenteredCard icon={s.icon} titleKey={s.titleKey} bodyKey={s.bodyKey}>
          <button type="button" className="btn btn-primary" onClick={onFinish}>
            {t("tutorial.finish")}
          </button>
        </CenteredCard>
      )}
      {s.kind === "target" && (
        // key=step erzwingt einen frischen Mount je Schritt — sonst könnten
        // Timer/Listener des vorigen Ziels in den neuen Schritt durchsickern.
        <SpotlightStep
          key={step}
          targetKey={s.key}
          icon={s.icon}
          titleKey={s.titleKey}
          bodyKey={s.bodyKey}
          onAdvance={onAdvance}
        />
      )}
      {s.kind === "look" && (
        <LookStep key={step} icon={s.icon} titleKey={s.titleKey} bodyKey={s.bodyKey} onAdvance={onAdvance} />
      )}
      {showSkip && (
        <button type="button" className="sq-tut-skip-float" onClick={onFinish}>
          {t("tutorial.skip")}
        </button>
      )}
    </>
  );
}

function CenteredCard({
  icon,
  titleKey,
  bodyKey,
  children,
}: {
  icon: string;
  titleKey: string;
  bodyKey: string;
  children: ReactNode;
}) {
  const t = useT();
  return (
    <div className="sq-tut-backdrop" role="dialog" aria-modal="true">
      <div className="sq-tut-card">
        <div className="sq-tut-icon" aria-hidden>
          {icon}
        </div>
        <h2 className="sq-tut-title">{t(titleKey)}</h2>
        <p className="sq-tut-body">{t(bodyKey)}</p>
        {children}
      </div>
    </div>
  );
}

// Wie viel Rest-Scrollweg noch als "am Rand" zählt.
const LOOK_EDGE_PX = 40;
// Unterhalb dieser Scrollweite gilt eine Seite als nicht scrollbar (z. B. die
// Karte) — dann zählt sie sofort als gesehen, ohne je die Leiste zu zeigen.
const LOOK_MIN_SCROLLABLE_PX = 80;
// Sicherheitsnetz, falls die Scroll-Erkennung aus irgendeinem Grund nie anschlägt
// (z. B. eine Seite mit einem eigenen Scroll-Container statt document-Scroll).
const LOOK_TIMEOUT_MS = 25000;

// Nicht-blockierender Hinweis (keine Vorhänge, kein Tap nötig): erst wenn die
// aktuelle Seite einmal bis zum Ende und wieder zurück gescrollt wurde, geht die
// Tour automatisch weiter. Ohne eigenen Scroll (Karte, kurze Seiten) sofort weiter.
function LookStep({
  icon,
  titleKey,
  bodyKey,
  onAdvance,
}: {
  icon: string;
  titleKey: string;
  bodyKey: string;
  onAdvance: () => void;
}) {
  const t = useT();

  useLayoutEffect(() => {
    let done = false;
    let wentDown = false;

    function finish() {
      if (done) return;
      done = true;
      onAdvance();
    }

    function check() {
      if (done) return;
      const doc = document.scrollingElement || document.documentElement;
      const max = doc.scrollHeight - doc.clientHeight;
      if (max <= LOOK_MIN_SCROLLABLE_PX) {
        finish(); // nichts zu scrollen — zählt sofort als gesehen
        return;
      }
      const pos = doc.scrollTop;
      if (pos >= max - LOOK_EDGE_PX) wentDown = true;
      if (wentDown && pos <= LOOK_EDGE_PX) finish();
    }

    // Läuft VOR dem ersten Paint (useLayoutEffect): ist die Seite gar nicht
    // scrollbar, blitzt die Leiste nie auf — der Schritt ist schon vorbei,
    // bevor irgendwas gezeichnet wird.
    check();
    window.addEventListener("scroll", check, { passive: true });
    const timeout = window.setTimeout(finish, LOOK_TIMEOUT_MS);
    return () => {
      done = true;
      window.removeEventListener("scroll", check);
      window.clearTimeout(timeout);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="sq-tut-lookbar">
      <span className="sq-tut-lookbar-icon" aria-hidden>
        {icon}
      </span>
      <div>
        <div className="sq-tut-lookbar-title">{t(titleKey)}</div>
        <div className="sq-tut-lookbar-body">{t(bodyKey)}</div>
      </div>
    </div>
  );
}

// Wie lange auf ein Ziel gewartet wird, bevor der Schritt übersprungen wird
// (z. B. der Menü-Knopf existiert am Desktop gar nicht — Sidebar ist immer offen).
const TARGET_TIMEOUT_MS = 5000;
const TARGET_POLL_MS = 150;
// Abstand zwischen Ring/Vorhang und dem eigentlichen Element.
const SPOTLIGHT_PAD = 6;

function isVisible(el: Element): boolean {
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.height > 0;
}

function findTarget(key: string): HTMLElement | null {
  const els = document.querySelectorAll<HTMLElement>(`[data-tutorial="${key}"]`);
  for (const el of els) {
    if (isVisible(el)) return el;
  }
  return null;
}

function SpotlightStep({
  targetKey,
  icon,
  titleKey,
  bodyKey,
  onAdvance,
}: {
  targetKey: string;
  icon: string;
  titleKey: string;
  bodyKey: string;
  onAdvance: () => void;
}) {
  const t = useT();
  const [rect, setRect] = useState<DOMRect | null>(null);
  const elRef = useRef<HTMLElement | null>(null);

  // Ziel suchen (und bei Bedarf das mobile Menü aufklappen), bis gefunden oder
  // die Geduld ausläuft.
  useEffect(() => {
    let cancelled = false;
    const startedAt = Date.now();
    let scrolledIntoView = false;
    // Nur EINMAL je Schritt nudgen: der Hamburger-Knopf TOGGELT (auf/zu) — ein
    // zweiter Klick, weil das Ziel noch nicht da ist, würde das gerade erst
    // geöffnete Menü sofort wieder zuklappen, statt geduldig zu warten (Bug vom
    // 24.09.2026: "Menü schließt sich" — Ursache war ein Klick alle 500ms).
    let nudged = false;

    function tick() {
      if (cancelled) return;
      const found = findTarget(targetKey);
      if (found) {
        elRef.current = found;
        if (!scrolledIntoView) {
          scrolledIntoView = true;
          found.scrollIntoView({ behavior: "smooth", block: "center" });
        }
        setRect(found.getBoundingClientRect());
        return;
      }
      elRef.current = null;
      if (NAV_MENU_KEYS.has(targetKey) && !nudged && !document.querySelector(".sq-navdrop")) {
        const menuBtn = findTarget("tut-menu");
        if (menuBtn) {
          nudged = true;
          menuBtn.click();
        }
      }
      if (Date.now() - startedAt > TARGET_TIMEOUT_MS) {
        onAdvance();
        return;
      }
    }

    tick();
    const id = window.setInterval(tick, TARGET_POLL_MS);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [targetKey]);

  // Bei Layoutänderungen (Rotation, Tastatur, …) die Position nachziehen.
  useEffect(() => {
    function onResize() {
      if (elRef.current) setRect(elRef.current.getBoundingClientRect());
    }
    window.addEventListener("resize", onResize);
    window.addEventListener("scroll", onResize, true);
    return () => {
      window.removeEventListener("resize", onResize);
      window.removeEventListener("scroll", onResize, true);
    };
  }, []);

  // Der eigentliche Fortschritt: Klick auf dem echten Ziel-Element zählt weiter.
  // Capture-Phase, ohne preventDefault/stopPropagation — die reale Aktion (Menü
  // öffnet, Route wechselt) läuft ganz normal weiter.
  useEffect(() => {
    function onClick(e: MouseEvent) {
      const el = elRef.current;
      if (!el || !(e.target instanceof Node)) return;
      if (el === e.target || el.contains(e.target)) onAdvance();
    }
    document.addEventListener("click", onClick, true);
    return () => document.removeEventListener("click", onClick, true);
  }, [onAdvance]);

  if (!rect) return null;

  const top = Math.max(0, rect.top - SPOTLIGHT_PAD);
  const left = Math.max(0, rect.left - SPOTLIGHT_PAD);
  const right = Math.min(window.innerWidth, rect.right + SPOTLIGHT_PAD);
  const bottom = Math.min(window.innerHeight, rect.bottom + SPOTLIGHT_PAD);

  const cardWidth = Math.min(300, window.innerWidth - 32);
  const spaceBelow = window.innerHeight - bottom;
  const placeBelow = spaceBelow > 170 || spaceBelow > top;
  const cardTop = placeBelow ? bottom + 14 : undefined;
  const cardBottom = placeBelow ? undefined : window.innerHeight - top + 14;
  const cardLeft = Math.max(
    16,
    Math.min(rect.left + rect.width / 2 - cardWidth / 2, window.innerWidth - cardWidth - 16),
  );

  return (
    <>
      <div className="sq-tut-curtain" style={{ left: 0, top: 0, width: "100%", height: top }} />
      <div
        className="sq-tut-curtain"
        style={{ left: 0, top: bottom, width: "100%", height: Math.max(0, window.innerHeight - bottom) }}
      />
      <div className="sq-tut-curtain" style={{ left: 0, top, width: left, height: bottom - top }} />
      <div
        className="sq-tut-curtain"
        style={{ left: right, top, width: Math.max(0, window.innerWidth - right), height: bottom - top }}
      />
      <div className="sq-tut-ring" style={{ left, top, width: right - left, height: bottom - top }} />
      <div className="sq-tut-callout" style={{ left: cardLeft, top: cardTop, bottom: cardBottom, width: cardWidth }}>
        <div className="sq-tut-callout-head">
          <span aria-hidden>{icon}</span> {t(titleKey)}
        </div>
        <p className="sq-tut-callout-body">{t(bodyKey)}</p>
        <div className="sq-tut-callout-hint">👉 {t("tutorial.tapHint")}</div>
      </div>
    </>
  );
}
