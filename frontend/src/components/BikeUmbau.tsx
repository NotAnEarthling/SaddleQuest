// Rad-Umbau (Werkstatt-Reiter „Umbau“, Plan 28.12.2026): Ausgabe, Lack, Akzent, Lenkerband,
// Griffgummis, Sattel, Laufräder, Reifen und Bremsen des 3D-Rads wählen. Das Rad oben ändert
// sich sofort; die Figur fährt es danach so über Karte, Spiegel und Widget.
//
// Gespeichert wird PRO RAD (Bike.look) und automatisch kurz nach jeder Änderung — wie im
// Charakter-Editor. Die Teile kommen aus dem Kosmetik-Katalog (/me/cosmetics, Fächer bike_*);
// Name, Farbe, Variante und Freischalt-Regel stehen nur dort.
//
// Schritt 2: Gesperrte Teile (Level, Abzeichen, Kampagne, Gold) darf man anprobieren. Solange
// etwas Gesperrtes am Rad hängt, wird nicht gespeichert; die Leiste unten sagt, wie man es
// bekommt, bietet Kaufen (Gold) oder Zurücksetzen auf den gespeicherten Stand an.
//
// Rein kosmetisch: Typ, Gewicht und Wertung des Rads bleiben unberührt (§11).

import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import Avatar3D from "./Avatar3D";
import { useAvatarLook } from "../hooks/useAvatarLook";
import { useAuth } from "../hooks/useAuth";
import { useT } from "../i18n";
import type { EditorFocus } from "../avatar3d";
import type { CosmeticItem } from "../types";

/** Reiter → Fächer (Reihenfolge = Anzeige) und worauf die Kamera fährt. */
const GROUPS: { key: string; icon: string; slots: string[]; focus: EditorFocus }[] = [
  { key: "frame", icon: "🚲", slots: ["bike_edition", "bike_paint", "bike_accent"], focus: "bike" },
  { key: "cockpit", icon: "🎗️", slots: ["bike_tape", "bike_hood", "bike_saddle"], focus: "bike_cockpit" },
  { key: "wheels", icon: "⭕", slots: ["bike_wheel", "bike_decal", "bike_tire", "bike_tirewall"], focus: "bike_wheel" },
  { key: "brakes", icon: "🛑", slots: ["bike_brake"], focus: "bike_brake" },
];
/** Fächer, die die Neon-Edition selbst festlegt (avatar3d.ts NEON_FIXED). */
const NEON_FIXED = new Set(["bike_paint", "bike_decal", "bike_tirewall"]);

type Status = "idle" | "saving" | "saved" | "error";

/** Kurzes Schild an einer gesperrten Kachel: Preis oder Schloss. */
function lockTag(o: CosmeticItem): string {
  return o.locked_reason === "gold" ? `🪙 ${o.price}` : "🔒";
}

