import { useEffect, useMemo, useState } from "react";
import { rasterAssetsForPlan } from "../characterAssetsV2";
import type { CharacterRenderPlan } from "../characterRenderer";

export interface CharacterV2AssetStatus {
  ready: number;
  total: number;
  allReady: boolean;
  pending: boolean;
  missing: string[];
}

// Ein Raster-Layer gilt nur als production-ready, wenn: Datei ladbar (PNG),
// exakt 1024×1024 UND echter Alpha-Kanal vorhanden (freigestellt). Kein Fake-PASS.
// Alpha wird ehrlich geprüft: ein freigestellter Layer ist an mindestens einer
// Ecke transparent (alpha < 255). Same-Origin (/character/v2) → Canvas nicht tainted.
function probe(url: string): Promise<boolean> {
  return new Promise((resolve) => {
    const image = new Image();
    image.onload = () => {
      if (image.naturalWidth !== 1024 || image.naturalHeight !== 1024) return resolve(false);
      try {
        const canvas = document.createElement("canvas");
        canvas.width = 1024;
        canvas.height = 1024;
        const ctx = canvas.getContext("2d");
        if (!ctx) return resolve(false);
        ctx.drawImage(image, 0, 0);
        const corners: Array<[number, number]> = [
          [0, 0],
          [1023, 0],
          [0, 1023],
          [1023, 1023],
        ];
        const hasAlpha = corners.some(([x, y]) => ctx.getImageData(x, y, 1, 1).data[3] < 255);
        resolve(hasAlpha);
      } catch {
        resolve(false);
      }
    };
    image.onerror = () => resolve(false);
    image.src = `${url}?sq-probe=1`;
  });
}

export function useCharacterV2AssetStatus(plan: CharacterRenderPlan | null): CharacterV2AssetStatus {
  const assets = useMemo(() => (plan ? rasterAssetsForPlan(plan) : []), [plan]);
  const [status, setStatus] = useState<CharacterV2AssetStatus>({
    ready: 0,
    total: assets.length,
    allReady: false,
    pending: assets.length > 0,
    missing: [],
  });

  // `plan` ist bei jedem Render ein neues Objekt (CharacterCreator baut es inline) → am
  // INHALT festmachen. Mit [assets] lief der Effekt bei jedem Render, setStatus löste den
  // nächsten aus: Endlosschleife („Maximum update depth exceeded", gemessen 02.10.2026).
  const assetKey = assets.map((a) => a.url).join("|");

  useEffect(() => {
    let cancelled = false;
    if (!assets.length) {
      setStatus({ ready: 0, total: 0, allReady: false, pending: false, missing: [] });
      return;
    }
    setStatus((old) => ({ ...old, total: assets.length, pending: true }));
    Promise.all(assets.map(async (asset) => ({ asset, ok: await probe(asset.url) }))).then((results) => {
      if (cancelled) return;
      const ready = results.filter((r) => r.ok).length;
      const missing = results.filter((r) => !r.ok).map((r) => r.asset.key);
      setStatus({ ready, total: results.length, allReady: ready === results.length, pending: false, missing });
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [assetKey]);

  return status;
}
