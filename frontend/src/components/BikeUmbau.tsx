// Rad-Umbau (Werkstatt-Reiter „Umbau“, Plan 28.12.2026): Lack, Akzent, Lenkerband, Sattel,
// Laufräder, Reifen und Bremsen des 3D-Rads wählen. Das Rad oben ändert sich sofort; die Figur
// fährt es danach so über Karte, Spiegel und Widget.
//
// Gespeichert wird PRO RAD (Bike.look) und automatisch kurz nach jeder Änderung — wie im
// Charakter-Editor. Die Teile kommen aus dem Kosmetik-Katalog (/me/cosmetics, Fächer bike_*);
// Name, Farbe und Variante stehen nur dort. Gesperrte Teile sind sichtbar, aber (noch) nicht
// wählbar — Anprobieren und Kaufen folgen mit dem Freischalten (Schritt 2).
//
// Rein kosmetisch: Typ, Gewicht und Wertung des Rads bleiben unberührt (§11).

import { useEffect, useMemo, useRef, useState } from "react";
import * as api from "../api";
import Avatar3D from "./Avatar3D";
import { useAvatarLook } from "../hooks/useAvatarLook";
import { useT } from "../i18n";
import type { CosmeticItem } from "../types";

/** Reiter → Fächer (Reihenfolge = Anzeige). */
const GROUPS: { key: string; icon: string; slots: string[] }[] = [
  { key: "frame", icon: "🚲", slots: ["bike_paint", "bike_accent"] },
  { key: "cockpit", icon: "🎗️", slots: ["bike_tape", "bike_saddle"] },
  { key: "wheels", icon: "⭕", slots: ["bike_wheel", "bike_decal", "bike_tire", "bike_tirewall"] },
  { key: "brakes", icon: "🛑", slots: ["bike_brake"] },
];

type Status = "idle" | "saving" | "saved" | "error";

export default function BikeUmbau({ bikeId }: { bikeId: number }) {
  const t = useT();
  const [items, setItems] = useState<CosmeticItem[] | null>(null);
  const [look, setLook] = useState<Record<string, string> | null>(null);
  const [group, setGroup] = useState(GROUPS[0].key);
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState<string | null>(null);
  const saveTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    let alive = true;
    Promise.all([api.getCosmetics(), api.listBikes()])
      .then(([cosmetics, bikes]) => {
        if (!alive) return;
        setItems(cosmetics.items.filter((i) => i.slot.startsWith("bike_")));
        setLook(bikes.find((b) => b.id === bikeId)?.look ?? {});
      })
      .catch((e) => alive && setError(e instanceof Error ? e.message : String(e)));
    return () => {
      alive = false;
      window.clearTimeout(saveTimer.current);
    };
  }, [bikeId]);

  // 3D-Vorschau: ungespeicherter Look dieses Rads (nicht das Standard-Rad aus dem Stall)
  const avatarLook = useAvatarLook({ bikeLook: look, bikeItems: items ?? [] });

  const bySlot = useMemo(() => {
    const m: Record<string, CosmeticItem[]> = {};
    for (const i of items ?? []) (m[i.slot] ??= []).push(i);
    return m;
  }, [items]);

  function choose(slot: string, item: CosmeticItem) {
    if (!look || !item.owned || look[slot] === item.id) return;
    const next = { ...look, [slot]: item.id };
    setLook(next);
    setStatus("saving");
    window.clearTimeout(saveTimer.current);
    saveTimer.current = window.setTimeout(() => {
      api
        .setBikeLook(bikeId, next)
        .then(() => setStatus("saved"))
        .catch((e) => {
          setStatus("error");
          setError(e instanceof Error ? e.message : String(e));
        });
    }, 600);
  }

  if (error && !items) return <p className="error">{error}</p>;
  if (!items || !look) return <p>…</p>;

  const current = GROUPS.find((g) => g.key === group) ?? GROUPS[0];
  return (
    <section className="sq-umbau">
      <div className="sq-umbau-stage">
        <Avatar3D look={avatarLook} variant="workshop" />
      </div>

      <div className="sq-ced-tabs sq-umbau-tabs" role="tablist">
        {GROUPS.map((g) => (
          <button
            key={g.key}
            type="button"
            role="tab"
            aria-selected={g.key === group}
            className={`sq-ced-tab${g.key === group ? " on" : ""}`}
            onClick={() => setGroup(g.key)}
          >
            <span aria-hidden="true">{g.icon}</span>
            {t(`workshop.custom.group.${g.key}`)}
          </button>
        ))}
      </div>

      <div className="sq-ced-panel">
        {current.slots.map((slot) => {
          const options = bySlot[slot] ?? [];
          if (options.length === 0) return null;
          const chosen = options.find((o) => o.id === look[slot]);
          const colors = options.every((o) => o.hex || o.variant == null) && options.some((o) => o.hex);
          return (
            <div key={slot}>
              <h3 className="sq-ced-h">
                {t(`workshop.custom.slot.${slot}`)}
                {chosen && <span className="sq-umbau-chosen"> · {chosen.name}</span>}
              </h3>
              {colors ? (
                <div className="sq-ced-swatches">
                  {options.map((o) => (
                    <button
                      key={o.id}
                      type="button"
                      title={o.owned ? o.name : `${o.name} 🔒`}
                      aria-label={o.name}
                      aria-pressed={look[slot] === o.id}
                      disabled={!o.owned}
                      className={`sq-ced-swatch${look[slot] === o.id ? " on" : ""}${o.hex ? "" : " sq-umbau-swatch-follow"}`}
                      style={o.hex ? { background: o.hex } : undefined}
                      onClick={() => choose(slot, o)}
                    >
                      {o.hex ? null : "≈"}
                    </button>
                  ))}
                </div>
              ) : (
                <div className="sq-umbau-chips">
                  {options.map((o) => (
                    <button
                      key={o.id}
                      type="button"
                      aria-pressed={look[slot] === o.id}
                      disabled={!o.owned}
                      className={`sq-umbau-chip${look[slot] === o.id ? " on" : ""}`}
                      onClick={() => choose(slot, o)}
                    >
                      {o.name}
                      {!o.owned && " 🔒"}
                    </button>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>

      <p className={`sq-ced-msg${status === "saved" ? " ok" : status === "error" ? " error" : ""}`} role="status">
        {status === "saving"
          ? t("workshop.custom.saving")
          : status === "saved"
            ? t("workshop.custom.saved")
            : status === "error"
              ? error
              : t("workshop.custom.hint")}
      </p>
    </section>
  );
}
