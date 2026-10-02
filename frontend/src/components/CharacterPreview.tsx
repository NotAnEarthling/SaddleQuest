// Deterministische Live-Vorschau des frozen 17-Parameter-CharacterConfig.
// Sie ist bewusst ein Renderer-Adapter: finale modulare Art kann später hinter
// derselben Props-Grenze eingesetzt werden, ohne Creator, Save/Load oder IDs anzufassen.

import { useEffect, useState } from "react";
import { hexOf } from "../character";
import { REFERENCE_ASSET_URL, isReferenceDefault } from "../characterAssets";
import type { CharacterRenderPlan } from "../characterRenderer";
import type { PreviewMode } from "../characterPreviewMode";
import type { CharacterConfig, CharacterRegistry } from "../types";
import CharacterCompositorV2 from "./CharacterCompositorV2";

function n(id: string | undefined): number {
  return id ? Number.parseInt(id.slice(-2), 10) || 1 : 1;
}

function hairPath(id: number, faceRx: number): string {
  const l = 100 - faceRx;
  const r = 100 + faceRx;
  switch (id) {
    case 1: return `M ${l+7} 72 Q 100 43 ${r-7} 72 L ${r-5} 82 Q 100 58 ${l+5} 82 Z`;
    case 2: return `M ${l+5} 74 Q 100 44 ${r-5} 74 L ${r-4} 80 Q 100 61 ${l+4} 80 Z`;
    case 3: return `M ${l+2} 75 Q 100 39 ${r-2} 75 L ${r-2} 84 Q 100 58 ${l+2} 84 Z`;
    case 4: return `M ${l} 76 Q 83 38 132 53 Q ${r+2} 61 ${r} 83 L 118 68 Q 91 58 ${l} 87 Z`;
    case 5: return `M ${l-2} 72 Q 100 31 ${r+2} 72 L ${r+4} 111 Q 128 84 100 73 Q 71 84 ${l-4} 111 Z`;
    case 6: return `M ${l-5} 79 Q 67 47 83 53 Q 96 31 110 51 Q 128 39 139 62 Q ${r+6} 66 ${r+4} 103 L 127 81 Q 100 62 73 83 L ${l-5} 103 Z`;
    case 7: return `M ${l-3} 76 Q 100 38 ${r+3} 76 L 136 91 L 121 70 L 105 90 L 88 68 L 67 91 Z`;
    case 8: return `M ${l-7} 80 Q 76 35 100 49 Q 128 25 ${r+8} 72 L ${r+10} 139 Q 134 111 126 85 Q 116 69 106 63 Q 92 82 74 76 Q 66 106 ${l-8} 140 Z`;
    case 9: return `M ${l-4} 75 Q 100 34 ${r+4} 75 L ${r+8} 126 L 137 108 L 131 147 L 113 126 L 105 69 L 88 78 L ${l-4} 110 Z`;
    case 10: return `M ${l-8} 85 Q 58 60 76 44 Q 91 29 105 45 Q 128 25 140 51 Q 157 65 ${r+8} 88 L ${r+6} 111 L 133 90 Q 100 63 68 92 L ${l-6} 111 Z`;
    case 11: return `M ${l-6} 75 Q 81 32 99 48 Q 119 31 ${r+7} 75 L ${r+8} 142 L 128 118 L 121 73 L 104 62 L 100 112 L 95 62 L 78 74 L 71 118 L ${l-8} 142 Z`;
    case 12: return `M ${l-8} 76 Q 82 30 99 48 Q 119 30 ${r+8} 76 L ${r+10} 166 L 127 143 L 118 72 L 103 60 L 100 119 L 96 60 L 80 72 L 73 143 L ${l-10} 166 Z`;
    case 13: return `M ${l-10} 78 Q 70 36 100 50 Q 135 27 ${r+10} 75 L ${r+12} 165 Q 135 143 127 118 Q 119 91 109 67 Q 84 78 75 111 Q 67 142 ${l-12} 166 Z`;
    case 14: return `M ${l-11} 83 Q 59 53 78 41 Q 93 25 105 45 Q 130 25 142 54 Q ${r+11} 69 ${r+9} 91 L ${r+12} 164 L 137 140 L 127 94 Q 100 64 72 97 L ${l-12} 164 Z`;
    case 15: return `M ${l-5} 76 Q 100 34 ${r+5} 76 L ${r+3} 112 Q 132 87 119 69 Q 100 57 81 70 Q 68 87 ${l-3} 112 Z M 100 61 Q 145 105 120 158 Q 100 169 80 158 Q 58 109 100 61 Z`;
    case 16: return `M ${l-3} 76 Q 100 37 ${r+3} 76 L ${r+2} 100 Q 128 79 100 66 Q 71 79 ${l-2} 100 Z M 82 45 Q 100 23 118 45 Q 123 59 100 63 Q 76 59 82 45 Z`;
    default: return `M ${l} 76 Q 100 40 ${r} 76 L ${r} 88 Q 100 65 ${l} 88 Z`;
  }
}

