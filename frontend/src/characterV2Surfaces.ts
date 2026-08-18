// v2 Renderer — parametrische Surfaces: Brauen / Nase / Mund
// (Spec renderer-spec/sqcc_v2_parametric_surfaces.json). Alles im kanonischen
// 1024²-Raum an VS-01B-Ankern; keine AutoFit/AutoCenter/Warp.
//
// Geometrie ist als REINE Funktion getrennt vom Zeichnen (testbar ohne DOM).
// Modifikatoren: ET (Brauen-Dicke), NZ (Nasen-Größe, lokal), MW/LH/LP/LR (Mund).
// Basis-Formen sind bisher nur für die Defaults EB01/NS01/MS01 spezifiziert — sie
// dienen als Basis für alle Shape-IDs, bis weitere Formen geliefert werden (die
// Modifikatoren wirken unabhängig davon). Keine erfundenen Fake-Formen.

import { hairStops, mixHex, skinStops } from "./characterV2Palettes";
import type { CharacterConfig } from "./types";

type P = [number, number];

const ANCHORS = {
  browCenterL: [576, 360] as P, // Character-links = screen-rechts
  browCenterR: [448, 360] as P, // Character-rechts = screen-links
  noseBridge: [512, 458] as P,
  noseTip: [512, 512] as P,
  mouthCenter: [512, 560] as P,
  midlineX: 512,
};

const num = (id: string | undefined): number =>
  id ? Number.parseInt(id.slice(-2), 10) || 1 : 1;

// --- Bezier-Helfer -----------------------------------------------------------

function cubic(p0: P, c1: P, c2: P, p3: P, t: number): P {
  const u = 1 - t;
  const a = u * u * u,
    b = 3 * u * u * t,
    c = 3 * u * t * t,
    d = t * t * t;
  return [
    a * p0[0] + b * c1[0] + c * c2[0] + d * p3[0],
    a * p0[1] + b * c1[1] + c * c2[1] + d * p3[1],
  ];
}
function cubicTangent(p0: P, c1: P, c2: P, p3: P, t: number): P {
  const u = 1 - t;
  const a = 3 * u * u,
    b = 6 * u * t,
    c = 3 * t * t;
  return [
    a * (c1[0] - p0[0]) + b * (c2[0] - c1[0]) + c * (p3[0] - c2[0]),
    a * (c1[1] - p0[1]) + b * (c2[1] - c1[1]) + c * (p3[1] - c2[1]),
  ];
}

const WIDTH_PROFILE: P[] = [
  [0, 0.3],
  [0.18, 0.8],
  [0.45, 1.0],
  [0.72, 0.82],
  [1, 0.15],
];
function widthAt(t: number): number {
  for (let i = 0; i < WIDTH_PROFILE.length - 1; i++) {
    const [t0, w0] = WIDTH_PROFILE[i];
    const [t1, w1] = WIDTH_PROFILE[i + 1];
    if (t <= t1) return w0 + ((w1 - w0) * (t - t0)) / (t1 - t0);
  }
  return WIDTH_PROFILE[WIDTH_PROFILE.length - 1][1];
}

// --- Brauen ------------------------------------------------------------------

export interface BrowSide {
  P0: P;
  C1: P;
  C2: P;
  P3: P;
}
export interface BrowGeometry {
  right: BrowSide; // Character-rechts (screen-links)
  left: BrowSide;
  thickness: number; // ET
}

// EB01-Offsets (relativ zum jeweiligen browCenter).
const EB01_RIGHT = { P0: [-52, 8], C1: [-29, -8], C2: [18, -13], P3: [50, 3] };
const EB01_LEFT = { P0: [52, 8], C1: [29, -8], C2: [-18, -13], P3: [-50, 3] };
const ET_PX: Record<number, number> = { 1: 7, 2: 11, 3: 15 };

