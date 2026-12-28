// Liefert den Look des 3D-Avatars (avatar3d.ts lookFrom) — lädt, was die Seite nicht selbst
// live mitbringt: Charakter-Config + Registry (Identität) und die Ausstattung (Umkleide).
// Seiten mit ungespeichertem Stand übergeben ihn als `live`, damit die 3D-Ansicht sofort folgt.

import { useEffect, useMemo, useState } from "react";
import * as api from "../api";
import { bikeRender, loadBodyPreset, lookFrom, type AvatarLook, type BodyPreset } from "../avatar3d";
import type { CharacterConfig, CharacterRegistry, CosmeticItem, SlotValue } from "../types";

interface Live {
  config?: CharacterConfig | null;
  registry?: CharacterRegistry | null;
  slots?: Record<string, SlotValue> | null;
  resolvedBase?: string | null;
  body?: BodyPreset;
  /** Rad-Umbau (Werkstatt): ungespeicherter Look + Katalog; sonst das Standard-Rad aus dem Stall. */
  bikeLook?: Record<string, string> | null;
  bikeItems?: readonly CosmeticItem[];
}

interface Fetched {
  config: CharacterConfig | null;
  registry: CharacterRegistry | null;
  slots: Record<string, SlotValue> | null;
  resolvedBase: string | null;
  bikeLook: Record<string, string> | null;
  bikeItems: CosmeticItem[];
}

export function useAvatarLook(live: Live = {}): AvatarLook | null {
  const needConfig = live.config === undefined;
  const needRegistry = live.registry === undefined;
  const needSlots = live.slots === undefined;
  // Seiten, die die Figur gar nicht zeigen, übergeben config/registry/slots = null:
  // dann auch kein Rad nachladen.
  const off = live.config === null && live.registry === null && live.slots === null;
  const needBike = live.bikeLook === undefined && !off;
  const needItems = live.bikeItems === undefined && !off;
  const [fetched, setFetched] = useState<Fetched | null>(null);

  useEffect(() => {
    let alive = true;
    // Fehler einzeln abfangen: fehlt z. B. die Ausstattung, zeigt die Figur eben den Standard-Look.
    Promise.all([
      needConfig ? api.getCharacter().then((s) => s.config).catch(() => null) : Promise.resolve(null),
      needRegistry ? api.getCharacterRegistry().catch(() => null) : Promise.resolve(null),
      needSlots ? api.getAppearance().catch(() => null) : Promise.resolve(null),
      needBike ? api.listBikes().catch(() => null) : Promise.resolve(null),
      needItems ? api.getCosmetics().catch(() => null) : Promise.resolve(null),
    ]).then(([config, registry, appearance, bikes, cosmetics]) => {
      if (!alive) return;
      // Die Figur fährt das Standard-Rad (dieselbe Wahl wie beim Upload)
      const bike = bikes?.find((b) => b.is_default && !b.archived) ?? bikes?.find((b) => !b.archived) ?? null;
      setFetched({
        config,
        registry,
        slots: appearance?.slots ?? null,
        resolvedBase: appearance?.resolved_figure_base ?? null,
        bikeLook: bike?.look ?? null,
        bikeItems: cosmetics?.items ?? [],
      });
    });
    return () => {
      alive = false;
    };
  }, [needConfig, needRegistry, needSlots, needBike, needItems]);

  const body = live.body ?? loadBodyPreset();
  return useMemo(() => {
    if (!fetched) return null;
    return lookFrom({
      config: live.config !== undefined ? live.config : fetched.config,
      registry: live.registry !== undefined ? live.registry : fetched.registry,
      slots: live.slots !== undefined ? live.slots : fetched.slots,
      resolvedBase: live.resolvedBase !== undefined ? live.resolvedBase : fetched.resolvedBase,
      body,
      bike: bikeRender(
        live.bikeLook !== undefined ? live.bikeLook : fetched.bikeLook,
        live.bikeItems !== undefined ? live.bikeItems : fetched.bikeItems,
      ),
    });
  }, [fetched, live.config, live.registry, live.slots, live.resolvedBase, live.bikeLook, live.bikeItems, body]);
}
