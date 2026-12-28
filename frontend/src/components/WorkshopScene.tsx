// Szenen für die Wartungsanleitungen im Stil einer Möbel-Aufbauanleitung
// (Wunsch 28.12.2026: „wirklich so ähnlich wie IKEA-Anleitungen, mit einem
// Menschen und detaillierter“).
//
// Jede Szene: detailliertes Rad von der Seite, ein Strichmännchen, das an der
// richtigen Stelle mit beiden Händen arbeitet (Arme per einfacher Zwei-Gelenk-
// Kinematik zur Zielstelle), und ein Lupen-Kreis mit dem Detail-Piktogramm,
// verbunden mit der Stelle am Rad. Alles reine Strichzeichnung (currentColor),
// Flächen in Kartenfarbe, damit sich Mensch und Rad sauber überdecken.

import { useId, type ReactNode } from "react";
import { pictoContent, PictoCog, PictoMarkGlyph, type PictoMark, type PictoName } from "./WorkshopPicto";

export type Spot =
  | "chain"
  | "cassette"
  | "crank"
  | "rearWheel"
  | "frontWheel"
  | "frontBrake"
  | "bars"
  | "fork"
  | "headset"
  | "saddle"
  | "frame"
  | "valve"
  | "bench"
  | "ride"
  | "none";

type P = [number, number];

const W = 160;
const H = 100;
const GROUND = 96;
const FILL = "var(--card, #fff)";

// ---------------------------------------------------------------- Rad

const R: P = [50, 74]; // Hinterradnabe
const F: P = [112, 74]; // Vorderradnabe
const BB: P = [77, 76]; // Tretlager
const WHEEL_R = 20;

const SPOTS: Record<Exclude<Spot, "bench" | "ride" | "none">, P> = {
  chain: [64, 68],
  cassette: [51, 70],
  crank: [84, 87],
  rearWheel: [36, 60],
  frontWheel: [126, 60],
  frontBrake: [105, 67],
  bars: [119, 46],
  fork: [108, 60],
  headset: [104, 44],
  saddle: [68, 36],
  frame: [90, 60],
  valve: [118, 92],
};

function WheelDetail({ c }: { c: P }) {
  const [cx, cy] = c;
  const spokes: ReactNode[] = [];
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2;
    const b = a + 0.5;
    spokes.push(
      <line
        key={i}
        x1={cx + 2.5 * Math.cos(a)}
        y1={cy + 2.5 * Math.sin(a)}
        x2={cx + 16 * Math.cos(b)}
        y2={cy + 16 * Math.sin(b)}
        strokeWidth={0.5}
      />,
    );
  }
  return (
    <g>
      <circle cx={cx} cy={cy} r={WHEEL_R} strokeWidth={2.4} />
      <circle cx={cx} cy={cy} r={WHEEL_R - 3} strokeWidth={0.8} />
      <circle cx={cx} cy={cy} r={16} strokeWidth={1.2} />
      {spokes}
      <circle cx={cx} cy={cy} r={2.5} fill={FILL} />
    </g>
  );
}

