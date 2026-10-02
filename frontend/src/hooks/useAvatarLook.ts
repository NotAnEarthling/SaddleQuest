// Liefert den Look des 3D-Avatars (avatar3d.ts lookFrom) — lädt, was die Seite nicht selbst
// live mitbringt: Charakter-Config + Registry (Identität) und die Ausstattung (Umkleide).
// Seiten mit ungespeichertem Stand übergeben ihn als `live`, damit die 3D-Ansicht sofort folgt.

import { useEffect, useMemo, useState } from "react";
import * as api from "../api";
import { loadBodyPreset, lookFrom, type AvatarLook, type BodyPreset } from "../avatar3d";
import type { CharacterConfig, CharacterRegistry, SlotValue } from "../types";

interface Live {
  config?: CharacterConfig | null;
  registry?: CharacterRegistry | null;
  slots?: Record<string, SlotValue> | null;
  resolvedBase?: string | null;
  body?: BodyPreset;
}

interface Fetched {
  config: CharacterConfig | null;
  registry: CharacterRegistry | null;
  slots: Record<string, SlotValue> | null;
  resolvedBase: string | null;
}

export function useAvatarLook(live: Live = {}): AvatarLook | null {
  const needConfig = live.config === undefined;
  const needRegistry = live.registry === undefined;
  const needSlots = live.slots === undefined;
  const [fetched, setFetched] = useState<Fetched | null>(null);

  useEffect(() => {
    let alive = true;
    // Fehler einzeln abfangen: fehlt z. B. die Ausstattung, zeigt die Figur eben den Standard-Look.
    Promise.all([
      needConfig ? api.getCharacter().then((s) => s.config).catch(() => null) : Promise.resolve(null),
      needRegistry ? api.getCharacterRegistry().catch(() => null) : Promise.resolve(null),
      needSlots ? api.getAppearance().catch(() => null) : Promise.resolve(null),
    ]).then(([config, registry, appearance]) => {
      if (!alive) return;
      setFetched({
        config,
        registry,
        slots: appearance?.slots ?? null,
        resolvedBase: appearance?.resolved_figure_base ?? null,
      });
    });
    return () => {
      alive = false;
    };
  }, [needConfig, needRegistry, needSlots]);

  const body = live.body ?? loadBodyPreset();
  return useMemo(() => {
    if (!fetched) return null;
    return lookFrom({
      config: live.config !== undefined ? live.config : fetched.config,
      registry: live.registry !== undefined ? live.registry : fetched.registry,
      slots: live.slots !== undefined ? live.slots : fetched.slots,
      resolvedBase: live.resolvedBase !== undefined ? live.resolvedBase : fetched.resolvedBase,
      body,
    });
  }, [fetched, live.config, live.registry, live.slots, live.resolvedBase, body]);
}
