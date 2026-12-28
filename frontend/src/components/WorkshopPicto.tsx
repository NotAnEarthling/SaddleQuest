// Piktogramme für die Wartungsanleitungen (Werkstatt, Wunsch 28.12.2026:
// „mit Piktogrammen, ähnlich wie bei IKEA“). Bewusst reine Strichzeichnungen
// ohne Text in einem 64×64-Raster: eine Linienstärke, runde Enden, Farbe =
// currentColor. Dadurch passen sie zu hellem und dunklem Design, sind winzig
// (kein Bild-Download, laufen offline in der App) und brauchen keine
// Übersetzung. Ein Bild = ein Gedanke; Text steht darunter.

import type { ReactNode } from "react";

// ---------------------------------------------------------------- Bausteine

function Arrow({ x1, y1, x2, y2 }: { x1: number; y1: number; x2: number; y2: number }) {
  const a = Math.atan2(y2 - y1, x2 - x1);
  const h = 4;
  const p1 = [x2 - h * Math.cos(a - 0.5), y2 - h * Math.sin(a - 0.5)];
  const p2 = [x2 - h * Math.cos(a + 0.5), y2 - h * Math.sin(a + 0.5)];
  return (
    <g>
      <line x1={x1} y1={y1} x2={x2} y2={y2} />
      <polyline points={`${p1[0]},${p1[1]} ${x2},${y2} ${p2[0]},${p2[1]}`} />
    </g>
  );
}

/** Kreisbogen-Pfeil von Winkel a0 nach a1 (Grad, 0 = rechts, im Uhrzeigersinn). */
function ArcArrow({ cx, cy, r, a0, a1 }: { cx: number; cy: number; r: number; a0: number; a1: number }) {
  const rad = (d: number) => (d * Math.PI) / 180;
  const pt = (d: number) => [cx + r * Math.cos(rad(d)), cy + r * Math.sin(rad(d))];
  const [sx, sy] = pt(a0);
  const [ex, ey] = pt(a1);
  const sweep = a1 > a0 ? 1 : 0;
  const large = Math.abs(a1 - a0) > 180 ? 1 : 0;
  // Pfeilspitze tangential am Ende
  const dir = sweep ? 1 : -1;
  const tang = rad(a1) + (dir * Math.PI) / 2;
  const h = 4;
  const p1 = [ex - h * Math.cos(tang - 0.5), ey - h * Math.sin(tang - 0.5)];
  const p2 = [ex - h * Math.cos(tang + 0.5), ey - h * Math.sin(tang + 0.5)];
  return (
    <g>
      <path d={`M${sx},${sy} A${r},${r} 0 ${large} ${sweep} ${ex},${ey}`} />
      <polyline points={`${p1[0]},${p1[1]} ${ex},${ey} ${p2[0]},${p2[1]}`} />
    </g>
  );
}

function Drop({ x, y, s = 1, filled = true }: { x: number; y: number; s?: number; filled?: boolean }) {
  return (
    <path
      d={`M${x},${y - 6 * s} C${x + 3.5 * s},${y - 1 * s} ${x + 4.5 * s},${y + 2.5 * s} ${x},${y + 4 * s} C${x - 4.5 * s},${y + 2.5 * s} ${x - 3.5 * s},${y - 1 * s} ${x},${y - 6 * s}Z`}
      fill={filled ? "currentColor" : "none"}
    />
  );
}

/** Kettenstück: Laschen als Langlöcher, Rollen als Kreise. */
function Chain({ x, y, n = 4, pitch = 11 }: { x: number; y: number; n?: number; pitch?: number }) {
  const links: ReactNode[] = [];
  for (let i = 0; i < n; i++) {
    const lx = x + i * pitch;
    links.push(<rect key={`l${i}`} x={lx} y={y - 5} width={pitch + 4} height={10} rx={5} />);
  }
  for (let i = 0; i <= n; i++) {
    links.push(<circle key={`r${i}`} cx={x + 2 + i * pitch} cy={y} r={2} />);
  }
  return <g>{links}</g>;
}

function Wheel({ cx, cy, r, spokes = 6 }: { cx: number; cy: number; r: number; spokes?: number }) {
  const lines: ReactNode[] = [];
  for (let i = 0; i < spokes; i++) {
    const a = (i * Math.PI) / spokes;
    lines.push(
      <line
        key={i}
        x1={cx + (r - 3) * Math.cos(a)}
        y1={cy + (r - 3) * Math.sin(a)}
        x2={cx - (r - 3) * Math.cos(a)}
        y2={cy - (r - 3) * Math.sin(a)}
        strokeWidth={1}
      />,
    );
  }
  return (
    <g>
      <circle cx={cx} cy={cy} r={r} />
      <circle cx={cx} cy={cy} r={r - 3} strokeWidth={1} />
      {lines}
      <circle cx={cx} cy={cy} r={1.8} fill="currentColor" />
    </g>
  );
}

/** Zahnrad (Ritzel/Kettenblatt) als Zackenkreis. `worn` = Haifischflossen. */
function Cog({ cx, cy, r, teeth = 14, worn = false }: { cx: number; cy: number; r: number; teeth?: number; worn?: boolean }) {
  const pts: string[] = [];
  for (let i = 0; i < teeth; i++) {
    const a0 = (i / teeth) * Math.PI * 2;
    const a1 = ((i + 0.3) / teeth) * Math.PI * 2;
    const a2 = ((i + (worn ? 0.75 : 0.5)) / teeth) * Math.PI * 2;
    const a3 = ((i + 0.8) / teeth) * Math.PI * 2;
    const ri = r - 3;
    pts.push(`${cx + ri * Math.cos(a0)},${cy + ri * Math.sin(a0)}`);
    if (!worn) pts.push(`${cx + r * Math.cos(a1)},${cy + r * Math.sin(a1)}`);
    pts.push(`${cx + r * Math.cos(a2)},${cy + r * Math.sin(a2)}`);
    pts.push(`${cx + ri * Math.cos(a3)},${cy + ri * Math.sin(a3)}`);
  }
  return (
    <g>
      <polygon points={pts.join(" ")} />
      <circle cx={cx} cy={cy} r={r * 0.35} />
    </g>
  );
}

