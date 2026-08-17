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

function probe(url: string): Promise<boolean> {
  return new Promise((resolve) => {
    const image = new Image();
    image.onload = () => resolve(image.naturalWidth === 1024 && image.naturalHeight === 1024);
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
  }, [assets]);

  return status;
}
