// v2-Layer-Compositor (Milestone: Colorization + parametrische Surfaces).
//
// Pipeline: CharacterConfig → characterRenderer (Plan) → characterAssetsV2
// (Raster in kanonischer Z-Order) → je Layer material-erhaltende Colorization
// (Skin/Hair/Iris) → parametrische Surfaces (Brauen/Nase/Mund) zwischen eyes.ink
// und hair.front. Alles 1:1 im 1024²-Raum (VS-01B): kein Scale/Warp/Recenter.
//
// Raster werden NICHT skaliert. Colorization ändert nur RGB freigegebener Material-
// pixel, nie Alpha/Geometrie. Parametrische Surfaces sind kein Raster (kein Fake-PNG).

import { useEffect, useMemo, useRef } from "react";
import { CHARACTER_V2_CANVAS, rasterAssetsForPlan } from "../characterAssetsV2";
import { buildCharacterRenderPlan, characterRenderCacheKey } from "../characterRenderer";
import { colorizeRgba } from "../characterV2Colorize";
import { hairStops, irisStops, skinStops } from "../characterV2Palettes";
import { drawParametricSurfaces } from "../characterV2Surfaces";
import type { CharacterConfig } from "../types";

function loadImage(url: string): Promise<HTMLImageElement | null> {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = url;
  });
}

// Welche Palette bekommt ein Raster-Layer? (null = keine Colorization)
function stopsForKey(key: string, config: CharacterConfig): string[] | null {
  if (key.startsWith("bust") || key.startsWith("head")) return skinStops(config.skin_tone);
  if (key.startsWith("hair")) return hairStops(config.hair_color);
  if (key.endsWith(".iris")) return irisStops(config.eye_color);
  return null; // sclera, ink
}

export default function CharacterCompositorV2({ config }: { config: CharacterConfig }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const plan = useMemo(() => buildCharacterRenderPlan(config), [config]);
  const layers = useMemo(() => rasterAssetsForPlan(plan), [plan]);
  const sig = characterRenderCacheKey(config);

  useEffect(() => {
    let cancelled = false;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const { width, height } = CHARACTER_V2_CANVAS;

    // Sofort leeren statt erst nach dem Laden: sonst bleibt der alte Composite
    // bis dahin sichtbar stehen ("altes Modell über dem neuen") — derselbe
    // Canvas-Knoten überlebt Config-Änderungen, nur sein Inhalt soll wechseln.
    ctx.clearRect(0, 0, width, height);

    void Promise.all(layers.map((layer) => loadImage(layer.url))).then((images) => {
      if (cancelled) return;
      ctx.clearRect(0, 0, width, height);
      ctx.lineCap = "round";
      ctx.lineJoin = "round";

      // Ein Offscreen-Canvas für die Colorization einzelner Layer.
      const off = document.createElement("canvas");
      off.width = width;
      off.height = height;
      const octx = off.getContext("2d");

      let surfacesDrawn = false;
      layers.forEach((layer, i) => {
        // Surfaces zwischen eyes.ink und hair.front (front ist der letzte Layer).
        if (!surfacesDrawn && layer.key.endsWith(".front")) {
          ctx.globalAlpha = 1;
          drawParametricSurfaces(ctx, config);
          surfacesDrawn = true;
        }
        const img = images[i];
        if (!img) return;
        const stops = stopsForKey(layer.key, config);
        if (stops && octx) {
          octx.clearRect(0, 0, width, height);
          octx.drawImage(img, 0, 0);
          const id = octx.getImageData(0, 0, width, height);
          colorizeRgba(id.data, stops);
          octx.putImageData(id, 0, 0);
          ctx.drawImage(off, 0, 0);
        } else {
          ctx.drawImage(img, 0, 0);
        }
      });
      if (!surfacesDrawn) {
        ctx.globalAlpha = 1;
        drawParametricSurfaces(ctx, config);
      }
    });

    return () => {
      cancelled = true;
    };
    // sig deckt alle 17 Felder ab (Config-Änderung → Neuzeichnen).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layers, sig]);

  return (
    <canvas
      ref={canvasRef}
      width={CHARACTER_V2_CANVAS.width}
      height={CHARACTER_V2_CANVAS.height}
      aria-label="Modulare v2-Vorschau"
      style={{
        width: "100%",
        height: "100%",
        maxWidth: "100%",
        maxHeight: "100%",
        objectFit: "contain",
        display: "block",
        background: "transparent",
      }}
    />
  );
}
