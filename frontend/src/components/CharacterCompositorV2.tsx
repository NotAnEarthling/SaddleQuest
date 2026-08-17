// v2-Layer-Compositor (Milestone). Rendert die erforderlichen v2-Raster-Layer der
// aktuellen Config in den kanonischen 1024²-Raum (VS-01B) — Layer werden 1:1 bei
// Ursprung (0,0) gezeichnet: KEIN Skalieren, Stretchen, Warpen oder Neu-Zentrieren
// (ein gültiges Production-Raster ist bereits im Canonical Space registriert).
//
// Source of Truth: CharacterConfig → characterRenderer (RenderPlan) →
// characterAssetsV2 (Resolver/Anker). Keine zweite Resolver-/Anker-Logik hier.
// Reihenfolge kommt aus characterPreviewMode.compositorLayerKeys (= v2-Architektur).
//
// NICHT hier implementiert (bewusst, kein Fake): parametrische Surfaces
// (Brows/Nose/Mouth) und Paletten-Colorization (Skin/Hair/Iris) — das sind noch
// offene Renderer-Schritte, keine Raster-Layer.

import { useEffect, useMemo, useRef } from "react";
import { CHARACTER_V2_CANVAS, rasterAssetsForPlan } from "../characterAssetsV2";
import type { CharacterRenderPlan } from "../characterRenderer";

function loadImage(url: string): Promise<HTMLImageElement | null> {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = url;
  });
}

export default function CharacterCompositorV2({ plan }: { plan: CharacterRenderPlan }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  // Layer in kanonischer back→front-Reihenfolge (aus der v2-Architektur).
  const layers = useMemo(() => rasterAssetsForPlan(plan), [plan]);

  useEffect(() => {
    let cancelled = false;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const { width, height } = CHARACTER_V2_CANVAS;

    void Promise.all(layers.map((layer) => loadImage(layer.url))).then((images) => {
      if (cancelled) return;
      ctx.clearRect(0, 0, width, height);
      for (const img of images) {
        // 1:1 im Canonical Space — kein Scale/Warp/Recenter.
        if (img) ctx.drawImage(img, 0, 0);
      }
    });

    return () => {
      cancelled = true;
    };
  }, [layers]);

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