export default function CharacterPreview({
  config,
  registry,
  mode,
  plan,
}: {
  config: CharacterConfig;
  registry: CharacterRegistry;
  /** Vom Editor entschiedener Vorschau-Modus (Source of Truth). */
  mode?: PreviewMode;
  /** RenderPlan der aktuellen Config — für den v2-Compositor. */
  plan?: CharacterRenderPlan | null;
}) {
  // Ohne mode-Prop fällt es auf das Step-4/5-Verhalten zurück (Default → Full-Body,
  // sonst prozedural). Full-Body- und Face-/v2-Logik bleiben strikt getrennt.
  const [referenceMissing, setReferenceMissing] = useState(false);
  const effectiveMode: PreviewMode =
    mode ?? (isReferenceDefault(config) ? "full-body-reference" : "live-fallback");

  // referenceMissing darf nicht "kleben" bleiben: ohne Reset zeigt die Vorschau
  // nach einem einzigen fehlgeschlagenen Ladeversuch für immer den Fallback,
  // selbst wenn man später (z. B. über "↺ Default") erneut in den Full-Body-
  // Modus wechselt — wirkt dann wie ein eingefrorenes "altes Modell".
  useEffect(() => {
    setReferenceMissing(false);
  }, [effectiveMode]);

  // FULL-BODY REFERENCE: freigestellter Referenz-Render (Character + Bike). Fehlt
  // die PNG → onError → prozedurale Vorschau unten.
  if (effectiveMode === "full-body-reference" && !referenceMissing) {
    return (
      <img
        src={REFERENCE_ASSET_URL}
        alt="Referenz-Charakter"
        style={{
          width: "100%",
          height: "100%",
          maxWidth: "100%",
          maxHeight: "100%",
          objectFit: "contain",
          display: "block",
          background: "transparent",
        }}
        onError={() => setReferenceMissing(true)}
      />
    );
  }

  // V2 MODULAR LIVE: erforderliche Raster-Layer sind production-ready → Compositor.
  if (effectiveMode === "v2-modular-live" && plan) {
    return <CharacterCompositorV2 config={config} />;
  }

  // LIVE FALLBACK: prozedurale deterministische Vorschau.
  const skin = hexOf(registry, "skin_tone", config.skin_tone) ?? "#cf9364";
  const hair = hexOf(registry, "hair_color", config.hair_color) ?? "#5c4433";
  const eye = hexOf(registry, "eye_color", config.eye_color) ?? "#5c4028";

  const face = n(config.base_face);
  const chin = n(config.chin_shape);
  const hairId = n(config.hairstyle);
  const beard = n(config.facial_hair);
  const es = n(config.eye_shape);
  const eb = n(config.eyebrow_shape);
  const et = n(config.eyebrow_thickness);
  const ns = n(config.nose_shape);
  const nz = n(config.nose_size);
  const ms = n(config.mouth_shape);
  const mw = n(config.mouth_width);
  const lh = n(config.lip_height);
  const lp = n(config.lip_projection);
  const lr = n(config.lip_ratio);

  const faceRx = 43 + face * 1.35;
  const faceRy = 61 + ((face + 1) % 3) * 1.6;
  const jaw = 25 + chin * 3.2;
  const eyeRx = 8.2 + (es === 2 || es === 3 ? 1.2 : es === 4 ? -1.0 : 0);
  const eyeRy = 3.2 + (es === 3 || es === 5 ? 1.35 : es === 4 ? -0.7 : es === 6 ? -0.25 : 0);
  const browY = 73 - (eb - 3) * 0.6;
  const browH = 1.5 + et * 1.15;
  const browTilt = [0, -1, -5, -9, -5, 6][Math.max(0, Math.min(5, eb - 1))];
  const noseW = 5.2 + nz * 1.9 + (ns === 3 ? 2 : ns === 2 ? -1 : 0);
  const noseLen = 14 + nz * 3 + (ns === 5 || ns === 6 ? 2 : ns === 4 ? -1 : 0);
  const mouthW = 12 + mw * 4.3;
  const totalLip = 3.2 + lh * 1.55;
  const upperShare = [0.61, 0.5, 0.39][Math.max(0, Math.min(2, lr - 1))];
  const upper = totalLip * upperShare;
  const lower = totalLip - upper;
  const lipHighlight = [0.06, 0.16, 0.28][Math.max(0, Math.min(2, lp - 1))];
  const mouthCurve = [-0.2, -1.0, 0.6, -0.5, 0.15][Math.max(0, Math.min(4, ms - 1))];

  return (
    <svg viewBox="0 0 200 220" width="100%" height="100%" role="img" aria-label="Live-Vorschau des Characters">
      <defs>
        <linearGradient id="sqSkin" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor={skin} />
          <stop offset="0.58" stopColor={skin} />
          <stop offset="1" stopColor="#171a21" stopOpacity=".18" />
        </linearGradient>
        <linearGradient id="sqJersey" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#101a2c" />
          <stop offset="1" stopColor="#211829" />
        </linearGradient>
      </defs>

      <path d="M 37 220 Q 41 174 73 164 L 84 155 L 116 155 L 127 164 Q 159 174 163 220 Z" fill="url(#sqJersey)" stroke="#111827" strokeWidth="2.4" />
      <path d="M 72 165 L 93 192 L 83 220 L 45 220 Q 47 183 72 165 Z" fill="#171a21" opacity=".9" />
      <path d="M 126 165 L 109 192 L 118 220 L 155 220 Q 153 183 126 165 Z" fill="#252a34" opacity=".9" />
      <path d="M 74 166 Q 58 181 55 213" fill="none" stroke="#20dceb" strokeWidth="2.3" />
      <path d="M 126 166 Q 139 180 145 207" fill="none" stroke="#20dceb" strokeWidth="1.1" opacity=".65" />
      <circle cx="145" cy="207" r="2.2" fill="#ff6b2c" />

      <path d={`M 85 143 L 84 167 Q 100 179 116 167 L 115 143 Z`} fill={skin} stroke="#2c2527" strokeWidth="1.8" />

      <path d={hairPath(hairId, faceRx)} fill={hair} opacity=".96" stroke="#211d24" strokeWidth="2.4" strokeLinejoin="round" />

      <circle cx={104 - faceRx} cy="105" r="8.3" fill={skin} stroke="#2d2528" strokeWidth="1.4" />
      <circle cx={96 + faceRx} cy="105" r="8.3" fill={skin} stroke="#2d2528" strokeWidth="1.4" />

      <ellipse cx="100" cy="100" rx={faceRx} ry={faceRy} fill="url(#sqSkin)" stroke="#2b2427" strokeWidth="2.8" />
      <path d={`M ${100 - jaw} 122 Q 100 ${153 + chin * 1.8} ${100 + jaw} 122`} fill="none" stroke="#2b2427" strokeWidth="2.1" />

      <path d={`M 62 103 Q 67 126 82 140`} fill="none" stroke="#7c4f3c" strokeWidth="1.2" opacity=".35" />
      <path d={`M 138 103 Q 133 126 118 140`} fill="none" stroke="#36242c" strokeWidth="1.5" opacity=".35" />

      <ellipse cx="79" cy="89" rx={eyeRx} ry={eyeRy} fill="#f2efe9" stroke="#29242a" strokeWidth="1.4" />
      <ellipse cx="121" cy="89" rx={eyeRx} ry={eyeRy} fill="#f2efe9" stroke="#29242a" strokeWidth="1.4" />
      <circle cx="79" cy="89" r={Math.min(4.3, eyeRy + 0.7)} fill={eye} stroke="#171a21" strokeWidth="1.1" />
      <circle cx="121" cy="89" r={Math.min(4.3, eyeRy + 0.7)} fill={eye} stroke="#171a21" strokeWidth="1.1" />
      <circle cx="79" cy="89" r="1.65" fill="#171a21" />
      <circle cx="121" cy="89" r="1.65" fill="#171a21" />
      <circle cx="77.7" cy="87.6" r=".75" fill="#fff" opacity=".9" />
      <circle cx="119.7" cy="87.6" r=".75" fill="#fff" opacity=".9" />

      <rect x="65" y={browY} width="28" height={browH} rx={browH / 2} fill={hair} transform={`rotate(${browTilt} 79 ${browY})`} />
      <rect x="107" y={browY} width="28" height={browH} rx={browH / 2} fill={hair} transform={`rotate(${-browTilt} 121 ${browY})`} />

      <path d={`M 100 94 C ${98 - noseW / 2} 103, ${100 - noseW} ${101 + noseLen}, ${100 - noseW} ${101 + noseLen} Q 100 ${105 + noseLen} ${100 + noseW} ${101 + noseLen}`} fill="none" stroke="#5c3d37" strokeWidth={ns === 6 ? 1.9 : 1.45} strokeLinecap="round" />
      <path d={`M ${100 - noseW + 1} ${101 + noseLen} Q 100 ${106 + noseLen} ${100 + noseW - 1} ${101 + noseLen}`} fill="none" stroke="#2b2427" strokeWidth=".8" opacity=".55" />

      <ellipse cx="100" cy="130" rx={mouthW} ry={upper} fill="#a9564d" opacity=".88" />
      <ellipse cx="100" cy={130 + lower * 0.57} rx={mouthW * 0.97} ry={lower} fill="#b9685c" opacity=".9" />
      <path d={`M ${100 - mouthW} 130 Q 100 ${130 + mouthCurve} ${100 + mouthW} 130`} fill="none" stroke="#4e292b" strokeWidth="1.15" strokeLinecap="round" />
      <ellipse cx="100" cy="128.9" rx={mouthW * 0.46} ry={Math.max(0.55, totalLip * 0.19)} fill="#fff" opacity={lipHighlight} />

      {beard > 1 && (
        <>
          <path d={`M ${62 + (beard < 4 ? 6 : 0)} 112 Q 68 142 100 ${150 + Math.min(beard, 6) * 2.2} Q 132 142 ${138 - (beard < 4 ? 6 : 0)} 112 Q 124 134 100 140 Q 76 134 ${62 + (beard < 4 ? 6 : 0)} 112 Z`} fill={hair} opacity={beard === 2 ? 0.25 : beard === 3 ? 0.44 : beard === 7 ? 0.1 : 0.82} />
          {(beard === 7 || beard === 8 || beard === 9 || beard === 10) && <path d="M 84 122 Q 100 116 116 122 Q 100 128 84 122 Z" fill={hair} opacity=".9" />}
        </>
      )}

      <path d={hairPath(hairId, faceRx)} fill={hair} opacity=".18" transform="translate(0 2)" />
    </svg>
  );
}