export default function BikeUmbau({ bikeId, initialGroup }: { bikeId: number; initialGroup?: string }) {
  const t = useT();
  const { reload } = useAuth();
  const [items, setItems] = useState<CosmeticItem[] | null>(null);
  const [gold, setGold] = useState(0);
  const [look, setLook] = useState<Record<string, string> | null>(null);
  const [saved, setSaved] = useState<Record<string, string> | null>(null);
  const [group, setGroup] = useState(GROUPS.some((g) => g.key === initialGroup) ? initialGroup! : GROUPS[0].key);
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState<string | null>(null);
  const [buying, setBuying] = useState(false);
  const saveTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    let alive = true;
    Promise.all([api.getCosmetics(), api.listBikes()])
      .then(([cosmetics, bikes]) => {
        if (!alive) return;
        setItems(cosmetics.items.filter((i) => i.slot.startsWith("bike_")));
        setGold(cosmetics.gold);
        const own = bikes.find((b) => b.id === bikeId)?.look ?? {};
        setLook(own);
        setSaved(own);
      })
      .catch((e) => alive && setError(e instanceof Error ? e.message : String(e)));
    return () => {
      alive = false;
      window.clearTimeout(saveTimer.current);
    };
  }, [bikeId]);

  // 3D-Vorschau: ungespeicherter Look dieses Rads (nicht das Standard-Rad aus dem Stall)
  const avatarLook = useAvatarLook({ bikeLook: look, bikeItems: items ?? [] });

  const byId = useMemo(() => new Map((items ?? []).map((i) => [i.id, i])), [items]);
  const bySlot = useMemo(() => {
    const m: Record<string, CosmeticItem[]> = {};
    for (const i of items ?? []) (m[i.slot] ??= []).push(i);
    return m;
  }, [items]);

  // Angeprobte, noch gesperrte Teile am Rad (blockieren das Speichern)
  const locked = useMemo(
    () => Object.values(look ?? {}).map((id) => byId.get(id)).filter((i): i is CosmeticItem => !!i && !i.owned),
    [look, byId],
  );

  function save(next: Record<string, string>) {
    setStatus("saving");
    window.clearTimeout(saveTimer.current);
    saveTimer.current = window.setTimeout(() => {
      api
        .setBikeLook(bikeId, next)
        .then((bike) => {
          setSaved(bike.look);
          setStatus("saved");
        })
        .catch((e) => {
          setStatus("error");
          setError(e instanceof Error ? e.message : String(e));
        });
    }, 600);
  }

  function choose(slot: string, item: CosmeticItem) {
    if (!look || look[slot] === item.id) return;
    const next = { ...look, [slot]: item.id };
    setLook(next);
    const allOwned = Object.values(next).every((id) => byId.get(id)?.owned ?? true);
    if (allOwned) save(next);
    else {
      window.clearTimeout(saveTimer.current);
      setStatus("idle");
    }
  }

  async function buy(item: CosmeticItem) {
    if (!look) return;
    setBuying(true);
    setError(null);
    try {
      const res = await api.buyCosmetic(item.id);
      setGold(res.gold);
      const nextItems = (items ?? []).map((i) => (i.id === item.id ? { ...i, owned: true, locked_reason: null } : i));
      setItems(nextItems);
      void reload(); // Gold-Stand in der Kopfzeile
      const owned = new Map(nextItems.map((i) => [i.id, i.owned]));
      if (Object.values(look).every((id) => owned.get(id) ?? true)) save(look);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBuying(false);
    }
  }

  function revert() {
    if (!saved) return;
    setLook(saved);
    setStatus("idle");
    setError(null);
  }

  if (error && !items) return <p className="error">{error}</p>;
  if (!items || !look) return <p>…</p>;

  const current = GROUPS.find((g) => g.key === group) ?? GROUPS[0];
  const neon = byId.get(look.bike_edition)?.variant === "neon";
  const tryItem = locked[0];
  return (
    <section className="sq-umbau">
      <div className="sq-umbau-stage">
        <Avatar3D look={avatarLook} variant="workshop" focus={current.focus} />
        <span className="sq-umbau-gold" title={t("workshop.custom.goldTitle")}>
          🪙 {gold}
        </span>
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
          const chosen = byId.get(look[slot]);
          const fixed = neon && NEON_FIXED.has(slot);
          const colors = options.every((o) => o.variant == null) && options.some((o) => o.hex);
          return (
            <div key={slot} className={fixed ? "sq-umbau-fixed" : undefined}>
              <h3 className="sq-ced-h">
                {t(`workshop.custom.slot.${slot}`)}
                {chosen && <span className="sq-umbau-chosen"> · {chosen.name}</span>}
              </h3>
              {fixed && <p className="sq-ced-note">{t("workshop.custom.neonFixed")}</p>}
              {colors ? (
                <div className="sq-ced-swatches">
                  {options.map((o) => (
                    <button
                      key={o.id}
                      type="button"
                      title={o.owned ? o.name : `${o.name} · ${o.unlock_hint ?? `${o.price} Gold`}`}
                      aria-label={o.owned ? o.name : `${o.name} (${t("workshop.custom.locked")})`}
                      aria-pressed={look[slot] === o.id}
                      disabled={fixed}
                      className={`sq-ced-swatch sq-umbau-swatch${look[slot] === o.id ? " on" : ""}${o.hex ? "" : " sq-umbau-swatch-follow"}${o.finish ? ` sq-umbau-${o.finish}` : ""}${o.owned ? "" : " locked"}`}
                      style={o.hex ? { background: o.hex, color: o.hex } : undefined}
                      onClick={() => choose(slot, o)}
                    >
                      {o.hex ? null : "≈"}
                      {!o.owned && <span className="sq-umbau-swatch-lock">{lockTag(o)}</span>}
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
                      disabled={fixed}
                      className={`sq-umbau-chip${look[slot] === o.id ? " on" : ""}${o.owned ? "" : " locked"}`}
                      onClick={() => choose(slot, o)}
                    >
                      {o.name}
                      {!o.owned && <span className="sq-umbau-chip-lock"> {lockTag(o)}</span>}
                    </button>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {tryItem ? (
        <div className="sq-ced-bar sq-umbau-bar" role="status">
          <span className="sq-ced-msg">
            <strong>{tryItem.name}</strong>
            <br />
            {tryItem.locked_reason === "gold"
              ? gold >= tryItem.price
                ? t("workshop.custom.buyHint", { price: tryItem.price })
                : t("workshop.custom.notEnoughGold", { price: tryItem.price, missing: tryItem.price - gold })
              : `🔒 ${tryItem.unlock_hint ?? ""}`}
            {error && <span className="error"> · {error}</span>}
          </span>
          {tryItem.locked_reason === "gold" && (
            <button type="button" className="btn" disabled={buying || gold < tryItem.price} onClick={() => void buy(tryItem)}>
              🪙 {tryItem.price}
            </button>
          )}
          <button type="button" className="btn btn-secondary" onClick={revert}>
            {t("workshop.custom.revert")}
          </button>
        </div>
      ) : (
        <p className={`sq-ced-msg${status === "saved" ? " ok" : status === "error" ? " error" : ""}`} role="status">
          {status === "saving"
            ? t("workshop.custom.saving")
            : status === "saved"
              ? t("workshop.custom.saved")
              : status === "error"
                ? error
                : t("workshop.custom.hint")}
        </p>
      )}
      <p className="reason">
        <Link to="/shop">{t("workshop.custom.shopLink")}</Link>
      </p>
    </section>
  );
}