export function browGeometry(config: CharacterConfig): BrowGeometry {
  const add = (c: P, o: number[]): P => [c[0] + o[0], c[1] + o[1]];
  const side = (center: P, off: typeof EB01_RIGHT): BrowSide => ({
    P0: add(center, off.P0),
    C1: add(center, off.C1),
    C2: add(center, off.C2),
    P3: add(center, off.P3),
  });
  return {
    right: side(ANCHORS.browCenterR, EB01_RIGHT),
    left: side(ANCHORS.browCenterL, EB01_LEFT),
    thickness: ET_PX[num(config.eyebrow_thickness)] ?? 11,
  };
}

function fillBrow(ctx: CanvasRenderingContext2D, s: BrowSide, thickness: number): void {
  const N = 30;
  const top: P[] = [];
  const bot: P[] = [];
  for (let i = 0; i <= N; i++) {
    const t = i / N;
    const pt = cubic(s.P0, s.C1, s.C2, s.P3, t);
    const tan = cubicTangent(s.P0, s.C1, s.C2, s.P3, t);
    const len = Math.hypot(tan[0], tan[1]) || 1;
    const nx = -tan[1] / len;
    const ny = tan[0] / len;
    const w = (thickness / 2) * widthAt(t);
    top.push([pt[0] + nx * w, pt[1] + ny * w]);
    bot.push([pt[0] - nx * w, pt[1] - ny * w]);
  }
  ctx.beginPath();
  ctx.moveTo(top[0][0], top[0][1]);
  for (const p of top.slice(1)) ctx.lineTo(p[0], p[1]);
  for (let i = bot.length - 1; i >= 0; i--) ctx.lineTo(bot[i][0], bot[i][1]);
  ctx.closePath();
  ctx.fill();
}

export function drawEyebrows(ctx: CanvasRenderingContext2D, config: CharacterConfig): void {
  const g = browGeometry(config);
  const hc = hairStops(config.hair_color);
  ctx.fillStyle = mixHex(hc[0], hc[1], 0.35); // mix(HC.Shadow, HC.Base, 0.35)
  fillBrow(ctx, g.right, g.thickness);
  fillBrow(ctx, g.left, g.thickness);
}

// --- Nase --------------------------------------------------------------------

export interface NoseGeometry {
  bridge: P;
  tip: P;
  tipEllipse: { cx: number; cy: number; rx: number; ry: number };
  shadowRight: [P, P, P, P];
  shadowLeft: [P, P, P, P];
  nostrilRight: [P, P, P];
  nostrilLeft: [P, P, P];
}

const NZ_SCALE: Record<number, number> = { 1: 0.86, 2: 1.0, 3: 1.14 };

// x um die Mittellinie skalieren (lokale Nasengeometrie); y bleibt.
function sx(x: number, nz: number): number {
  return ANCHORS.midlineX + (x - ANCHORS.midlineX) * nz;
}
function mirrorX(x: number): number {
  return 2 * ANCHORS.midlineX - x;
}

export function noseGeometry(config: CharacterConfig): NoseGeometry {
  const nz = NZ_SCALE[num(config.nose_size)] ?? 1;
  const R = (x: number, y: number): P => [sx(x, nz), y];
  const shadowRight: [P, P, P, P] = [R(502, 461), R(493, 477), R(484, 499), R(489, 514)];
  const nostrilRight: [P, P, P] = [R(489, 519), R(496, 522), R(503, 520)];
  const mir = (p: P): P => [mirrorX(p[0]), p[1]];
  return {
    bridge: ANCHORS.noseBridge, // fix
    tip: ANCHORS.noseTip, // fix
    tipEllipse: { cx: 512, cy: 510, rx: 18 * nz, ry: 10 },
    shadowRight,
    shadowLeft: shadowRight.map(mir) as [P, P, P, P],
    nostrilRight,
    nostrilLeft: nostrilRight.map(mir) as [P, P, P],
  };
}

function strokeCubicSide(ctx: CanvasRenderingContext2D, s: [P, P, P, P]): void {
  ctx.beginPath();
  ctx.moveTo(s[0][0], s[0][1]);
  ctx.bezierCurveTo(s[1][0], s[1][1], s[2][0], s[2][1], s[3][0], s[3][1]);
  ctx.stroke();
}

