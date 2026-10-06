// Die Spiegel-Figur als anpassbarer Charakter (§ docs/charakter.md).
//
// ZWEI Quellen, bewusst getrennt: Identität (Hautton, Frisur+-farbe, Bart,
// Augenfarbe) kommt aus /me/character — dem freien Character Creator
// (character.py CharacterConfig) —, Ausrüstung (Helm, Brille, Trikot, Hose,
// Schuhe) + Basis-Silhouette aus /me/appearance (Garderobe). Vorher lasen
// Haut/Haare/Bart/Augen fälschlich ebenfalls aus /me/appearance — eine zweite,
// nie synchronisierte Quelle, die den Character Creator wirkungslos machte.
// Die 16 Frisuren/10 Bart-Stile der Identität sind feiner als die paar simplen
// SVG-Formen hier — HAIR_BUCKET/BEARD_BUCKET bilden sie auf das ab, was die
// aktuelle Platzhalter-Grafik darstellen kann (ein Designer tauscht die Grafik
// später je Slot, ohne dass sich diese Verdrahtung ändert).
//
// Verdient bleibt sichtbar (§18): Mana-Aura + Skill-Kulisse aus dem Status, und die
// Form-Stufe als Rang-Emblem (statt wie früher über die Trikot-Farbe — die ist
// jetzt frei wählbar). Der Level-Ring kommt weiter von MirrorRing drumherum.

import { useEffect, useState } from "react";
import * as api from "../api";
import { hexOf } from "../character";
import { useT, type TFunc } from "../i18n";
import { figureColor, stufeColor, stufeColorFallback, stufeColorUnranked } from "../theme";
import type { Appearance, Bike, CharacterConfig, CharacterRegistry, Status } from "../types";

const WHEEL_TIRE: Record<string, number> = { road: 3, gravel: 4.5, mtb: 6.5 };

// Standard-Look, solange die Identität noch lädt oder ein frischer Nutzer noch
// keine Konfiguration hat: sinnvoller Starter.
const DEFAULT_SKIN = "#e8b88f";
const DEFAULT_HAIR = "#6b4f34";
const DEFAULT_JERSEY = "#f0f0f0";
const DEFAULT_HELMET = "#efefef";
const DEFAULT_EYES = "#3a2f27";

// Frisur (HS01-16, character.py) -> eine der 3 Platzhalter-Formen unten.
// Nicht gelistete IDs (die meisten kurzen/mittleren Schnitte) fallen auf "short".
const HAIR_BUCKET: Record<string, "hair_long" | "hair_curly"> = {
  HS02: "hair_curly", // Close Coily Crop
  HS06: "hair_curly", // Rounded Curl Crop
  HS10: "hair_curly", // Coily Halo
  HS09: "hair_long", // Modern Mullet
  HS11: "hair_long", // Center-Part Collar Cut
  HS12: "hair_long", // Long Straight Center Fall
  HS13: "hair_long", // Long Side-Part Waves
  HS14: "hair_long", // Long Coily Layers
  HS15: "hair_long", // Low Tie
  HS16: "hair_long", // High Compact Bun
};

// Bart (FH01-10, character.py) -> eine der 3 Platzhalter-Formen unten. FH01
// (Clean Shaven) = kein Bart. Nicht gelistete IDs fallen auf "stubble".
const BEARD_BUCKET: Record<string, "beard_full" | "beard_goatee"> = {
  FH04: "beard_full", // Short Beard
  FH05: "beard_full", // Full Beard
  FH06: "beard_full", // Long Full Beard
  FH10: "beard_full", // Short Boxed Beard
  FH07: "beard_goatee", // Mustache
  FH08: "beard_goatee", // Mustache + Chin Beard
  FH09: "beard_goatee", // Connected Goatee
};

function hairBucket(hairstyle: string | undefined): "hair_long" | "hair_curly" | "hair_short" {
  return (hairstyle && HAIR_BUCKET[hairstyle]) || "hair_short";
}

function beardBucket(facialHair: string | undefined): "beard_stubble" | "beard_full" | "beard_goatee" | null {
  if (!facialHair || facialHair === "FH01") return null;
  return BEARD_BUCKET[facialHair] ?? "beard_stubble";
}

interface Slot {
  id: string | null;
  tint: string;
}

function pick(app: Appearance | null, name: string, defId: string | null, defTint: string): Slot {
  const v = app?.slots?.[name];
  if (v !== undefined) return { id: v.item_id ?? null, tint: v.tint ?? defTint };
  return { id: defId, tint: defTint };
}

// Barrierefreier Name der Spiegel-Figur — eigene Funktion, damit Dashboard sie
// auch für den Avatar3D-Wrapper (showAvatar3D) wiederverwenden kann.
export function mirrorFigureLabel(t: TFunc, status: Status): string {
  const eingestuft = status.form_stufe !== null;
  return eingestuft
    ? t("mirrorFigure.ranked", { level: status.level, stufe: t(`terms.stufe.${status.form_stufe}`) })
    : status.is_ebike
      ? t("mirrorFigure.explorer", { level: status.level })
      : t("mirrorFigure.unranked");
}

