// Wartungsanleitung zu einer Werkstatt-Aufgabe, im Stil einer Aufbauanleitung:
// Werkzeugleiste oben, dann nummerierte Bild-Schritte mit kurzem Text.
// Umschalter Haushalt/Profi-Werkzeug (merkt sich die Wahl) und bei der
// Kettenpflege Öl/Tropfwachs/Heißwachs (vorbelegt mit der Wahl am Rad).

import { useState } from "react";
import { useI18n } from "../i18n";
import { guideLang, hasKitChoice, visibleSteps, visibleTools, type Kit, type WorkshopGuide } from "../lib/workshopGuides";
import type { ChainLube } from "../types";
import { ToolPicto } from "./WorkshopPicto";
import { WorkshopScene } from "./WorkshopScene";

const KIT_KEY = "sq_ws_kit";
const LUBES: ChainLube[] = ["oil", "drip_wax", "hot_wax"];

function loadKit(): Kit {
  try {
    return localStorage.getItem(KIT_KEY) === "pro" ? "pro" : "home";
  } catch {
    return "home";
  }
}

export default function WorkshopGuideView({
  guide,
  chainLube,
  lubeChoice = false,
}: {
  guide: WorkshopGuide;
  chainLube?: ChainLube | null;
  /** Öl/Wachs-Umschalter zeigen (nur bei der Kettenpflege). */
  lubeChoice?: boolean;
}) {
  const { t, lang } = useI18n();
  const gl = guideLang(lang);
  const [kit, setKitState] = useState<Kit>(loadKit);
  const [lube, setLube] = useState<ChainLube>(chainLube ?? "oil");
  const setKit = (k: Kit) => {
    setKitState(k);
    try {
      localStorage.setItem(KIT_KEY, k);
    } catch {
      // nicht speicherbar: gilt nur jetzt
    }
  };

  const steps = visibleSteps(guide, kit, lube);
  const tools = visibleTools(guide, kit, lube);

  return (
    <div className="sq-guide">
      <div className="sq-guide-meta">
        <span>⏱️ {t("workshop.guide.minutes", { n: guide.minutes })}</span>
        <span>
          {"🔧".repeat(guide.level)} {t(`workshop.guide.level${guide.level}`)}
        </span>
      </div>

      {hasKitChoice(guide) && (
        <div className="sq-guide-switch" role="radiogroup" aria-label={t("workshop.guide.kitLabel")}>
          {(["home", "pro"] as Kit[]).map((k) => (
            <button key={k} type="button" role="radio" aria-checked={kit === k} className={kit === k ? "on" : ""} onClick={() => setKit(k)}>
              {k === "home" ? "🏠 " : "🧰 "}
              {t(`workshop.guide.kit_${k}`)}
            </button>
          ))}
        </div>
      )}

      {lubeChoice && (
        <div className="sq-guide-switch" role="radiogroup" aria-label={t("workshop.lube.title")}>
          {LUBES.map((l) => (
            <button key={l} type="button" role="radio" aria-checked={lube === l} className={lube === l ? "on" : ""} onClick={() => setLube(l)}>
              {t(`workshop.lube.options.${l}`)}
            </button>
          ))}
        </div>
      )}

      <h5>{t("workshop.guide.tools")}</h5>
      <ul className="sq-guide-tools">
        {tools.map((x) => (
          <li key={x.tool}>
            <ToolPicto name={x.tool} />
            <span>{x.name[gl]}</span>
          </li>
        ))}
      </ul>

      <h5>{t("workshop.guide.steps")}</h5>
      <ol className="sq-guide-steps">
        {steps.map((s, i) => (
          <li key={`${s.pic}-${i}`} className={s.mark ? `mark-${s.mark}` : undefined}>
            <span className="sq-guide-num">{i + 1}</span>
            <WorkshopScene spot={s.at} pic={s.pic} mark={s.mark} />
            <p>{s.text[gl]}</p>
          </li>
        ))}
      </ol>

      {guide.replace && guide.replace.length > 0 && (
        <div className="sq-guide-box">
          <strong>{t("workshop.guide.replace")}</strong>
          <ul>
            {guide.replace.map((r, i) => (
              <li key={i}>{r[gl]}</li>
            ))}
          </ul>
        </div>
      )}
      {guide.workshop && (
        <div className="sq-guide-box warn">
          <strong>🏪 {t("workshop.guide.workshop")}</strong>
          <p>{guide.workshop[gl]}</p>
        </div>
      )}
      <p className="sq-ws-hint">{t("workshop.guide.disclaimer")}</p>
    </div>
  );
}
