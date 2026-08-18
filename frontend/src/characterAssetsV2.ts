import type { CharacterRenderPlan } from "./characterRenderer";

// Character Creator 2D v2 runtime namespace. Kept separate from the historical
// v1 reference asset contract in characterAssets.ts.
export const CHARACTER_V2_ASSET_ROOT = "/character/v2";

// SCHALTER für den V2-MODULAR-LIVE-Modus. Freigeschaltet (true), seit der Composite
// eingefärbt ist (Paletten-Colorization) und Brauen/Nase/Mund rendert — er besteht
// das Activation-Gate der Renderer-Spec (Default ST05/HC03/EC02 + EB01/ET02 +
// NS01/NZ02 + MS01… sichtbar/ausgerichtet). Bei Bedarf auf `false` zurückstellen,
// dann bleibt die Vorschau auf Full-Body-Referenz bzw. der prozeduralen Vorschau.
export const V2_COMPOSITE_ENABLED = true;
export const CHARACTER_V2_CANVAS = { width: 1024, height: 1024 } as const;

// VS-01B canonical production anchors. LEFT/RIGHT are anatomical character side.
export const CHARACTER_V2_ANCHORS = {
  faceMidlineX: 512,
  scalpCenter: { x: 512, y: 154 },
  templeL: { x: 652, y: 286 },
  templeR: { x: 372, y: 286 },
  browCenterL: { x: 576, y: 360 },
  browCenterR: { x: 448, y: 360 },
  eyeCenterL: { x: 584, y: 404 },
  eyeCenterR: { x: 440, y: 404 },
  noseBridge: { x: 512, y: 458 },
  noseTip: { x: 512, y: 512 },
  mouthCenter: { x: 512, y: 560 },
  mouthEndpointL: { x: 579, y: 560 },
  mouthEndpointR: { x: 445, y: 560 },
  jawAnchorL: { x: 628, y: 622 },
  jawAnchorR: { x: 396, y: 622 },
  chinTip: { x: 512, y: 672 },
  earCenterL: { x: 676, y: 432 },
  earCenterR: { x: 348, y: 432 },
  neckAnchorL: { x: 586, y: 726 },
  neckAnchorR: { x: 438, y: 726 },
  napeAnchor: { x: 512, y: 706 },
  shoulderY: 812,
} as const;

export const CHARACTER_V2_BOUNDS = {
  head: [320, 136, 704, 744],
  hairAllocation: [240, 48, 784, 792],
  bust: [144, 704, 880, 976],
  composite: [144, 48, 880, 976],
  faceClipAllocation: [336, 248, 688, 704],
} as const;

export interface CharacterV2RasterAsset {
  key: string;
  url: string;
  requiredForComposite: boolean;
}

function keyToPath(key: string): string {
  // Runtime keys intentionally remain stable; URLs are a replaceable storage concern.
  const parts = key.split(".");
  if (key === "bust.default") return `${CHARACTER_V2_ASSET_ROOT}/bust/default.png`;
  if (parts[0] === "head") return `${CHARACTER_V2_ASSET_ROOT}/head/${parts[1]}/${parts[2]}/head.png`;
  if (parts[0] === "faceclip") return `${CHARACTER_V2_ASSET_ROOT}/head/${parts[1]}/${parts[2]}/faceclip.png`;
  if (parts[0] === "hair") return `${CHARACTER_V2_ASSET_ROOT}/hair/${parts[1]}/${parts[2]}.png`;
  if (parts[0] === "eyes") return `${CHARACTER_V2_ASSET_ROOT}/eyes/${parts[1]}/${parts[2]}.png`;
  return `${CHARACTER_V2_ASSET_ROOT}/unresolved/${encodeURIComponent(key)}.png`;
}

// Only true raster files are probed here. Parametric surfaces and palettes are
// generated/resolved by the renderer and therefore are not treated as missing PNGs.
export function rasterAssetsForPlan(plan: CharacterRenderPlan): CharacterV2RasterAsset[] {
  const keys = [
    plan.bustKey,
    plan.hairBackKey,
    plan.headKey,
    plan.hairShadowKey,
    plan.eyesScleraKey,
    plan.eyesIrisKey,
    plan.eyesInkKey,
    plan.hairFrontKey,
  ];
  return keys.map((key) => ({ key, url: keyToPath(key), requiredForComposite: true }));
}