// VERDIENT (§18): Mana-Aura + Skill-Kulisse + Rang-Emblem — bewusst aus der
// Figur herausgelöst, damit Dashboard dieselbe Statusdarstellung auch hinter
// dem 3D-Avatar zeigen kann (showAvatar3D) statt sie beim Umstieg zu verlieren.
// Erwartet denselben viewBox-Raum (0..200) wie CharacterFigure selbst.
export function MirrorStatusBackdrop({ status }: { status: Status }) {
  const eingestuft = status.form_stufe !== null;
  const stufenfarbe = eingestuft
    ? stufeColor[status.form_stufe ?? ""] ?? stufeColorFallback
    : stufeColorUnranked;
  const mana = status.freshness;
  const aura = mana === null ? null : mana >= 0 ? figureColor.auraOk : figureColor.auraLow;
  const totalSkills =
    (status.skills.climber ?? 0) + (status.skills.sprinter ?? 0) + (status.skills.rouleur ?? 0);
  const share = (k: string) => (totalSkills > 0 ? (status.skills[k] ?? 0) / totalSkills : 0);

  return (
    <>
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
      <path
        d="M92 8 L108 8 L108 20 Q108 28 100 31 Q92 28 92 20 Z"
        fill={stufenfarbe}
        stroke="#00000022"
        strokeWidth="1"
        opacity={eingestuft ? 1 : 0.55}
      />
      <path d="M100 12 L101.6 16.5 L106 16.5 L102.3 19 L103.7 23.5 L100 21 L96.3 23.5 L97.7 19 L94 16.5 L98.4 16.5 Z" fill="#ffffffcc" />
    </>
  );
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
  const [identity, setIdentity] = useState<{ config: CharacterConfig; registry: CharacterRegistry } | null>(null);

  useEffect(() => {
    if (appearance !== undefined) return; // gesteuert: der Aufrufer liefert es
    let alive = true;
    api.getAppearance().then((a) => alive && setFetched(a)).catch(() => {});
    return () => {
      alive = false;
    };
  }, [appearance]);

  // Identität (Hautton/Frisur/Bart/Augen) ist NIE gesteuert — sie wird in der
  // Umkleide nicht bearbeitet, also lädt die Figur sie immer selbst, auch wenn
  // `appearance` (Garderobe) vom Aufrufer kommt.
  useEffect(() => {
    let alive = true;
    Promise.all([api.getCharacter(), api.getCharacterRegistry()])
      .then(([state, registry]) => alive && setIdentity({ config: state.config, registry }))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  const app = appearance !== undefined ? appearance : fetched;

  const base = app?.resolved_figure_base ?? "male";
  const skin = identity ? (hexOf(identity.registry, "skin_tone", identity.config.skin_tone) ?? DEFAULT_SKIN) : DEFAULT_SKIN;
  const hairColor = identity ? (hexOf(identity.registry, "hair_color", identity.config.hair_color) ?? DEFAULT_HAIR) : DEFAULT_HAIR;
  const hair: Slot = { id: hairBucket(identity?.config.hairstyle), tint: hairColor };
  const eyes = identity ? (hexOf(identity.registry, "eye_color", identity.config.eye_color) ?? DEFAULT_EYES) : DEFAULT_EYES;
  // Bartfarbe: eigener Regler seit 06.10.2026, „wie Haarfarbe“ (FC00, ohne Hex) → Haarfarbe
  const beardColor = identity?.config.facial_hair_color
    ? hexOf(identity.registry, "facial_hair_color", identity.config.facial_hair_color)
    : null;
  const beard: Slot = { id: beardBucket(identity?.config.facial_hair), tint: beardColor ?? hairColor };
  const helmet = pick(app, "helmet", "helmet_aero", DEFAULT_HELMET);
  const glasses = pick(app, "glasses", "glasses_sport", "#23272e");
  const top = pick(app, "top", "top_jersey", DEFAULT_JERSEY);
  const bottom = pick(app, "bottom", "bottom_bibs", "#2b2b2b");
  const shoes = pick(app, "shoes", "shoes_cycling", "#1c1c1e");

  const tire = WHEEL_TIRE[bike?.bike_type ?? "road"] ?? WHEEL_TIRE.road;
  const isEbike = bike?.is_ebike ?? false;
  const female = base === "female";
  const shoulder = female ? 18 : 22; // Halbbreite der Schultern

  const label = mirrorFigureLabel(t, status);

  return (
    <svg viewBox="0 0 200 200" className="mirror-figure" role="img" aria-label={label}>
      {/* — VERDIENT: Aura (Mana) + Kulisse (Skills) + Rang-Emblem — */}
      <MirrorStatusBackdrop status={status} />

      {/* — FAHRER hinter dem Rad: Bib + Beine + Schuhe — */}
      <path d="M92 116 L108 116 L106 138 L94 138 Z" fill={bottom.tint} />
      <path d="M96 138 L94 174" stroke={skin} strokeWidth="8" strokeLinecap="round" />
      <path d="M104 138 L106 174" stroke={skin} strokeWidth="8" strokeLinecap="round" />
      <ellipse cx="94" cy="176" rx="9" ry="4.5" fill={shoes.tint} />
      <ellipse cx="106" cy="176" rx="9" ry="4.5" fill={shoes.tint} />

      {/* — FAHRER Oberkörper (Trikot) — */}
      <rect x="96" y="55" width="8" height="9" fill={skin} />
      {female ? (
        <path
          d={`M${100 - shoulder} 74 Q${102 - shoulder} 63 100 63 Q${98 + shoulder} 63 ${100 + shoulder} 74 Q${97 + shoulder} 96 ${95 + shoulder} 118 L${105 - shoulder} 118 Q${103 - shoulder} 96 ${100 - shoulder} 74 Z`}
          fill={top.tint}
          stroke="#0000001a"
          strokeWidth="0.8"
        />
      ) : (
        <path
          d={`M${100 - shoulder} 74 Q${102 - shoulder} 62 100 62 Q${98 + shoulder} 62 ${100 + shoulder} 74 L${95 + shoulder} 118 L${105 - shoulder} 118 Z`}
          fill={top.tint}
          stroke="#0000001a"
          strokeWidth="0.8"
        />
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