function Disc({ cx, cy, r }: { cx: number; cy: number; r: number }) {
  const holes: ReactNode[] = [];
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * Math.PI * 2;
    holes.push(<circle key={i} cx={cx + r * 0.72 * Math.cos(a)} cy={cy + r * 0.72 * Math.sin(a)} r={1.3} strokeWidth={1} />);
  }
  return (
    <g>
      <circle cx={cx} cy={cy} r={r} />
      <circle cx={cx} cy={cy} r={r * 0.45} />
      {holes}
    </g>
  );
}

function Bottle({ x, y, s = 1 }: { x: number; y: number; s?: number }) {
  // x/y = Spitze der Düse
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <path d="M0,0 L-2,7 L2,7 Z" />
      <rect x={-5} y={7} width={10} height={4} rx={1} />
      <path d="M-8,11 h16 v20 a3,3 0 0 1 -3,3 h-10 a3,3 0 0 1 -3,-3 Z" />
      <line x1={-8} y1={18} x2={8} y2={18} strokeWidth={1} />
      <line x1={-8} y1={26} x2={8} y2={26} strokeWidth={1} />
    </g>
  );
}

function Rag({ x, y, s = 1 }: { x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <path d="M-12,-6 C-6,-10 0,-2 6,-7 C9,-9 12,-8 13,-6 L11,8 C6,11 1,4 -5,8 C-8,10 -11,9 -13,8 Z" />
      <path d="M-6,-3 C-3,0 0,-1 3,-3" strokeWidth={1} />
      <path d="M-4,4 C-1,2 2,3 5,1" strokeWidth={1} />
    </g>
  );
}

function Eye({ x, y, s = 1 }: { x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <path d="M-10,0 C-5,-7 5,-7 10,0 C5,7 -5,7 -10,0 Z" />
      <circle cx={0} cy={0} r={3} fill="currentColor" />
    </g>
  );
}

function Ruler({ x, y, w, h = 7 }: { x: number; y: number; w: number; h?: number }) {
  const ticks: ReactNode[] = [];
  for (let i = 1; i < w / 4; i++) {
    ticks.push(<line key={i} x1={x + i * 4} y1={y} x2={x + i * 4} y2={y + (i % 2 ? 2.5 : 4)} strokeWidth={1} />);
  }
  return (
    <g>
      <rect x={x} y={y} width={w} height={h} rx={1} />
      {ticks}
    </g>
  );
}

function Clock({ cx, cy, r }: { cx: number; cy: number; r: number }) {
  return (
    <g>
      <circle cx={cx} cy={cy} r={r} />
      <polyline points={`${cx},${cy - r * 0.6} ${cx},${cy} ${cx + r * 0.45},${cy + r * 0.3}`} />
    </g>
  );
}

function AllenKey({ x, y, s = 1 }: { x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <path d="M-10,-10 L8,8 L12,4" strokeWidth={3.2} />
    </g>
  );
}

/** Rad von der Seite (Grundform für viele Szenen). */
function BikeSide({ x = 0, y = 0, s = 1 }: { x?: number; y?: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <Wheel cx={14} cy={44} r={11} />
      <Wheel cx={50} cy={44} r={11} />
      <polyline points="14,44 30,44 24,24 14,44" />
      <polyline points="30,44 44,25 24,24" />
      <polyline points="45,21 46,29 50,44" />
      <line x1={21} y1={21} x2={29} y2={21} strokeWidth={2.6} />
      <line x1={24} y1={24} x2={25} y2={21} />
      <path d="M44,21 L47,19 C51,18 52,22 49,23" />
      <circle cx={30} cy={44} r={3} />
    </g>
  );
}

function Caliper({ x, y }: { x: number; y: number }) {
  // Bremssattel von oben auf der Scheibe
  return (
    <g>
      <rect x={x - 10} y={y - 6} width={20} height={12} rx={3} />
      <line x1={x - 13} y1={y} x2={x + 13} y2={y} strokeWidth={1} strokeDasharray="2 2" />
      <rect x={x - 6} y={y - 3} width={4} height={6} fill="currentColor" />
      <rect x={x + 2} y={y - 3} width={4} height={6} fill="currentColor" />
    </g>
  );
}

function Lever({ x, y }: { x: number; y: number }) {
  // Lenker im Schnitt + Bremshebel
  return (
    <g>
      <line x1={x - 18} y1={y} x2={x + 18} y2={y} strokeWidth={4} />
      <rect x={x - 4} y={y - 6} width={10} height={8} rx={2} />
      <path d={`M${x + 4},${y + 2} C${x + 8},${y + 10} ${x + 12},${y + 16} ${x + 18},${y + 18}`} strokeWidth={2.6} />
    </g>
  );
}

function Tire({ x, y, w = 40, worn = false }: { x: number; y: number; w?: number; worn?: boolean }) {
  // Lauffläche von oben, mit Verschleißpunkten
  const dots: ReactNode[] = [];
  for (let i = 0; i < 3; i++) {
    dots.push(
      <circle key={i} cx={x + w * (0.25 + i * 0.25)} cy={y + 7} r={1.6} fill={worn ? "none" : "currentColor"} strokeDasharray={worn ? "1 1.5" : undefined} />,
    );
  }
  return (
    <g>
      <rect x={x} y={y} width={w} height={14} rx={6} />
      {!worn && <path d={`M${x + 6},${y + 3} l4,8 M${x + w - 10},${y + 3} l4,8`} strokeWidth={1} />}
      {dots}
    </g>
  );
}

