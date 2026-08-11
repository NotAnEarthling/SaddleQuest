// Die Spiegel-Figur als anpassbarer Charakter (§ docs/charakter.md).
//
// Rendert das gewählte Aussehen aus /me/appearance slot-basiert: Basis-Silhouette
// (m/w), Haut/Haare/Trikot-Farbe, Bart, Helm & Brille (mit „keiner"), und das im
// Stall aktive Rad. Bewusst MODULAR (ein SVG-Teil je Slot, feste Layer-Reihen-
// folge): Die aktuellen Formen sind Platzhalter — ein Designer tauscht die Grafik
// je Slot, ohne dass sich Datenmodell oder diese Verdrahtung ändern.
//
// Verdient bleibt sichtbar (§18): Mana-Aura + Skill-Kulisse aus dem Status, und die
// Form-Stufe als Rang-Emblem (statt wie früher über die Trikot-Farbe — die ist
// jetzt frei wählbar). Der Level-Ring kommt weiter von MirrorRing drumherum.

import { useEffect, useState } from "react";
import * as api from "../api";
import { useT } from "../i18n";
import { figureColor, stufeColor, stufeColorFallback, stufeColorUnranked } from "../theme";
import type { Appearance, Bike, Status } from "../types";

const WHEEL_TIRE: Record<string, number> = { road: 3, gravel: 4.5, mtb: 6.5 };

// Standard-Look für einen frischen Nutzer (leeres Aussehen): sinnvoller Starter.
const DEFAULT_SKIN = "#e8b88f";
const DEFAULT_HAIR = "#6b4f34";
const DEFAULT_JERSEY = "#f0f0f0";
const DEFAULT_HELMET = "#efefef";
const DEFAULT_EYES = "#3a2f27";

interface Slot {
  id: string | null;
  tint: string;
}

function pick(app: Appearance | null, name: string, defId: string | null, defTint: string): Slot {
  const v = app?.slots?.[name];
  if (v !== undefined) return { id: v.item_id ?? null, tint: v.tint ?? defTint };
  return { id: defId, tint: defTint };
}

