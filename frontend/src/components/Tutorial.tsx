// Willkommens-Tutorial — die Schritt-für-Schritt-Einführung für neue Nutzer.
//
// Ein einfacher, robuster Overlay-Carousel (wie in Apps/Spielen üblich): eine
// Karte je Schritt mit Symbol, Titel und kurzer Erklärung, dazu Weiter/Zurück/
// Überspringen. Bewusst KEINE an echte UI-Elemente angehefteten Coach-Marks —
// das wäre über die Layouts hinweg fragil; ein Carousel erklärt genauso gut und
// bleibt stabil.
//
// Es zeigt sich EINMAL automatisch für neue Nutzer (server-seitiges Flag
// user.tutorial_seen) und ist danach über die Einstellungen erneut aufrufbar
// (useTutorial().open). Der Provider hängt hinter dem Auth-Guard (AppShell),
// wo der angemeldete Nutzer garantiert da ist.

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { markTutorialSeen } from "../api";
import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { useT } from "../i18n";

// Symbol + i18n-Schlüssel je Schritt (Texte in i18n unter tutorial.*).
const STEPS: { icon: string; titleKey: string; bodyKey: string }[] = [
  { icon: "👋", titleKey: "tutorial.s1t", bodyKey: "tutorial.s1b" },
  { icon: "🗺️", titleKey: "tutorial.s2t", bodyKey: "tutorial.s2b" },
  { icon: "📈", titleKey: "tutorial.s3t", bodyKey: "tutorial.s3b" },
  { icon: "🪞", titleKey: "tutorial.s4t", bodyKey: "tutorial.s4b" },
  { icon: "🎯", titleKey: "tutorial.s5t", bodyKey: "tutorial.s5b" },
  { icon: "🌫️", titleKey: "tutorial.s6t", bodyKey: "tutorial.s6b" },
  { icon: "🏅", titleKey: "tutorial.s7t", bodyKey: "tutorial.s7b" },
  { icon: "👥", titleKey: "tutorial.s8t", bodyKey: "tutorial.s8b" },
];

interface TutorialApi {
  open: () => void;
}

const TutorialContext = createContext<TutorialApi | null>(null);

export function TutorialProvider({ children }: { children: ReactNode }) {
  const user = useCurrentUser();
  const { reload } = useAuth();
  const [visible, setVisible] = useState(false);
  const [step, setStep] = useState(0);

  // Einmal automatisch für neue Nutzer (Flag noch nicht gesetzt).
  useEffect(() => {
    if (user.tutorial_seen === false) {
      setStep(0);
      setVisible(true);
    }
    // Absichtlich nur beim Mounten — späteres Setzen des Flags soll es nicht
    // erneut öffnen.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const open = useCallback(() => {
    setStep(0);
    setVisible(true);
  }, []);

  const finish = useCallback(() => {
    setVisible(false);
    // Server merken (idempotent) und den Nutzer neu ziehen, damit das Flag
    // konsistent ist. Fehler ignorieren — es ist nur UI-Führung.
    void markTutorialSeen()
      .then(() => reload())
      .catch(() => {});
  }, [reload]);

  const value = useMemo<TutorialApi>(() => ({ open }), [open]);

  return (
    <TutorialContext.Provider value={value}>
      {children}
      {visible && (
        <TutorialOverlay
          step={step}
          onBack={() => setStep((s) => Math.max(0, s - 1))}
          onNext={() => setStep((s) => Math.min(STEPS.length - 1, s + 1))}
          onFinish={finish}
        />
      )}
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
  onBack,
  onNext,
  onFinish,
}: {
  step: number;
  onBack: () => void;
  onNext: () => void;
  onFinish: () => void;
}) {
  const t = useT();
  const s = STEPS[step];
  const isLast = step === STEPS.length - 1;
  const isFirst = step === 0;

  // Escape = überspringen (schließen).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onFinish();
      else if (e.key === "ArrowRight" && !isLast) onNext();
      else if (e.key === "ArrowLeft" && !isFirst) onBack();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onFinish, onNext, onBack, isLast, isFirst]);

  return (
    <div className="sq-tut-backdrop" role="dialog" aria-modal="true">
      <div className="sq-tut-card">
        <button type="button" className="sq-tut-skip" onClick={onFinish}>
          {t("tutorial.skip")}
        </button>

        <div className="sq-tut-icon" aria-hidden>
          {s.icon}
        </div>
        <h2 className="sq-tut-title">{t(s.titleKey)}</h2>
        <p className="sq-tut-body">{t(s.bodyKey)}</p>

        <div className="sq-tut-dots" aria-hidden>
          {STEPS.map((_, i) => (
            <i key={i} className={`sq-tut-dot${i === step ? " active" : ""}`} />
          ))}
        </div>

        <div className="sq-tut-nav">
          {!isFirst ? (
            <button type="button" className="btn btn-ghost" onClick={onBack}>
              {t("tutorial.back")}
            </button>
          ) : (
            <span />
          )}
          <span className="sq-tut-progress">
            {t("tutorial.progress", { n: step + 1, total: STEPS.length })}
          </span>
          {isLast ? (
            <button type="button" className="btn btn-primary" onClick={onFinish}>
              {t("tutorial.done")}
            </button>
          ) : (
            <button type="button" className="btn btn-primary" onClick={onNext}>
              {t("tutorial.next")}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