function Fork({ x, y }: { x: number; y: number }) {
  return (
    <g>
      <rect x={x - 9} y={y - 18} width={4} height={18} rx={1} />
      <rect x={x + 5} y={y - 18} width={4} height={18} rx={1} />
      <path d={`M${x - 11},${y - 1} h8 v20 h-8 z M${x + 3},${y - 1} h8 v20 h-8 z`} />
      <path d={`M${x - 10},${y - 20} h20`} strokeWidth={3} />
      <line x1={x} y1={y - 20} x2={x} y2={y - 28} strokeWidth={3} />
    </g>
  );
}

function Pump({ x, y, s = 1 }: { x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <line x1={-8} y1={-14} x2={8} y2={-14} strokeWidth={3} />
      <line x1={0} y1={-14} x2={0} y2={-8} />
      <rect x={-3} y={-8} width={6} height={20} rx={1} />
      <line x1={-8} y1={13} x2={8} y2={13} strokeWidth={2.6} />
      <circle cx={0} cy={4} r={4} fill="var(--card, #fff)" />
      <line x1={0} y1={4} x2={2.5} y2={1.5} strokeWidth={1} />
    </g>
  );
}

// ---------------------------------------------------------------- Szenen

const SCENES = {
  // --- allgemein
  bike: <BikeSide />,
  standBike: (
    <g>
      <BikeSide x={-2} y={0} />
      <line x1={60} y1={8} x2={60} y2={58} strokeWidth={2.6} />
      <line x1={2} y1={58} x2={62} y2={58} strokeWidth={1} />
    </g>
  ),
  eyeCheck: (
    <g>
      <BikeSide x={6} y={10} s={0.8} />
      <Eye x={14} y={12} />
    </g>
  ),
  clock: <Clock cx={32} cy={32} r={20} />,
  workshop: (
    <g>
      <path d="M10,30 L32,12 L54,30" />
      <path d="M15,26 V54 H49 V26" />
      <rect x={25} y={38} width={14} height={16} />
      <AllenKey x={32} y={24} s={0.5} />
    </g>
  ),
  manual: (
    <g>
      <path d="M12,14 h18 a2,2 0 0 1 2,2 v34 a2,2 0 0 0 -2,-2 h-18 z" />
      <path d="M52,14 h-18 a2,2 0 0 0 -2,2 v34 a2,2 0 0 1 2,-2 h18 z" />
      <line x1={16} y1={22} x2={27} y2={22} strokeWidth={1} />
      <line x1={16} y1={28} x2={27} y2={28} strokeWidth={1} />
      <line x1={37} y1={22} x2={48} y2={22} strokeWidth={1} />
      <line x1={37} y1={28} x2={48} y2={28} strokeWidth={1} />
    </g>
  ),
  notebook: (
    <g>
      <rect x={16} y={10} width={32} height={44} rx={2} />
      <line x1={22} y1={20} x2={42} y2={20} strokeWidth={1} />
      <line x1={22} y1={28} x2={42} y2={28} strokeWidth={1} />
      <line x1={22} y1={36} x2={36} y2={36} strokeWidth={1} />
      <path d="M38,48 L52,34 L55,37 L41,51 L37,52 Z" />
    </g>
  ),
  // --- Kette
  chainDirty: (
    <g>
      <Chain x={6} y={32} n={4} />
      <circle cx={18} cy={24} r={1} fill="currentColor" />
      <circle cx={34} cy={42} r={1.3} fill="currentColor" />
      <circle cx={46} cy={23} r={1} fill="currentColor" />
      <circle cx={28} cy={40} r={0.8} fill="currentColor" />
      <path d="M10,18 q3,-4 6,0 M44,48 q3,-4 6,0" strokeWidth={1} />
    </g>
  ),
  chainWash: (
    <g>
      <Chain x={6} y={46} n={4} />
      <g transform="rotate(-25 30 22)">
        <rect x={8} y={22} width={30} height={6} rx={3} />
        <rect x={38} y={18} width={14} height={6} rx={1} />
        <path d="M40,18 v-6 M44,18 v-6 M48,18 v-6" />
      </g>
      <circle cx={14} cy={14} r={3} />
      <circle cx={22} cy={8} r={2} />
      <circle cx={54} cy={34} r={2.5} />
    </g>
  ),
  chainDrip: (
    <g>
      <Chain x={4} y={50} n={4} />
      <g transform="rotate(180 30 17)">
        <Bottle x={30} y={2} s={0.9} />
      </g>
      <Drop x={30} y={40} s={0.7} />
    </g>
  ),
  crankBack: (
    <g>
      <Cog cx={32} cy={32} r={15} teeth={16} />
      <line x1={32} y1={32} x2={44} y2={48} strokeWidth={3.2} />
      <rect x={42} y={47} width={8} height={4} rx={1} />
      <ArcArrow cx={32} cy={32} r={24} a0={-20} a1={-130} />
    </g>
  ),
  chainWipe: (
    <g>
      <Chain x={4} y={34} n={5} pitch={10} />
      <Rag x={34} y={34} s={1} />
      <Arrow x1={48} y1={50} x2={20} y2={50} />
    </g>
  ),
  shiftGears: (
    <g>
      <rect x={12} y={20} width={4} height={24} rx={1} />
      <rect x={19} y={18} width={4} height={28} rx={1} />
      <rect x={26} y={16} width={4} height={32} rx={1} />
      <rect x={33} y={14} width={4} height={36} rx={1} />
      <rect x={40} y={12} width={4} height={40} rx={1} />
      <Arrow x1={14} y1={56} x2={46} y2={56} />
      <Arrow x1={46} y1={8} x2={14} y2={8} />
    </g>
  ),
  discNoOil: (
    <g>
      <Disc cx={30} cy={36} r={18} />
      <Drop x={50} y={16} s={1} />
      <Arrow x1={48} y1={22} x2={40} y2={28} />
    </g>
  ),
  spirit: (
    <g>
      <Disc cx={32} cy={34} r={18} />
      <Rag x={36} y={18} s={0.8} />
      <ArcArrow cx={32} cy={34} r={24} a0={200} a1={290} />
    </g>
  ),
  dryOvernight: (
    <g>
      <path d="M36,12 a14,14 0 1 0 14,22 a11,11 0 1 1 -14,-22 z" />
      <Chain x={8} y={52} n={3} pitch={10} />
      <circle cx={52} cy={14} r={1} fill="currentColor" />
      <circle cx={46} cy={8} r={0.8} fill="currentColor" />
    </g>
  ),
  quickLink: (
    <g>
      <rect x={10} y={26} width={18} height={12} rx={6} />
      <rect x={36} y={26} width={18} height={12} rx={6} />
      <circle cx={16} cy={32} r={2} />
      <circle cx={48} cy={32} r={2} />
      <path d="M22,40 L28,52 L36,52 L42,40" strokeWidth={2.6} />
      <Arrow x1={26} y1={18} x2={18} y2={18} />
      <Arrow x1={38} y1={18} x2={46} y2={18} />
    </g>
  ),
  degrease: (
    <g>
      <path d="M12,24 h40 l-4,30 h-32 z" />
      <path d="M14,32 q6,-3 12,0 t12,0 t12,0" strokeWidth={1} />
      <Chain x={20} y={44} n={2} pitch={10} />
      <ArcArrow cx={32} cy={20} r={10} a0={200} a1={340} />
    </g>
  ),
  waxPot: (
    <g>
      <path d="M10,26 h44 v22 a6,6 0 0 1 -6,6 h-32 a6,6 0 0 1 -6,-6 z" />
      <line x1={6} y1={26} x2={58} y2={26} />
      <path d="M14,34 q6,-3 12,0 t12,0 t12,0" strokeWidth={1} />
      <path d="M22,20 q-3,-4 0,-8 q3,-4 0,-8 M32,20 q-3,-4 0,-8 q3,-4 0,-8 M42,20 q-3,-4 0,-8 q3,-4 0,-8" strokeWidth={1} />
      <path d="M26,40 h12" strokeWidth={1} />
    </g>
  ),
  hangCool: (
    <g>
      <path d="M32,6 v6 a4,4 0 1 1 -4,4" />
      <path d="M12,24 L32,18 L52,24" />
      <path d="M20,22 v32 M44,22 v32" strokeDasharray="5 2" />
      <Drop x={20} y={60} s={0.4} />
      <Drop x={44} y={60} s={0.4} />
    </g>
  ),
  rulerChain: (
    <g>
      <Chain x={4} y={26} n={5} pitch={11} />
      <Ruler x={4} y={38} w={58} />
      <line x1={6} y1={22} x2={6} y2={50} strokeWidth={1} />
      <line x1={61} y1={22} x2={61} y2={50} strokeWidth={1} />
    </g>
  ),
  chainGauge: (
    <g>
      <Chain x={4} y={40} n={5} pitch={11} />
      <path d="M8,40 V22 H56 V40" strokeWidth={2.6} />
      <rect x={24} y={16} width={16} height={6} rx={1} />
    </g>
  ),
  // --- Bremse
  caliperLook: (
    <g>
      <Disc cx={30} cy={40} r={18} />
      <Caliper x={30} y={20} />
      <Eye x={52} y={10} s={0.8} />
      <path d="M44,13 L36,18" strokeWidth={1} strokeDasharray="2 2" />
    </g>
  ),
  padRemove: (
    <g>
      <rect x={14} y={14} width={26} height={22} rx={4} />
      <path d="M22,36 v18 h14 v-18" />
      <rect x={24} y={44} width={10} height={6} fill="currentColor" />
      <Arrow x1={29} y1={58} x2={29} y2={62} />
      <line x1={44} y1={25} x2={58} y2={25} strokeWidth={2.6} />
      <circle cx={42} cy={25} r={2} />
    </g>
  ),
  padCard: (
    <g>
      <rect x={8} y={14} width={20} height={36} rx={2} />
      <rect x={28} y={20} width={4} height={24} fill="currentColor" />
      <rect x={40} y={14} width={3} height={36} rx={1} />
      <Arrow x1={50} y1={32} x2={45} y2={32} />
      <line x1={30} y1={8} x2={30} y2={16} strokeWidth={1} />
      <line x1={41.5} y1={8} x2={41.5} y2={12} strokeWidth={1} />
    </g>
  ),
  padsOil: (
    <g>
      <rect x={14} y={20} width={14} height={30} rx={3} />
      <rect x={36} y={20} width={14} height={30} rx={3} />
      <Drop x={21} y={34} s={0.9} />
      <Drop x={43} y={38} s={0.6} />
    </g>
  ),
  pistonPush: (
    <g>
      <rect x={10} y={14} width={44} height={36} rx={6} />
      <circle cx={24} cy={32} r={7} />
      <circle cx={40} cy={32} r={7} />
      <rect x={30} y={4} width={4} height={34} rx={1} />
      <Arrow x1={18} y1={56} x2={12} y2={56} />
      <Arrow x1={46} y1={56} x2={52} y2={56} />
    </g>
  ),
  bedIn: (
    <g>
      <BikeSide x={2} y={6} s={0.85} />
      <Arrow x1={4} y1={10} x2={30} y2={10} />
      <text x={36} y={14} fontSize={10} stroke="none" fill="currentColor">
        ×10
      </text>
    </g>
  ),
  discEdge: (
    <g>
      <path d="M8,20 h40 v8 h-36 v8 h36 v8 h-40" />
      <path d="M48,20 v24" />
      <Eye x={54} y={12} s={0.6} />
    </g>
  ),
  rimPad: (
    <g>
      <path d="M8,44 a40,40 0 0 1 48,0" strokeWidth={4} />
      <rect x={20} y={20} width={24} height={8} rx={2} />
      <path d="M24,20 v8 M30,20 v8 M36,20 v8" strokeWidth={1} />
      <Arrow x1={32} y1={8} x2={32} y2={17} />
    </g>
  ),
  leverPull: (
    <g>
      <Lever x={28} y={20} />
      <ArcArrow cx={30} cy={20} r={26} a0={70} a1={110} />
      <line x1={8} y1={54} x2={52} y2={54} strokeWidth={1} strokeDasharray="2 3" />
    </g>
  ),
  fluidLabel: (
    <g>
      <rect x={10} y={18} width={44} height={28} rx={4} />
      <text x={32} y={30} fontSize={8} textAnchor="middle" stroke="none" fill="currentColor">
        DOT
      </text>
      <text x={32} y={41} fontSize={7} textAnchor="middle" stroke="none" fill="currentColor">
        MINERAL
      </text>
      <line x1={16} y1={33} x2={48} y2={33} strokeWidth={1} />
    </g>
  ),
  leak: (
    <g>
      <path d="M8,14 C20,14 24,30 36,30 S50,40 56,48" strokeWidth={3} />
      <rect x={30} y={26} width={10} height={8} rx={2} />
      <Drop x={36} y={46} s={0.8} />
      <Drop x={30} y={56} s={0.5} />
    </g>
  ),
  bleed: (
    <g>
      <Lever x={24} y={18} />
      <path d="M38,12 v-6 h10 v6 M43,6 v-2" />
      <rect x={36} y={12} width={14} height={10} rx={2} />
      <path d="M24,22 C24,40 40,44 44,58" strokeDasharray="3 2" />
      <circle cx={30} cy={36} r={1.6} />
      <circle cx={35} cy={44} r={1.2} />
      <Arrow x1={52} y1={52} x2={52} y2={34} />
    </g>
  ),
  // --- Reifen
  pumpGauge: (
    <g>
      <Pump x={32} y={34} s={1.4} />
    </g>
  ),
  wheelSpin: (
    <g>
      <Wheel cx={32} cy={32} r={20} />
      <ArcArrow cx={32} cy={32} r={27} a0={-150} a1={-30} />
    </g>
  ),
  tireShard: (
    <g>
      <Tire x={8} y={30} w={48} />
      <path d="M30,30 l3,-8 l3,8" fill="currentColor" />
      <path d="M44,10 l-8,12" />
      <path d="M43,9 l4,-3" strokeWidth={3} />
    </g>
  ),
  tireWear: (
    <g>
      <Tire x={8} y={12} w={48} />
      <Tire x={8} y={38} w={48} worn />
    </g>
  ),
  sidewall: (
    <g>
      <path d="M10,48 a26,26 0 0 1 44,0" strokeWidth={4} />
      <path d="M16,40 a20,20 0 0 1 32,0" strokeWidth={1} />
      <path d="M26,28 l3,4 l-2,3 l3,4" />
      <Eye x={50} y={14} s={0.7} />
    </g>
  ),
  tireSeat: (
    <g>
      <path d="M8,40 h48" strokeWidth={4} />
      <path d="M8,34 c10,0 38,0 48,0" strokeWidth={1} />
      <path d="M8,28 c10,-14 38,-14 48,0" />
      <Arrow x1={32} y1={50} x2={32} y2={40} />
    </g>
  ),
  // --- Tubeless
  valveDown: (
    <g>
      <Wheel cx={32} cy={32} r={20} />
      <rect x={44} y={44} width={4} height={8} transform="rotate(-45 46 48)" fill="currentColor" />
      <path d="M20,46 q12,6 24,0" strokeWidth={3} />
    </g>
  ),
  valveCore: (
    <g>
      <rect x={26} y={30} width={12} height={28} rx={2} />
      <rect x={29} y={14} width={6} height={14} />
      <line x1={32} y1={6} x2={32} y2={14} />
      <ArcArrow cx={32} cy={20} r={12} a0={200} a1={330} />
    </g>
  ),
  zipDip: (
    <g>
      <path d="M8,26 C20,16 44,16 56,26" strokeWidth={3} />
      <path d="M12,50 C24,58 40,58 52,50" strokeWidth={3} />
      <path d="M14,48 q18,6 36,0" strokeWidth={1} />
      <rect x={30} y={6} width={4} height={46} rx={1} />
      <line x1={30} y1={44} x2={34} y2={44} strokeWidth={4} />
    </g>
  ),
  sealantIn: (
    <g>
      <g transform="rotate(180 32 20)">
        <Bottle x={32} y={6} s={0.9} />
      </g>
      <path d="M32,34 C32,44 24,46 24,56" />
      <rect x={20} y={54} width={8} height={6} rx={1} />
    </g>
  ),
  shakeSpread: (
    <g>
      <Wheel cx={32} cy={34} r={18} />
      <ArcArrow cx={32} cy={34} r={25} a0={160} a1={20} />
      <path d="M6,10 l4,4 M58,10 l-4,4" />
    </g>
  ),
  // --- Antrieb
  cogWear: (
    <g>
      <Cog cx={18} cy={32} r={12} teeth={10} />
      <Cog cx={46} cy={32} r={12} teeth={10} worn />
    </g>
  ),
  chainSkip: (
    <g>
      <Cog cx={22} cy={36} r={14} teeth={12} />
      <path d="M8,22 C14,14 30,14 36,24" strokeDasharray="3 2" />
      <path d="M38,22 l6,-6 l2,6 l6,-6" strokeWidth={2.6} />
    </g>
  ),
  chainringBolts: (
    <g>
      <Cog cx={32} cy={32} r={22} teeth={22} />
      <circle cx={32} cy={20} r={2} />
      <circle cx={43} cy={36} r={2} />
      <circle cx={21} cy={36} r={2} />
      <AllenKey x={48} y={14} s={0.6} />
    </g>
  ),
  cassetteTool: (
    <g>
      <Cog cx={30} cy={34} r={16} teeth={14} />
      <path d="M30,34 L10,58" strokeWidth={3} />
      <path d="M30,34 L58,10" strokeWidth={3} />
      <ArcArrow cx={30} cy={34} r={10} a0={300} a1={190} />
    </g>
  ),
  boltTurn: (
    <g>
      <circle cx={32} cy={36} r={10} />
      <polygon points="32,30 37.2,33 37.2,39 32,42 26.8,39 26.8,33" />
      <AllenKey x={36} y={22} s={1} />
      <ArcArrow cx={32} cy={36} r={18} a0={150} a1={30} />
    </g>
  ),
  torque: (
    <g>
      <path d="M8,48 L44,20" strokeWidth={3.2} />
      <circle cx={46} cy={18} r={6} />
      <text x={24} y={56} fontSize={9} stroke="none" fill="currentColor">
        Nm
      </text>
    </g>
  ),
  // --- Züge
  cableFray: (
    <g>
      <line x1={6} y1={32} x2={36} y2={32} strokeWidth={2.6} />
      <path d="M36,32 l14,-10 M36,32 l16,-4 M36,32 l16,4 M36,32 l14,10 M36,32 l18,0" strokeWidth={1} />
    </g>
  ),
  housingKink: (
    <g>
      <path d="M6,44 C18,44 24,20 32,20 L36,30 C44,30 50,20 58,20" strokeWidth={4} />
      <path d="M30,14 l8,8 M38,14 l-8,8" />
    </g>
  ),
  cableOil: (
    <g>
      <line x1={6} y1={46} x2={58} y2={46} strokeWidth={2.6} />
      <g transform="rotate(180 30 18)">
        <Bottle x={30} y={4} s={0.7} />
      </g>
      <Drop x={30} y={38} s={0.6} />
    </g>
  ),
  barrelAdjust: (
    <g>
      <rect x={24} y={14} width={16} height={30} rx={3} />
      <path d="M24,20 h16 M24,26 h16 M24,32 h16 M24,38 h16" strokeWidth={1} />
      <line x1={32} y1={44} x2={32} y2={60} strokeWidth={2} />
      <ArcArrow cx={32} cy={29} r={20} a0={210} a1={330} />
    </g>
  ),
  electric: (
    <g>
      <rect x={14} y={20} width={30} height={24} rx={4} />
      <rect x={44} y={28} width={4} height={8} />
      <path d="M30,24 l-6,10 h8 l-6,10" strokeWidth={2.6} />
    </g>
  ),
  // --- Gabel / Lager
  forkWipe: (
    <g>
      <Fork x={32} y={36} />
      <Rag x={44} y={24} s={0.7} />
    </g>
  ),
  forkSag: (
    <g>
      <Fork x={32} y={40} />
      <line x1={21} y1={30} x2={27} y2={30} strokeWidth={3} />
      <Arrow x1={14} y1={14} x2={14} y2={30} />
      <line x1={10} y1={36} x2={18} y2={36} strokeWidth={1} />
    </g>
  ),
  frontRock: (
    <g>
      <Wheel cx={32} cy={40} r={16} />
      <path d="M38,8 L36,26 L32,40" strokeWidth={2.6} />
      <circle cx={37} cy={22} r={3} fill="currentColor" />
      <Arrow x1={10} y1={60} x2={22} y2={60} />
      <Arrow x1={54} y1={60} x2={42} y2={60} />
    </g>
  ),
  barTurn: (
    <g>
      <path d="M8,26 C16,18 48,18 56,26" strokeWidth={3} />
      <line x1={32} y1={20} x2={32} y2={50} strokeWidth={2.6} />
      <ArcArrow cx={32} cy={34} r={24} a0={200} a1={340} />
    </g>
  ),
  crankWiggle: (
    <g>
      <Cog cx={30} cy={34} r={14} teeth={14} />
      <line x1={30} y1={34} x2={46} y2={50} strokeWidth={3.2} />
      <Arrow x1={52} y1={40} x2={58} y2={46} />
      <Arrow x1={50} y1={60} x2={44} y2={54} />
    </g>
  ),
  hubWobble: (
    <g>
      <ellipse cx={32} cy={32} rx={8} ry={24} />
      <line x1={32} y1={8} x2={32} y2={56} strokeWidth={1} />
      <Arrow x1={44} y1={10} x2={54} y2={10} />
      <Arrow x1={20} y1={10} x2={10} y2={10} />
    </g>
  ),
  listen: (
    <g>
      <path d="M22,16 a12,12 0 0 1 24,4 c0,8 -8,10 -8,18 a6,6 0 0 1 -12,0" />
      <path d="M50,24 q4,6 0,12 M56,20 q6,10 0,20" strokeWidth={1} />
    </g>
  ),
  // --- Inspektion
  frameCrack: (
    <g>
      <polyline points="8,52 30,52 22,18 8,52" />
      <polyline points="30,52 52,20 22,18" />
      <path d="M38,30 l3,3 l-2,3 l3,3" strokeWidth={1.4} />
      <circle cx={42} cy={36} r={9} />
      <line x1={49} y1={43} x2={57} y2={51} strokeWidth={3} />
    </g>
  ),
  spokeSqueeze: (
    <g>
      <line x1={18} y1={6} x2={30} y2={58} />
      <line x1={46} y1={6} x2={34} y2={58} />
      <Arrow x1={8} y1={30} x2={22} y2={30} />
      <Arrow x1={56} y1={30} x2={42} y2={30} />
    </g>
  ),
  light: (
    <g>
      <path d="M10,24 h14 l6,-6 v28 l-6,-6 h-14 z" />
      <path d="M38,22 l14,-6 M38,32 h16 M38,42 l14,6" />
    </g>
  ),
  hanger: (
    <g>
      <Cog cx={30} cy={30} r={14} teeth={12} />
      <rect x={24} y={44} width={12} height={14} rx={3} />
      <circle cx={30} cy={52} r={2} />
      <line x1={30} y1={4} x2={30} y2={60} strokeWidth={1} strokeDasharray="3 2" />
      <Eye x={52} y={14} s={0.7} />
    </g>
  ),
  seatpost: (
    <g>
      <path d="M22,8 h20" strokeWidth={3} />
      <rect x={28} y={10} width={8} height={30} rx={1} />
      <path d="M24,34 h16 v24 h-16 z" />
      <Arrow x1={50} y1={36} x2={50} y2={14} />
    </g>
  ),
  axle: (
    <g>
      <line x1={6} y1={32} x2={50} y2={32} strokeWidth={4} />
      <path d="M50,32 h6 v-14" strokeWidth={3} />
      <circle cx={28} cy={32} r={8} />
      <ArcArrow cx={56} cy={22} r={7} a0={180} a1={20} />
    </g>
  ),
  wash: (
    <g>
      <path d="M14,30 h36 l-4,26 h-28 z" />
      <path d="M14,30 c6,-8 30,-8 36,0" />
      <circle cx={26} cy={18} r={3} />
      <circle cx={36} cy={14} r={4} />
      <circle cx={44} cy={20} r={2.5} />
    </g>
  ),
} satisfies Record<string, ReactNode>;