function BikeDetail() {
  return (
    <g strokeWidth={1.6}>
      <WheelDetail c={R} />
      <WheelDetail c={F} />
      {/* Vorderrad: Bremsscheibe + Sattel */}
      <circle cx={F[0]} cy={F[1]} r={7} strokeWidth={1} />
      <rect x={103} y={63} width={8} height={5} rx={1.5} transform="rotate(-35 107 65.5)" fill={FILL} />
      {/* Ventil */}
      <line x1={F[0] + 2} y1={F[1] + 16} x2={F[0] + 2.6} y2={F[1] + 13} strokeWidth={1.4} />
      {/* Rahmen */}
      <path d="M50,74 L77,76 L70,46 Z" fill="none" strokeWidth={2.2} />
      <path d="M70,46 L104,43 L106,53 L77,76" fill="none" strokeWidth={2.6} />
      <path d="M106,53 C108,60 110,66 112,74" strokeWidth={2.2} fill="none" />
      <line x1={104} y1={43} x2={106} y2={53} strokeWidth={3.4} />
      {/* Sattelstütze + Sattel */}
      <line x1={70} y1={46} x2={68} y2={37} strokeWidth={2} />
      <path d="M58,35 C62,33 72,33 78,35 C74,37 62,37 58,35 Z" fill={FILL} strokeWidth={1.6} />
      {/* Vorbau + Rennlenker + Griff/Hebel */}
      <line x1={104} y1={42} x2={112} y2={40} strokeWidth={2.2} />
      <path d="M112,40 C120,39 122,44 121,49 C120,54 116,55 114,54" fill="none" strokeWidth={2} />
      <path d="M116,40 L120,38 L121,44" fill="none" strokeWidth={1.6} />
      <path d="M120,44 C121,48 120,51 118,53" fill="none" strokeWidth={1.2} />
      {/* Antrieb: Kette oben/unten, Kettenblatt, Kassette, Schaltwerk, Kurbel */}
      <line x1={77} y1={66.5} x2={50} y2={69} strokeWidth={1.2} strokeDasharray="1.6 0.8" />
      <path d="M77,85.5 L60,87 L54,90 L50,81" fill="none" strokeWidth={1.2} strokeDasharray="1.6 0.8" />
      <g strokeWidth={1}>
        <PictoCog cx={BB[0]} cy={BB[1]} r={9.5} teeth={22} />
        <PictoCog cx={R[0]} cy={R[1]} r={5} teeth={11} />
      </g>
      <path d="M51,78 L55,84 L53,91" fill="none" strokeWidth={1.6} />
      <circle cx={55} cy={84} r={1.6} fill={FILL} strokeWidth={1} />
      <circle cx={53} cy={90.5} r={1.6} fill={FILL} strokeWidth={1} />
      <line x1={BB[0]} y1={BB[1]} x2={84} y2={87} strokeWidth={3} />
      <rect x={80} y={86} width={9} height={3} rx={1} fill={FILL} strokeWidth={1.2} />
      <circle cx={BB[0]} cy={BB[1]} r={2} fill={FILL} />
    </g>
  );
}

// ---------------------------------------------------------------- Mensch

function capsule(a: P, b: P, r: number): string {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const len = Math.hypot(dx, dy) || 1;
  const nx = (-dy / len) * r;
  const ny = (dx / len) * r;
  const p1 = [a[0] + nx, a[1] + ny];
  const p2 = [b[0] + nx, b[1] + ny];
  const p3 = [b[0] - nx, b[1] - ny];
  const p4 = [a[0] - nx, a[1] - ny];
  return `M${p1[0]},${p1[1]} L${p2[0]},${p2[1]} A${r},${r} 0 0 0 ${p3[0]},${p3[1]} L${p4[0]},${p4[1]} A${r},${r} 0 0 0 ${p1[0]},${p1[1]} Z`;
}

function Limb({ a, b, r = 2.6 }: { a: P; b: P; r?: number }) {
  return <path d={capsule(a, b, r)} fill={FILL} strokeWidth={1.3} />;
}

/** Ellbogen: Zwei-Gelenk-Kette Schulter→Hand, Ellbogen hängt nach unten. */
function elbow(s: P, t: P, len: number): { e: P; h: P } {
  let dx = t[0] - s[0];
  let dy = t[1] - s[1];
  let d = Math.hypot(dx, dy) || 1;
  const max = len * 2 - 0.5;
  let h: P = t;
  if (d > max) {
    dx = (dx / d) * max;
    dy = (dy / d) * max;
    h = [s[0] + dx, s[1] + dy];
    d = max;
  }
  const mid: P = [s[0] + dx / 2, s[1] + dy / 2];
  const off = Math.sqrt(Math.max(len * len - (d / 2) * (d / 2), 0));
  let px = -dy / d;
  let py = dx / d;
  if (py < 0) {
    px = -px;
    py = -py;
  }
  return { e: [mid[0] + px * off, mid[1] + py * off], h };
}