export function drawNose(ctx: CanvasRenderingContext2D, config: CharacterConfig): void {
  const g = noseGeometry(config);
  const st = skinStops(config.skin_tone); // [shadow, base, light]
  // Seitenschatten (weiche Ebene), ST.Shadow ~0.3
  ctx.save();
  ctx.strokeStyle = st[0];
  ctx.globalAlpha = 0.3;
  ctx.lineWidth = 9;
  strokeCubicSide(ctx, g.shadowRight);
  strokeCubicSide(ctx, g.shadowLeft);
  ctx.restore();
  // Spitzen-Highlight, ST.Light ~0.18
  ctx.save();
  ctx.fillStyle = st[2];
  ctx.globalAlpha = 0.18;
  ctx.beginPath();
  ctx.ellipse(g.tipEllipse.cx, g.tipEllipse.cy, g.tipEllipse.rx, g.tipEllipse.ry, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
  // Nasenlöcher — dunkles Ink 3.5px, keine geschlossene Umrandung
  ctx.save();
  ctx.strokeStyle = "#2b2427";
  ctx.lineWidth = 3.5;
  for (const nos of [g.nostrilRight, g.nostrilLeft]) {
    ctx.beginPath();
    ctx.moveTo(nos[0][0], nos[0][1]);
    ctx.quadraticCurveTo(nos[1][0], nos[1][1], nos[2][0], nos[2][1]);
    ctx.stroke();
  }
  ctx.restore();
}

// --- Mund --------------------------------------------------------------------

export interface MouthGeometry {
  center: P;
  halfWidth: number;
  totalLipHeight: number;
  upperHeight: number;
  lowerHeight: number;
  upperLip: P[];
  lowerLip: P[];
  split: { P0: P; C1: P; C2: P; MID: P };
  alpha: { under: number; upper: number; lowerHi: number };
}

const MW_S: Record<number, number> = { 1: 0.84, 2: 1.0, 3: 1.16 };
const LH_S: Record<number, number> = { 1: 0.76, 2: 1.0, 3: 1.25 };
const LR_S: Record<number, number> = { 1: 0.38, 2: 0.45, 3: 0.54 };
const LP_S: Record<number, number> = { 1: 0.72, 2: 1.0, 3: 1.28 };

export function mouthGeometry(config: CharacterConfig): MouthGeometry {
  const [cx, cy] = ANCHORS.mouthCenter;
  const hw = 67 * (MW_S[num(config.mouth_width)] ?? 1);
  const total = 30 * (LH_S[num(config.lip_height)] ?? 1);
  const upper = total * (LR_S[num(config.lip_ratio)] ?? 0.45);
  const lower = total - upper;
  const lp = LP_S[num(config.lip_projection)] ?? 1;
  const abs = (dx: number, dy: number): P => [cx + dx, cy + dy];
  const cap = (v: number): number => Math.min(0.38, v * lp);
  return {
    center: ANCHORS.mouthCenter,
    halfWidth: hw,
    totalLipHeight: total,
    upperHeight: upper,
    lowerHeight: lower,
    upperLip: [
      abs(-hw, 0),
      abs(-0.22 * hw, -0.78 * upper),
      abs(0, -0.5 * upper),
      abs(0.22 * hw, -0.78 * upper),
      abs(hw, 0),
    ],
    lowerLip: [
      abs(-hw, 0),
      abs(-0.42 * hw, 0.64 * lower),
      abs(0, 0.92 * lower),
      abs(0.42 * hw, 0.64 * lower),
      abs(hw, 0),
    ],
    split: {
      P0: abs(-hw, 1),
      C1: abs(-0.6 * hw, -3),
      C2: abs(-0.2 * hw, 2),
      MID: abs(0, 0),
    },
    alpha: { under: cap(0.26), upper: cap(0.2), lowerHi: cap(0.18) },
  };
}

// Weiche geschlossene Fläche durch Punkte (Catmull-Rom → Bezier).
function fillSmooth(ctx: CanvasRenderingContext2D, pts: P[]): void {
  ctx.beginPath();
  ctx.moveTo(pts[0][0], pts[0][1]);
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i === 0 ? 0 : i - 1];
    const p1 = pts[i];
    const p2 = pts[i + 1];
    const p3 = pts[i + 2 < pts.length ? i + 2 : pts.length - 1];
    const c1: P = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
    const c2: P = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
    ctx.bezierCurveTo(c1[0], c1[1], c2[0], c2[1], p2[0], p2[1]);
  }
  ctx.closePath();
  ctx.fill();
}