// ---------------------------------------------------------------- Werkzeug

const TOOLS = {
  rag: <Rag x={32} y={32} s={1.9} />,
  brush: (
    <g transform="rotate(-25 32 32)">
      <rect x={4} y={34} width={38} height={7} rx={3.5} />
      <rect x={42} y={30} width={18} height={7} rx={1} />
      <path d="M44,30 v-8 M48,30 v-8 M52,30 v-8 M56,30 v-8" />
    </g>
  ),
  soap: (
    <g>
      <Bottle x={26} y={8} s={1.4} />
      <circle cx={44} cy={20} r={3} />
      <circle cx={50} cy={30} r={2} />
      <circle cx={44} cy={36} r={2.5} />
    </g>
  ),
  bucket: (
    <g>
      <path d="M14,24 h36 l-4,30 h-28 z" />
      <path d="M14,24 C14,8 50,8 50,24" strokeWidth={1.4} />
      <path d="M18,32 q7,-3 14,0 t14,0" strokeWidth={1} />
    </g>
  ),
  degreaser: (
    <g>
      <Bottle x={28} y={6} s={1.45} />
      <path d="M46,20 l8,-4 M46,26 h10 M46,32 l8,4" strokeWidth={1} />
    </g>
  ),
  oil: (
    <g>
      <Bottle x={28} y={6} s={1.45} />
      <Drop x={50} y={14} s={0.8} />
    </g>
  ),
  wax: (
    <g>
      <Bottle x={28} y={6} s={1.45} />
      <rect x={44} y={10} width={12} height={8} rx={1} />
    </g>
  ),
  waxBlock: (
    <g>
      <path d="M12,30 l20,-10 l20,10 l-20,10 z" />
      <path d="M12,30 v12 l20,10 l20,-10 v-12 M32,40 v12" />
    </g>
  ),
  pot: SCENES.waxPot,
  hook: (
    <g>
      <path d="M32,8 v6 a4,4 0 1 1 -4,4" />
      <path d="M10,32 L32,22 L54,32 Z" />
    </g>
  ),
  ruler: <Ruler x={6} y={28} w={52} h={9} />,
  chainGauge: SCENES.chainGauge,
  pump: <Pump x={32} y={34} s={1.4} />,
  shockPump: (
    <g>
      <rect x={20} y={12} width={8} height={30} rx={2} />
      <circle cx={24} cy={48} r={7} />
      <path d="M28,20 C44,20 44,40 54,44" />
      <line x1={14} y1={12} x2={34} y2={12} strokeWidth={3} />
    </g>
  ),
  allen: <AllenKey x={32} y={32} s={1.6} />,
  torque: SCENES.torque,
  screwdriver: (
    <g>
      <rect x={8} y={26} width={20} height={12} rx={4} />
      <line x1={28} y1={32} x2={54} y2={32} strokeWidth={3} />
      <line x1={54} y1={28} x2={54} y2={36} strokeWidth={2} />
    </g>
  ),
  flashlight: (
    <g>
      <rect x={20} y={8} width={20} height={36} rx={4} />
      <circle cx={30} cy={16} r={3} />
      <path d="M22,48 l-8,10 M30,48 v12 M38,48 l8,10" strokeWidth={1} />
    </g>
  ),
  zipTie: (
    <g>
      <path d="M10,48 C10,20 54,20 54,40" />
      <rect x={6} y={46} width={10} height={8} rx={1} />
      <path d="M20,30 l2,3 M28,26 l2,3 M36,25 l2,3 M44,27 l2,3" strokeWidth={1} />
    </g>
  ),
  gloves: (
    <g>
      <path d="M20,58 V30 l-6,-8 a3,3 0 0 1 5,-3 l5,6 V10 a3,3 0 0 1 6,0 v14 V8 a3,3 0 0 1 6,0 v16 V12 a3,3 0 0 1 6,0 v16 v-8 a3,3 0 0 1 6,0 V44 c0,8 -6,14 -14,14 z" />
    </g>
  ),
  card: (
    <g>
      <rect x={10} y={18} width={44} height={28} rx={3} />
      <rect x={16} y={26} width={10} height={7} rx={1} strokeWidth={1} />
      <line x1={16} y1={40} x2={40} y2={40} strokeWidth={1} />
    </g>
  ),
  tireLever: (
    <g>
      <path d="M12,52 L44,14 a4,4 0 0 1 6,2 l-2,6 L18,56 a4,4 0 0 1 -6,-4 z" />
      <circle cx={18} cy={50} r={2} />
    </g>
  ),
  pliers: (
    <g>
      <path d="M30,30 L10,56 M34,30 L54,56" strokeWidth={3} />
      <path d="M28,32 L22,8 a3,3 0 0 1 5,-1 L34,30 M36,32 L42,8 a3,3 0 0 0 -5,-1 L30,30" />
      <circle cx={32} cy={31} r={2} />
    </g>
  ),
  linkPliers: (
    <g>
      <path d="M26,34 L8,56 M38,34 L56,56" strokeWidth={3} />
      <path d="M26,34 L18,14 h-6 M38,34 L46,14 h6" strokeWidth={2.6} />
      <circle cx={32} cy={34} r={3} />
    </g>
  ),
  spirit: (
    <g>
      <rect x={20} y={18} width={24} height={36} rx={3} />
      <rect x={26} y={8} width={12} height={10} rx={1} />
      <path d="M26,36 l6,-10 l6,10 l-6,6 z" strokeWidth={1.4} />
    </g>
  ),
  sealant: (
    <g>
      <Bottle x={28} y={6} s={1.45} />
      <path d="M20,40 q8,5 16,0" strokeWidth={1} />
    </g>
  ),
  valveTool: SCENES.valveCore,
  bleedKit: (
    <g>
      <rect x={14} y={24} width={30} height={12} rx={2} />
      <line x1={44} y1={30} x2={56} y2={30} strokeWidth={1.4} />
      <line x1={6} y1={30} x2={14} y2={30} strokeWidth={3} />
      <line x1={6} y1={24} x2={6} y2={36} strokeWidth={3} />
      <path d="M20,24 v12 M26,24 v12 M32,24 v12" strokeWidth={1} />
    </g>
  ),
  bleedBlock: (
    <g>
      <rect x={20} y={12} width={24} height={40} rx={3} />
      <line x1={32} y1={12} x2={32} y2={52} strokeWidth={1} />
    </g>
  ),
  cassetteTool: SCENES.cassetteTool,
  cableCutter: (
    <g>
      <path d="M30,30 L12,56 M34,30 L52,56" strokeWidth={3} />
      <path d="M30,30 C20,22 22,10 30,6 M34,30 C44,22 42,10 34,6" />
      <circle cx={32} cy={30} r={2} />
    </g>
  ),
  standMount: SCENES.standBike,
  notebook: SCENES.notebook,
} satisfies Record<string, ReactNode>;