function Hand({ at, from }: { at: P; from: P }) {
  const a = Math.atan2(at[1] - from[1], at[0] - from[0]);
  const tip: P = [at[0] + Math.cos(a) * 3, at[1] + Math.sin(a) * 3];
  const thumb: P = [at[0] + Math.cos(a - 1.2) * 3.2, at[1] + Math.sin(a - 1.2) * 3.2];
  return (
    <g>
      <path d={capsule(at, thumb, 1.1)} fill={FILL} strokeWidth={1} />
      <path d={capsule(at, tip, 2.4)} fill={FILL} strokeWidth={1.1} />
    </g>
  );
}

function Head({ c, dir }: { c: P; dir: number }) {
  const [x, y] = c;
  return (
    <g>
      <circle cx={x} cy={y} r={6.2} fill={FILL} strokeWidth={1.4} />
      <circle cx={x + 2.6 * dir} cy={y - 1} r={0.75} fill="currentColor" stroke="none" />
      <path d={`M${x + 1.4 * dir},${y + 2.6} q${1.6 * dir},1 ${3 * dir},-0.4`} strokeWidth={0.8} fill="none" />
      <path d={`M${x - 5.6 * dir},${y - 2.6} q${2 * dir},-4.6 ${7 * dir},-3.6`} strokeWidth={0.9} fill="none" />
    </g>
  );
}

interface Body {
  hip: P;
  shoulder: P;
  head: P;
  legBack: [P, P, P]; // Hüfte, Knie, Fuß
  legFront: [P, P, P];
}

function standing(x: number, dir: number): Body {
  return {
    hip: [x, 66],
    shoulder: [x + 2 * dir, 44],
    head: [x + 3 * dir, 34],
    legBack: [[x - 1 * dir, 66], [x - 3 * dir, 81], [x - 5 * dir, GROUND - 2]],
    legFront: [[x + 1 * dir, 66], [x + 4 * dir, 81], [x + 5 * dir, GROUND - 2]],
  };
}

function kneeling(x: number, dir: number): Body {
  return {
    hip: [x, 76],
    shoulder: [x + 4 * dir, 55],
    head: [x + 6 * dir, 45],
    legBack: [[x, 76], [x - 3 * dir, GROUND - 3], [x - 15 * dir, GROUND - 3]],
    legFront: [[x + 1 * dir, 76], [x + 12 * dir, 79], [x + 12 * dir, GROUND - 2]],
  };
}

function Person({ body, dir, handFront, handBack }: { body: Body; dir: number; handFront: P; handBack: P }) {
  const upper = 13;
  const sBack: P = [body.shoulder[0] - 1.5 * dir, body.shoulder[1] + 1];
  const sFront: P = [body.shoulder[0] + 1.5 * dir, body.shoulder[1] + 1];
  const back = elbow(sBack, handBack, upper);
  const front = elbow(sFront, handFront, upper);
  const foot = (leg: [P, P, P]) => (
    <path d={capsule(leg[2], [leg[2][0] + 4 * dir, leg[2][1]], 1.8)} fill={FILL} strokeWidth={1.2} />
  );
  return (
    <g>
      {/* hinterer Arm und hinteres Bein zuerst */}
      <Limb a={sBack} b={back.e} r={2.4} />
      <Limb a={back.e} b={back.h} r={2.1} />
      <Hand at={back.h} from={back.e} />
      <Limb a={body.legBack[0]} b={body.legBack[1]} r={3} />
      <Limb a={body.legBack[1]} b={body.legBack[2]} r={2.6} />
      {foot(body.legBack)}
      {/* Rumpf */}
      <path d={capsule(body.hip, body.shoulder, 5.6)} fill={FILL} strokeWidth={1.5} />
      <Limb a={body.legFront[0]} b={body.legFront[1]} r={3} />
      <Limb a={body.legFront[1]} b={body.legFront[2]} r={2.6} />
      {foot(body.legFront)}
      <line
        x1={body.shoulder[0]}
        y1={body.shoulder[1] - 4}
        x2={body.head[0] - 0.6 * dir}
        y2={body.head[1] + 5}
        strokeWidth={3.2}
      />
      <Head c={body.head} dir={dir} />
      {/* vorderer Arm zuletzt */}
      <Limb a={sFront} b={front.e} r={2.4} />
      <Limb a={front.e} b={front.h} r={2.1} />
      <Hand at={front.h} from={front.e} />
    </g>
  );
}