export function drawMouth(ctx: CanvasRenderingContext2D, config: CharacterConfig): void {
  const g = mouthGeometry(config);
  const st = skinStops(config.skin_tone);
  const lipBase = mixHex(st[1], "#A85E5F", 0.3);
  const lipShadow = mixHex(st[0], "#743F48", 0.38);
  const lipHighlight = mixHex(st[2], "#D98D8E", 0.24);

  // Lippen-Grundfarbe
  ctx.fillStyle = lipBase;
  fillSmooth(ctx, g.lowerLip);
  fillSmooth(ctx, g.upperLip);

  // Oberlippen-Schatten
  ctx.save();
  ctx.globalAlpha = g.alpha.upper;
  ctx.fillStyle = lipShadow;
  fillSmooth(ctx, g.upperLip);
  ctx.restore();

  // Unterlippen-Highlight
  ctx.save();
  ctx.globalAlpha = g.alpha.lowerHi;
  ctx.fillStyle = lipHighlight;
  ctx.beginPath();
  ctx.ellipse(
    g.center[0],
    g.center[1] + g.lowerHeight * 0.5,
    g.halfWidth * 0.5,
    Math.max(1, g.lowerHeight * 0.4),
    0,
    0,
    Math.PI * 2,
  );
  ctx.fill();
  ctx.restore();

  // Unterlippen-Schatten direkt unter der Schlusslinie
  ctx.save();
  ctx.globalAlpha = g.alpha.under;
  ctx.strokeStyle = lipShadow;
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(g.split.P0[0], g.split.P0[1] + 3);
  ctx.bezierCurveTo(
    g.split.C1[0], g.split.C1[1] + 3,
    g.split.C2[0], g.split.C2[1] + 3,
    g.split.MID[0], g.split.MID[1] + 3,
  );
  ctx.stroke();
  ctx.restore();

  // Schlusslinie (Mund-Split) — dunkles Ink 4px, gespiegelt
  ctx.strokeStyle = "#3a2224";
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.moveTo(g.split.P0[0], g.split.P0[1]);
  ctx.bezierCurveTo(g.split.C1[0], g.split.C1[1], g.split.C2[0], g.split.C2[1], g.split.MID[0], g.split.MID[1]);
  // rechte Hälfte spiegeln (um mouthCenter.x)
  const m = (x: number): number => 2 * g.center[0] - x;
  ctx.bezierCurveTo(m(g.split.C2[0]), g.split.C2[1], m(g.split.C1[0]), g.split.C1[1], m(g.split.P0[0]), g.split.P0[1]);
  ctx.stroke();
}

// --- Orchestrierung ----------------------------------------------------------

// Parametrische Surfaces in Z-Order zeichnen: Brauen(50) → Nase(60) → Mund(80).
// (facialHair 70/90 ist FUTURE/none.) Aufrufer platziert dies zwischen eyes.ink
// und hair.front.
export function drawParametricSurfaces(
  ctx: CanvasRenderingContext2D,
  config: CharacterConfig,
): void {
  drawEyebrows(ctx, config);
  drawNose(ctx, config);
  drawMouth(ctx, config);
}

// Kanonische Zeichen-Reihenfolge (für Tests / Doku), ohne FUTURE-Ebenen.
export const V2_DRAW_ORDER: string[] = [
  "bust.default",
  "hair.back",
  "head",
  "hair.shadow",
  "eyes.sclera",
  "eyes.iris",
  "eyes.ink",
  "eyebrows",
  "nose",
  "mouth",
  "hair.front",
];
