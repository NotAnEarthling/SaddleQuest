// Die Spiegel-Figur (§18): der Charakter, der sichtbar mit echtem Fahren wächst.
//
// Alles an ihr ist verdient (§11): Trikot-Farbe = Form-Stufe, Größe = Level,
// Aura = Mana (Frische), die Kulisse dahinter = Skill-Anteile (Berg / Blitz /
// Straße), der erklärte Fokus bekommt den Rahmen. Keine Deko ohne Datum dahinter.
//
// Farben kommen aus theme.ts (zentrale Design-Tokens), nicht mehr als Literale.

import type { Bike, Status } from "../types";
import { useT } from "../i18n";
import { figureColor, stufeColor, stufeColorFallback, stufeColorUnranked } from "../theme";

// Radgeometrie je Typ (§13): Der Charakter zeigt das im Stall gewählte Rad. Vom
// schmalen Rennrad-Reifen bis zum fetten MTB — der Radstand (Naben) bleibt gleich,
// nur Reifen/Größe wachsen, damit der Rahmen weiter passt.
const WHEELS: Record<string, { r: number; tire: number }> = {
  road: { r: 19, tire: 3.5 },
  gravel: { r: 21, tire: 5.5 },
  mtb: { r: 24, tire: 8 },
};

export default function MirrorFigure({ status, bike }: { status: Status; bike?: Bike | null }) {
  const t = useT();
  const wheel = WHEELS[bike?.bike_type ?? "road"] ?? WHEELS.road;
  const isEbike = bike?.is_ebike ?? false;
  const eingestuft = status.form_stufe !== null;
  const farbe = eingestuft
    ? (stufeColor[status.form_stufe ?? ""] ?? stufeColorFallback)
    : stufeColorUnranked;

  // Level 1 ≈ 90 % … Level 30+ ≈ 110 % — Wachstum sichtbar, aber nie absurd.
  const scale = 0.9 + Math.min(status.level, 30) / 150;

  const totalSkills =
    (status.skills.climber ?? 0) + (status.skills.sprinter ?? 0) + (status.skills.rouleur ?? 0);
  const share = (key: string) => (totalSkills > 0 ? (status.skills[key] ?? 0) / totalSkills : 0);
  const focusStroke = (key: string) =>
    status.focus === key ? { stroke: "var(--accent)", strokeWidth: 2 } : {};

  const mana = status.freshness;
  const aura = mana === null ? null : mana >= 0 ? figureColor.auraOk : figureColor.auraLow;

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
      {/* Mana-Aura: grün = voll genug, violett = im Minus */}
      {aura && <circle cx="100" cy="118" r="72" fill={aura} />}

      {/* Skill-Kulisse — wächst mit dem Anteil des jeweiligen Trees */}
      {/* 🏔️ Climber: Berg links */}
      <path
        d={`M12 168 L46 ${168 - 20 - 75 * share("climber")} L80 168 Z`}
        fill={figureColor.mountain}
        opacity={share("climber") > 0 ? 0.95 : 0.25}
        {...focusStroke("climber")}
      />
      {/* ⚡ Sprinter: Blitz rechts oben */}
      <path
        d="M158 40 L138 78 L152 78 L132 116 L166 70 L150 70 L170 40 Z"
        fill={figureColor.bolt}
        opacity={share("sprinter") > 0 ? 0.35 + 0.65 * Math.min(1, share("sprinter") * 3) : 0.15}
        transform={`translate(${158 * (1 - (0.7 + 0.5 * share("sprinter")))} ${
          78 * (1 - (0.7 + 0.5 * share("sprinter")))
        }) scale(${0.7 + 0.5 * share("sprinter")})`}
        {...focusStroke("sprinter")}
      />
      {/* 🛞 Rouleur: die lange Straße */}
      <path
        d="M8 190 C60 176 140 176 192 190"
        fill="none"
        stroke={figureColor.road}
        strokeWidth={2 + 8 * share("rouleur")}
        strokeLinecap="round"
        opacity={share("rouleur") > 0 ? 0.9 : 0.3}
        {...focusStroke("rouleur")}
      />

      {/* Figur + Rad — Trikot/Rahmen in der Farbe der Form-Stufe */}
      <g
        transform={`translate(${100 - 100 * scale} ${168 - 168 * scale}) scale(${scale})`}
        stroke={farbe}
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
        strokeDasharray={eingestuft ? undefined : "4 5"}
        opacity={eingestuft ? 1 : 0.65}
      >
        {/* Räder — Größe/Reifen je gewähltem Radtyp (§13) */}
        <circle cx="62" cy="150" r={wheel.r} strokeWidth={wheel.tire} />
        <circle cx="138" cy="150" r={wheel.r} strokeWidth={wheel.tire} />
        {/* Rahmen: Kette-/Sitzstrebe, Sitzrohr, Unterrohr, Oberrohr, Gabel */}
        <path d="M62 150 L100 152 L88 112 L62 150" />
        <path d="M100 152 L128 118 L88 112" />
        <path d="M128 118 L138 150" />
        {/* E-Bike (§13): Akku am Unterrohr + Blitz — der Motor, sichtbar gemacht */}
        {isEbike && (
          <g transform="rotate(-32 82 130)">
            <rect
              x="70"
              y="126"
              width="24"
              height="9"
              rx="2.5"
              fill={figureColor.battery}
              stroke="none"
            />
            <path
              d="M83 127 L79 131 L82 131 L80 134 L85 130 L82 130 L84 127 Z"
              fill={figureColor.batteryBolt}
              stroke="none"
            />
          </g>
        )}
        {/* Fahrer:in: Rumpf, Kopf, Arm, Beine */}
        <path d="M88 110 L112 88" />
        <circle cx="119" cy="80" r="9" fill={farbe} stroke="none" />
        <path d="M112 88 L127 112" />
        <path d="M88 110 L101 131 L103 152" />
        <path d="M88 110 L94 134 L86 150" strokeWidth="4" opacity="0.7" />
      </g>

      {/* Ohne Einstufung: die Figur wartet noch auf ihr erstes Licht */}
      {!eingestuft && (
        <text x="100" y="32" textAnchor="middle" fontSize="12" fill={figureColor.waitText}>
          Bestehe die Aufnahmeprüfung …
        </text>
      )}
    </svg>
  );
}