/** Fahrer auf dem Rad (fürs Einbremsen). */
function Rider() {
  const hip: P = [68, 32];
  const shoulder: P = [96, 22];
  const head: P = [104, 16];
  const hand: P = [117, 41];
  const s: P = [97, 24];
  const arm = elbow(s, hand, 13);
  const knee: P = [86, 54];
  const foot: P = [84, 85];
  return (
    <g>
      <path d={capsule(hip, shoulder, 5.4)} fill={FILL} strokeWidth={1.5} />
      <Limb a={hip} b={knee} r={3.2} />
      <Limb a={knee} b={foot} r={2.6} />
      <line x1={shoulder[0]} y1={shoulder[1] - 3} x2={head[0] - 2} y2={head[1] + 4} strokeWidth={3} />
      <Head c={head} dir={1} />
      <Limb a={s} b={arm.e} r={2.3} />
      <Limb a={arm.e} b={arm.h} r={2} />
      <Hand at={arm.h} from={arm.e} />
    </g>
  );
}

// ---------------------------------------------------------------- Lupe

function Zoom({ pic, c, r, target, clipId }: { pic: PictoName; c: P; r: number; target?: P; clipId: string }) {
  const s = (r * 1.75) / 64;
  let line: ReactNode = null;
  if (target) {
    const dx = target[0] - c[0];
    const dy = target[1] - c[1];
    const d = Math.hypot(dx, dy) || 1;
    const start: P = [c[0] + (dx / d) * r, c[1] + (dy / d) * r];
    const end: P = [target[0] - (dx / d) * 5, target[1] - (dy / d) * 5];
    line = (
      <g strokeWidth={1}>
        <circle cx={target[0]} cy={target[1]} r={5} strokeDasharray="2 1.5" fill="none" />
        <line x1={start[0]} y1={start[1]} x2={end[0]} y2={end[1]} />
      </g>
    );
  }
  return (
    <g>
      {line}
      <clipPath id={clipId}>
        <circle cx={c[0]} cy={c[1]} r={r - 1} />
      </clipPath>
      <circle cx={c[0]} cy={c[1]} r={r} fill={FILL} strokeWidth={1.6} />
      <g clipPath={`url(#${clipId})`}>
        <g transform={`translate(${c[0] - 32 * s} ${c[1] - 32 * s}) scale(${s})`} strokeWidth={2.2}>
          {pictoContent(pic)}
        </g>
      </g>
    </g>
  );
}

// ---------------------------------------------------------------- Szene

const SVG_PROPS = {
  viewBox: `0 0 ${W} ${H}`,
  fill: "none",
  stroke: "currentColor",
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
};