export default function CharacterFigure({
  status,
  bike,
  appearance,
}: {
  status: Status;
  bike?: Bike | null;
  // Gesteuerter Modus (Umkleide-Live-Vorschau): ist `appearance` gesetzt (auch
  // null), rendert die Figur genau das und holt NICHTS selbst. Fehlt das Prop
  // (Dashboard), lädt die Figur ihr Aussehen selbst.
  appearance?: Appearance | null;
}) {
  const t = useT();
  const [fetched, setFetched] = useState<Appearance | null>(null);

  useEffect(() => {
    if (appearance !== undefined) return; // gesteuert: der Aufrufer liefert es
    let alive = true;
    api.getAppearance().then((a) => alive && setFetched(a)).catch(() => {});
    return () => {
      alive = false;
    };
  }, [appearance]);

  const app = appearance !== undefined ? appearance : fetched;

  const eingestuft = status.form_stufe !== null;
  const stufenfarbe = eingestuft
    ? stufeColor[status.form_stufe ?? ""] ?? stufeColorFallback
    : stufeColorUnranked;

  const mana = status.freshness;
  const aura = mana === null ? null : mana >= 0 ? figureColor.auraOk : figureColor.auraLow;

  const totalSkills =
    (status.skills.climber ?? 0) + (status.skills.sprinter ?? 0) + (status.skills.rouleur ?? 0);
  const share = (k: string) => (totalSkills > 0 ? (status.skills[k] ?? 0) / totalSkills : 0);

  const base = app?.resolved_figure_base ?? "male";
  const skin = pick(app, "skin", "skin_default", DEFAULT_SKIN).tint;
  const hair = pick(app, "hair", "hair_short", DEFAULT_HAIR);
  const eyes = pick(app, "eyes", "eyes_default", DEFAULT_EYES).tint;
  const beard = pick(app, "beard", null, DEFAULT_HAIR);
  const helmet = pick(app, "helmet", "helmet_aero", DEFAULT_HELMET);
  const glasses = pick(app, "glasses", "glasses_sport", "#23272e");
  const jersey = pick(app, "jersey", "jersey_plain", DEFAULT_JERSEY);

  const tire = WHEEL_TIRE[bike?.bike_type ?? "road"] ?? WHEEL_TIRE.road;
  const isEbike = bike?.is_ebike ?? false;
  const female = base === "female";
  const shoulder = female ? 18 : 22; // Halbbreite der Schultern

  const label = eingestuft
    ? t("mirrorFigure.ranked", {
        level: status.level,
        stufe: t(`terms.stufe.${status.form_stufe}`),
      })
    : status.is_ebike
      ? t("mirrorFigure.explorer", { level: status.level })
      : t("mirrorFigure.unranked");

  return (
    <svg viewBox="0 0 200 200" className="mirror-figure" role="img" aria-label={label}>
      {/* — VERDIENT: Aura (Mana) + Kulisse (Skills) — */}
      {aura && <circle cx="100" cy="100" r="90" fill={aura} />}
      <path
        d="M20 152 L44 110 L70 152 Z"
        fill={figureColor.mountain}
        opacity={share("climber") > 0 ? 0.85 : 0.2}
      />
      <path
        d="M18 166 C60 156 140 156 182 166"
        fill="none"
        stroke={figureColor.road}
        strokeWidth={2 + 6 * share("rouleur")}
        strokeLinecap="round"
        opacity={share("rouleur") > 0 ? 0.8 : 0.25}
      />

      {/* — Rang-Emblem (Form-Stufe) oben mittig — */}
      <path
        d="M92 8 L108 8 L108 20 Q108 28 100 31 Q92 28 92 20 Z"
        fill={stufenfarbe}
        stroke="#00000022"
        strokeWidth="1"
        opacity={eingestuft ? 1 : 0.55}
      />
      <path d="M100 12 L101.6 16.5 L106 16.5 L102.3 19 L103.7 23.5 L100 21 L96.3 23.5 L97.7 19 L94 16.5 L98.4 16.5 Z" fill="#ffffffcc" />

      {/* — FAHRER hinter dem Rad: Bib + Beine + Schuhe — */}
      <path d="M92 116 L108 116 L106 138 L94 138 Z" fill="#1f1f22" />
      <path d="M96 138 L94 174" stroke={skin} strokeWidth="8" strokeLinecap="round" />
      <path d="M104 138 L106 174" stroke={skin} strokeWidth="8" strokeLinecap="round" />
      <ellipse cx="94" cy="176" rx="9" ry="4.5" fill="#1c1c1e" />
      <ellipse cx="106" cy="176" rx="9" ry="4.5" fill="#141416" />

      {/* — FAHRER Oberkörper (Trikot) — */}
      <rect x="96" y="55" width="8" height="9" fill={skin} />
      {female ? (
        <path
          d={`M${100 - shoulder} 74 Q${102 - shoulder} 63 100 63 Q${98 + shoulder} 63 ${100 + shoulder} 74 Q${97 + shoulder} 96 ${95 + shoulder} 118 L${105 - shoulder} 118 Q${103 - shoulder} 96 ${100 - shoulder} 74 Z`}
          fill={jersey.tint}
          stroke="#0000001a"
          strokeWidth="0.8"
        />
      ) : (
        <path
          d={`M${100 - shoulder} 74 Q${102 - shoulder} 62 100 62 Q${98 + shoulder} 62 ${100 + shoulder} 74 L${95 + shoulder} 118 L${105 - shoulder} 118 Z`}
          fill={jersey.tint}
          stroke="#0000001a"
          strokeWidth="0.8"
        />
      )}
      {/* Trikot-Muster: Streifen / Neon-Kante / Champion-Stern (Platzhalter) */}
      {jersey.id === "jersey_stripes" && (
        <path d="M100 64 L100 118" stroke="#00000022" strokeWidth="3" />
      )}
      {jersey.id === "jersey_neon" && (
        <path d="M92 66 L92 116" stroke="#eaff00" strokeWidth="2.5" opacity="0.8" />
      )}
      {jersey.id === "jersey_champion" && (
        <text x="100" y="94" textAnchor="middle" fontSize="12" fill="#d4af37">★</text>
      )}

      {/* — Kopf + Gesicht — */}
      <circle cx="100" cy="46" r="13" fill={skin} />
      {/* Haare je Stil (Platzhalter): kurz / lang / lockig */}
      {hair.id !== null && hair.id !== "hair_bald" && (
        <>
          {hair.id === "hair_long" && (
            <path d="M87 45 Q80 66 88 74 L94 60 Q90 50 91 46 Z" fill={hair.tint} />
          )}
          {hair.id === "hair_long" && (
            <path d="M113 45 Q120 66 112 74 L106 60 Q110 50 109 46 Z" fill={hair.tint} />
          )}
          <path
            d={
              hair.id === "hair_curly"
                ? "M88 44 Q88 30 100 30 Q112 30 112 44 Q108 36 100 37 Q92 36 88 44 Z"
                : "M88 45 Q88 32 100 31 Q112 32 112 45 Q106 39 100 39 Q94 39 88 45 Z"
            }
            fill={hair.tint}
          />
        </>
      )}
      {/* Augenbrauen + Augen — nur sichtbar, wenn keine Brille davor */}
      {glasses.id === null && (
        <>
          <path d="M93 43 Q96 41 99 43" fill="none" stroke="#5a4634" strokeWidth="1" strokeLinecap="round" />
          <path d="M101 43 Q104 41 107 43" fill="none" stroke="#5a4634" strokeWidth="1" strokeLinecap="round" />
          <circle cx="96" cy="46" r="1.8" fill={eyes} />
          <circle cx="104" cy="46" r="1.8" fill={eyes} />
        </>
      )}
      {/* Bart je Stil (falls nicht „keiner") */}
      {beard.id === "beard_stubble" && (
        <path d="M91 52 Q100 60 109 52 Q108 57 100 58 Q92 57 91 52 Z" fill={beard.tint} opacity="0.5" />
      )}
      {beard.id === "beard_full" && (
        <path d="M90 50 Q100 66 110 50 Q109 60 100 62 Q91 60 90 50 Z" fill={beard.tint} />
      )}
      {beard.id === "beard_goatee" && (
        <path d="M96 54 Q100 62 104 54 Q103 60 100 61 Q97 60 96 54 Z" fill={beard.tint} />
      )}
      {/* Helm (falls nicht „keiner") — deckt Oberkopf + Stirn */}
      {helmet.id !== null && (
        <>
          <path d="M87 47 Q87 31 100 30 Q113 31 113 47 Q107 40 100 39 Q93 40 87 47 Z" fill={helmet.tint} stroke="#00000022" strokeWidth="1" />
          <ellipse cx="94" cy="37" rx="3.5" ry="5.5" fill="#ffffff" opacity="0.45" transform="rotate(-18 94 37)" />
          {helmet.id === "helmet_aero_gold" && (
            <path d="M100 31 Q101 39 100 45" stroke="#d4af37" strokeWidth="1.4" fill="none" />
          )}
        </>
      )}
      {/* Brille (falls nicht „keiner") */}
      {glasses.id !== null && (
        <>
          <path d="M91 45 Q100 42 109 45 L109 50 Q100 53 91 50 Z" fill={glasses.tint} stroke="#00000033" strokeWidth="0.8" />
          {glasses.id === "glasses_mirror" && (
            <path d="M92 46 Q100 44 108 46" fill="none" stroke="#7fd4ff" strokeWidth="1.4" opacity="0.8" />
          )}
        </>
      )}

      {/* — RAD (Seitenprofil, vor dem Fahrer) = aktives Stall-Rad — */}
      <g strokeLinecap="round" strokeLinejoin="round" fill="none">
        <circle cx="62" cy="150" r="25" stroke="#242426" strokeWidth={tire} />
        <circle cx="62" cy="150" r="20" stroke="#dcdcdc" strokeWidth="5" />
        <circle cx="138" cy="150" r="25" stroke="#242426" strokeWidth={tire} />
        <circle cx="138" cy="150" r="20" stroke="#dcdcdc" strokeWidth="5" />
        <g stroke="#e8ebee" strokeWidth="6">
          <path d="M62 150 L100 150" />
          <path d="M100 150 L86 116" />
          <path d="M62 150 L86 116" />
          <path d="M100 150 L122 120" />
          <path d="M86 116 L122 120" />
          <path d="M122 120 L138 150" />
          <path d="M122 120 L126 112" />
          <path d="M126 112 Q133 111 133 120" />
        </g>
        <path d="M82 110 L86 116" stroke="#2a2a2c" strokeWidth="3" />
        <path d="M74 110 L91 109" stroke="#1c1c1e" strokeWidth="5" />
        <circle cx="100" cy="150" r="6" stroke="#c9c9cd" strokeWidth="2.5" />
        {isEbike && (
          <g transform="rotate(-30 108 134)">
            <rect x="98" y="130" width="20" height="7" rx="2" fill={figureColor.battery} stroke="none" />
            <path d="M109 131 L106 134 L108 134 L106 137 L111 133 L108 133 L110 131 Z" fill={figureColor.batteryBolt} stroke="none" />
          </g>
        )}
      </g>

      {/* — FAHRER Arme + Hände (auf dem Rad) — */}
      <path d={`M${100 - shoulder + 4} 74 L84 116`} stroke={skin} strokeWidth="8" strokeLinecap="round" />
      <path d={`M${100 + shoulder - 4} 74 L132 118`} stroke={skin} strokeWidth="8" strokeLinecap="round" />
      <circle cx="84" cy="116" r="4.5" fill={skin} />
      <circle cx="132" cy="118" r="4.5" fill={skin} />
    </svg>
  );
}
