// v2 Renderer — Paletten + Farb-Helfer (Spec renderer-spec/sqcc_v2_palettes.json).
//
// Colorization ist material-erhaltend (Luminance-preserving Gradient Map, NICHT
// Multiply). Interpolation der Stops in LINEAR-sRGB. Diese Datei liefert die
// Stop-Daten je Palette-ID und die reinen Farbmathe-Helfer (testbar, kein DOM).

// --- Farbmathe (rein) --------------------------------------------------------

export interface Rgb {
  r: number; // 0..1 (sRGB)
  g: number;
  b: number;
}

export function hexToRgb(hex: string): Rgb {
  const h = hex.replace("#", "");
  return {
    r: parseInt(h.slice(0, 2), 16) / 255,
    g: parseInt(h.slice(2, 4), 16) / 255,
    b: parseInt(h.slice(4, 6), 16) / 255,
  };
}

export function srgbToLinear(c: number): number {
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
}

export function linearToSrgb(c: number): number {
  const v = c <= 0.0031308 ? c * 12.92 : 1.055 * c ** (1 / 2.4) - 0.055;
  return Math.min(1, Math.max(0, v));
}

export function hexToLinear(hex: string): Rgb {
  const s = hexToRgb(hex);
  return { r: srgbToLinear(s.r), g: srgbToLinear(s.g), b: srgbToLinear(s.b) };
}

// Mischt zwei Farben in LINEAR-sRGB (t=0 → a, t=1 → b) und gibt sRGB-Hex zurück.
export function mixHex(a: string, b: string, t: number): string {
  const la = hexToLinear(a);
  const lb = hexToLinear(b);
  const to255 = (lin: number) => Math.round(linearToSrgb(lin) * 255);
  const r = to255(la.r + (lb.r - la.r) * t);
  const g = to255(la.g + (lb.g - la.g) * t);
  const bl = to255(la.b + (lb.b - la.b) * t);
  const hx = (n: number) => n.toString(16).padStart(2, "0");
  return `#${hx(r)}${hx(g)}${hx(bl)}`;
}

// --- Palette-Daten (aus sqcc_v2_palettes.json, frozen) -----------------------
// Skin/Hair: 3 Stops [Shadow, Base, Light]. Iris: 4 Stops [Shadow…Light].

export const SKIN_PALETTE: Record<string, string[]> = {
  ST01: ["#C99A8D", "#F1C5B4", "#FFE5D8"],
  ST02: ["#BE8876", "#E8B39C", "#FBD5C1"],
  ST03: ["#B67860", "#DEA087", "#F4C4A9"],
  ST04: ["#AA694F", "#D49170", "#EFB493"],
  ST05: ["#9C5A43", "#C98261", "#E9AA84"],
  ST06: ["#864B39", "#B56E53", "#D99772"],
  ST07: ["#703C30", "#9E5D48", "#C98061"],
  ST08: ["#593027", "#864D3C", "#AF6C53"],
  ST09: ["#42231E", "#6D3D31", "#945944"],
  ST10: ["#2C1816", "#523027", "#7D4A3A"],
};

export const HAIR_PALETTE: Record<string, string[]> = {
  HC01: ["#171A21", "#303640", "#525B68"],
  HC02: ["#241914", "#493025", "#79523D"],
  HC03: ["#352016", "#68402B", "#A16A47"],
  HC04: ["#432319", "#82462F", "#BC7550"],
  HC05: ["#50231A", "#963F2D", "#D06C48"],
  HC06: ["#3F2820", "#795143", "#B98870"],
  HC07: ["#3A3025", "#74634C", "#AA9473"],
  HC08: ["#363339", "#716C76", "#A59FAB"],
  HC09: ["#50555D", "#858C95", "#BCC2C9"],
  HC10: ["#858C95", "#C5CAD0", "#EEF0F3"],
};

export const IRIS_PALETTE: Record<string, string[]> = {
  EC01: ["#263242", "#49617A", "#728DA3", "#B9CDD9"],
  EC02: ["#382219", "#714632", "#A46D4C", "#D7B18D"],
  EC03: ["#30271A", "#695934", "#9B8650", "#D7C996"],
  EC04: ["#163A35", "#286F62", "#48A590", "#9BD4C3"],
  EC05: ["#19304A", "#285E91", "#468BC4", "#A1C7E4"],
  EC06: ["#263720", "#537744", "#82A768", "#BDD3A5"],
  EC07: ["#38223F", "#714979", "#A874AF", "#D9B3DD"],
  EC08: ["#41454D", "#727A84", "#AAB2BA", "#E0E4E7"],
};

// Bequeme Zugriffe mit Fallback auf den Default (ST05/HC03/EC02).
export const skinStops = (id: string): string[] => SKIN_PALETTE[id] ?? SKIN_PALETTE.ST05;
export const hairStops = (id: string): string[] => HAIR_PALETTE[id] ?? HAIR_PALETTE.HC03;
export const irisStops = (id: string): string[] => IRIS_PALETTE[id] ?? IRIS_PALETTE.EC02;