export function WorkshopScene({ spot, pic, mark }: { spot: Spot; pic: PictoName; mark?: PictoMark }) {
  const clipId = `sq-zoom-${spot}-${pic}-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  let content: ReactNode;

  if (spot === "none") {
    content = (
      <g transform={`translate(${W / 2 - 44} ${H / 2 - 44}) scale(1.375)`} strokeWidth={2}>
        {pictoContent(pic)}
      </g>
    );
  } else if (spot === "bench") {
    // Mensch am Tisch, Gegenstand groß auf der Tischplatte
    const body = standing(128, -1);
    content = (
      <g>
        <g transform="translate(42 6) scale(0.95)" strokeWidth={2.1}>
          {pictoContent(pic)}
        </g>
        <Person body={body} dir={-1} handFront={[104, 66]} handBack={[112, 69]} />
        <path d={`M14,70 H${W - 14}`} strokeWidth={2.4} />
        <path d={`M22,70 V${GROUND} M${W - 22},70 V${GROUND}`} strokeWidth={2} />
        <line x1={6} y1={GROUND} x2={W - 6} y2={GROUND} strokeWidth={0.8} />
      </g>
    );
  } else if (spot === "ride") {
    content = (
      <g>
        <line x1={6} y1={GROUND} x2={W - 6} y2={GROUND} strokeWidth={0.8} />
        <path d="M10,52 H28 M4,62 H24 M12,72 H26" strokeWidth={1.2} />
        <BikeDetail />
        <Rider />
        <Zoom pic={pic} c={[38, 22]} r={19} clipId={clipId} />
      </g>
    );
  } else {
    const target = SPOTS[spot];
    const left = target[0] < 86;
    const dir = left ? 1 : -1;
    const low = target[1] > 52;
    const reach = low ? 27 : 24;
    let x = target[0] - reach * dir;
    x = left ? Math.max(14, x) : Math.min(W - 14, x);
    const body = low ? kneeling(x, dir) : standing(x, dir);
    const handBack: P = [target[0] - 5 * dir, target[1] + 4];
    const zc: P = left ? [W - 22, 22] : [38, 23];
    content = (
      <g>
        <line x1={4} y1={GROUND} x2={W - 4} y2={GROUND} strokeWidth={0.8} />
        <BikeDetail />
        <Person body={body} dir={dir} handFront={target} handBack={handBack} />
        <Zoom pic={pic} c={zc} r={20} target={target} clipId={clipId} />
      </g>
    );
  }

  return (
    <svg className="sq-scene" {...SVG_PROPS}>
      {content}
      {mark && (
        <g transform={`translate(${W - 66} ${H - 66})`}>
          <PictoMarkGlyph mark={mark} />
        </g>
      )}
    </svg>
  );
}

// ---------------------------------------------------------------- Teil-Bild

/**
 * Rad grau, das gewählte Bauteil farbig hervorgehoben, mit Pfeil darauf
 * (Werkstatt-Liste und Teil-Seite, Vorlage: Video des Nutzers 28.12.2026 —
 * Bauteil im Gesamtgerät hervorheben, Pfeil zeigt, wo man hinlangt).
 */
function Highlight({ kind, position }: { kind: string; position: "front" | "rear" | null }) {
  const wheel = position === "rear" ? R : F;
  const hl = { strokeWidth: 3.2, fill: "none" } as const;
  switch (kind) {
    case "tires":
      return <circle cx={wheel[0]} cy={wheel[1]} r={WHEEL_R - 0.5} {...hl} strokeWidth={4.4} />;
    case "tubeless":
      return (
        <g>
          <circle cx={F[0]} cy={F[1]} r={WHEEL_R - 1.5} {...hl} strokeWidth={2.4} strokeDasharray="3 2" />
          <circle cx={R[0]} cy={R[1]} r={WHEEL_R - 1.5} {...hl} strokeWidth={2.4} strokeDasharray="3 2" />
          <line x1={F[0] + 2} y1={F[1] + 16} x2={F[0] + 2.8} y2={F[1] + 11} strokeWidth={3} />
        </g>
      );
    case "brake_pads":
      return position === "rear" ? (
        <g>
          <circle cx={R[0]} cy={R[1]} r={7} {...hl} strokeWidth={1.6} />
          <rect x={40} y={63} width={9} height={6} rx={1.5} transform="rotate(35 44.5 66)" fill="currentColor" stroke="none" />
        </g>
      ) : (
        <g>
          <circle cx={F[0]} cy={F[1]} r={7} {...hl} strokeWidth={1.6} />
          <rect x={102.5} y={62.5} width={9} height={6} rx={1.5} transform="rotate(-35 107 65.5)" fill="currentColor" stroke="none" />
        </g>
      );
    case "chain":
      return (
        <g {...hl} strokeWidth={2.6}>
          <line x1={77} y1={66.5} x2={50} y2={69} />
          <path d="M77,85.5 L60,87 L54,90 L50,81" />
          <path d="M77,66.5 A9.5,9.5 0 0 1 77,85.5" strokeWidth={2} />
        </g>
      );
    case "cassette":
      return (
        <g strokeWidth={2.2}>
          <PictoCog cx={R[0]} cy={R[1]} r={6.5} teeth={11} />
        </g>
      );
    case "chainrings":
      return (
        <g strokeWidth={2.2}>
          <PictoCog cx={BB[0]} cy={BB[1]} r={10.5} teeth={22} />
        </g>
      );
    case "cables":
      return (
        <g {...hl} strokeWidth={2}>
          <path d="M120,46 C126,50 112,52 106,56 L80,74" />
          <path d="M80,74 C70,78 62,80 56,84" />
          <path d="M118,44 C116,56 110,60 106,64" />
        </g>
      );
    case "brake_fluid":
      return (
        <g>
          <path d="M116,40 L120,38 L121,44" {...hl} strokeWidth={3} />
          <path d="M120,42 C118,52 110,58 106,64" {...hl} strokeWidth={2} strokeDasharray="2.5 1.5" />
          <rect x={102.5} y={62.5} width={9} height={6} rx={1.5} transform="rotate(-35 107 65.5)" fill="currentColor" stroke="none" />
        </g>
      );
    case "fork":
      return <path d="M106,53 C108,60 110,66 112,74" {...hl} strokeWidth={4.4} />;
    case "bearings":
      return (
        <g {...hl} strokeWidth={2.4}>
          <circle cx={105} cy={47} r={4.5} />
          <circle cx={BB[0]} cy={BB[1]} r={4} />
          <circle cx={R[0]} cy={R[1]} r={3.6} />
          <circle cx={F[0]} cy={F[1]} r={3.6} />
        </g>
      );
    case "bike":
      return <BikeDetail />;
    default:
      return (
        <g {...hl} strokeWidth={2}>
          <circle cx={88} cy={56} r={9} strokeDasharray="3 2" />
          <text x={88} y={60} fontSize={11} textAnchor="middle" fill="currentColor" stroke="none">
            ?
          </text>
        </g>
      );
  }
}

/** Wo der Pfeil hinzeigt (Spitze) je Bauteil. */
function arrowTip(kind: string, position: "front" | "rear" | null): P | null {
  const wheel = position === "rear" ? R : F;
  switch (kind) {
    case "tires":
      return [wheel[0], wheel[1] - WHEEL_R - 3];
    case "tubeless":
      return [F[0] + 3, F[1] + 9];
    case "brake_pads":
      return position === "rear" ? [44, 61] : [107, 61];
    case "chain":
      return [64, 65];
    case "cassette":
      return [R[0], R[1] - 8];
    case "chainrings":
      return [BB[0], BB[1] - 12];
    case "cables":
      return [96, 60];
    case "brake_fluid":
      return [119, 36];
    case "fork":
      return [111, 62];
    case "bearings":
      return [105, 41];
    default:
      return null;
  }
}

export function PartHero({
  kind,
  position = null,
  size = "large",
}: {
  kind: string;
  position?: "front" | "rear" | null;
  size?: "small" | "large";
}) {
  const tip = arrowTip(kind, position);
  return (
    <svg
      className={`sq-part-hero ${size}`}
      viewBox="24 22 116 76"
      fill="none"
      stroke="currentColor"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <g className="sq-part-hero-base">{kind !== "bike" && <BikeDetail />}</g>
      <g className="sq-part-hero-hl">
        <Highlight kind={kind} position={position} />
        {tip && (
          <g className="sq-part-hero-arrow">
            <path
              d={`M${tip[0]},${tip[1]} l-4.5,-6 h2.6 v-8 h3.8 v8 h2.6 z`}
              fill="currentColor"
              stroke="none"
            />
          </g>
        )}
      </g>
    </svg>
  );
}