export type PictoName = keyof typeof SCENES;
export type ToolName = keyof typeof TOOLS;
export const PICTO_NAMES = Object.keys(SCENES) as PictoName[];
export const TOOL_NAMES = Object.keys(TOOLS) as ToolName[];

export type PictoMark = "ok" | "bad" | "warn";

function Mark({ mark }: { mark: PictoMark }) {
  if (mark === "ok") {
    return (
      <g className="sq-picto-ok" strokeWidth={2.6}>
        <circle cx={54} cy={54} r={8} fill="var(--card, #fff)" />
        <polyline points="50,54 53,57 58,51" />
      </g>
    );
  }
  if (mark === "bad") {
    return (
      <g className="sq-picto-bad" strokeWidth={2.6}>
        <circle cx={54} cy={54} r={8} fill="var(--card, #fff)" />
        <path d="M50.5,50.5 l7,7 M57.5,50.5 l-7,7" />
      </g>
    );
  }
  return (
    <g className="sq-picto-warn" strokeWidth={2.2}>
      <path d="M54,45 L62,60 H46 Z" fill="var(--card, #fff)" />
      <line x1={54} y1={50} x2={54} y2={55} />
      <circle cx={54} cy={57.6} r={0.6} />
    </g>
  );
}

const SVG_PROPS = {
  viewBox: "0 0 64 64",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
};

export function Picto({ name, mark, size = 72 }: { name: PictoName; mark?: PictoMark; size?: number }) {
  return (
    <svg className="sq-picto" width={size} height={size} {...SVG_PROPS}>
      {SCENES[name]}
      {mark && <Mark mark={mark} />}
    </svg>
  );
}

export function ToolPicto({ name, size = 48 }: { name: ToolName; size?: number }) {
  return (
    <svg className="sq-picto sq-picto-tool" width={size} height={size} {...SVG_PROPS}>
      {TOOLS[name]}
    </svg>
  );
}

/** Nur der Bildinhalt (64×64-Raster), zum Einbetten in größere Szenen. */
export function pictoContent(name: PictoName): ReactNode {
  return SCENES[name];
}

export { Cog as PictoCog, Disc as PictoDisc, Mark as PictoMarkGlyph };
