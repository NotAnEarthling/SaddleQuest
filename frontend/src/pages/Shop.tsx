// Shop (/shop) — der Kosmetik-Laden (§ docs/charakter.md, Schritt 4).
//
// Browsen + freischalten an einem Ort: alle Teile nach Slot gruppiert, mit
// Besitz-/Sperr-Status. Kaufbare (Gold) schaltet man hier direkt frei;
// erspielbare (Level) lösen sich von selbst beim Aufsteigen. Angelegt/getragen
// wird in der Umkleide. Bewusst vorerst deutsch (Werkzeug-Charakter).

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import type { CosmeticItem, Cosmetics } from "../types";

const SLOT_LABEL: Record<string, string> = {
  helmet: "Helm",
  glasses: "Brille",
  lens: "Brillengläser",
  top: "Oberteil",
  bottom: "Unterteil",
  shoes: "Schuhe",
  beard: "Bart",
  hair: "Haare",
  bike_edition: "Rad · Ausgabe",
  bike_paint: "Rad · Rahmenlack",
  bike_accent: "Rad · Akzentfarbe",
  bike_tape: "Rad · Lenkerband",
  bike_hood: "Rad · Griffgummis",
  bike_decal: "Rad · Felgen-Grafik",
};
// Nur Slots mit etwas zum Freischalten (Gold/erspielbar) — freie Basis-Slots
// (Haut, Augen, Nase …) gehören in die Umkleide, nicht in den Shop.
const SLOT_ORDER = [
  "helmet", "glasses", "lens", "top", "bottom", "shoes", "beard", "hair",
  // Rad-Umbau: nur die besonderen Teile (die Gratis-Grundausstattung steht in der Werkstatt)
  "bike_edition", "bike_paint", "bike_accent", "bike_tape", "bike_hood", "bike_decal",
];

const RARITY_COLOR: Record<string, string> = {
  common: "var(--color-neutral-500)",
  rare: "#6d92a3",
  epic: "#8c6a9e",
};

export default function Shop() {
  const [cos, setCos] = useState<Cosmetics | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    api.getCosmetics().then(setCos).catch((e) => setMsg({ ok: false, text: String(e) }));
  }, []);

  if (!cos) return <p>Lade…</p>;

  async function buy(item: CosmeticItem) {
    if (!cos) return;
    if (cos.gold < item.price) {
      setMsg({ ok: false, text: `Zu wenig Gold — „${item.name}" kostet ${item.price}, du hast ${cos.gold}.` });
      return;
    }
    if (!window.confirm(`„${item.name}" für ${item.price} Gold freischalten? (Du hast ${cos.gold}.)`)) return;
    setBusyId(item.id);
    setMsg(null);
    try {
      await api.buyCosmetic(item.id);
      setCos(await api.getCosmetics());
      setMsg({
        ok: true,
        text: item.slot.startsWith("bike_")
          ? `„${item.name}" freigeschaltet — ans Rad kommt es in der Werkstatt unter „Umbau".`
          : `„${item.name}" freigeschaltet — anlegen kannst du es im Charakter-Editor.`,
      });
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusyId(null);
    }
  }

  const bySlot: Record<string, CosmeticItem[]> = {};
  for (const it of cos.items) {
    if (it.slot.startsWith("bike_") && it.source === "free") continue;
    (bySlot[it.slot] ??= []).push(it);
  }
  const slots = SLOT_ORDER.filter((s) => bySlot[s]?.length);

  return (
    <>
      <div className="sq-dash-head">
        <div>
          <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>🛒 Shop</div>
          <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
            Kosmetik freischalten. Angelegt wird im <Link to="/charakter">Charakter-Editor</Link>.
          </div>
        </div>
        <span
          style={{
            background: "var(--color-accent-2-100)",
            color: "var(--color-accent-2-800)",
            border: "1.5px solid var(--color-accent-2-300)",
            padding: "10px 20px",
            borderRadius: 999,
            fontFamily: "var(--font-heading)",
            fontSize: 20,
          }}
        >
          🪙 {cos.gold} Gold
        </span>
      </div>

      {msg && <p className={msg.ok ? "sq-ok" : "error"}>{msg.text}</p>}

      {slots.map((slot) => (
        <section key={slot} className="card sq-settings">
          <h3 style={{ margin: 0 }}>{SLOT_LABEL[slot] ?? slot}</h3>
          <div className="sq-shop-grid">
            {bySlot[slot].map((it) => (
              <div key={it.id} className="sq-shop-item">
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  {it.hex && (
                    <span
                      aria-hidden="true"
                      style={{ width: 18, height: 18, borderRadius: "50%", background: it.hex, border: "1px solid rgba(255,255,255,.3)", flex: "0 0 auto" }}
                    />
                  )}
                  <span style={{ fontWeight: 700 }}>{it.name}</span>
                  <span
                    style={{
                      fontSize: 11,
                      color: "#fff",
                      background: RARITY_COLOR[it.rarity] ?? "var(--color-neutral-500)",
                      borderRadius: 999,
                      padding: "1px 8px",
                    }}
                  >
                    {it.rarity}
                  </span>
                </div>
                <div style={{ marginTop: 8 }}>
                  {it.owned ? (
                    <span style={{ color: "var(--color-accent-700)", fontWeight: 600 }}>✓ Besitzt du</span>
                  ) : it.locked_reason === "gold" ? (
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={busyId === it.id}
                      onClick={() => void buy(it)}
                    >
                      🔓 Für {it.price} Gold
                    </button>
                  ) : (
                    <span style={{ color: "var(--color-neutral-600)" }}>🔒 {it.unlock_hint ?? `Ab Level ${it.unlock_level}`}</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      ))}

      <p className="reason">
        Gold verdienst du mit Quests, Kampagnen und der Pflege in der Werkstatt. Erspielbare Teile
        (🔒 Level, Abzeichen, Kampagne) lösen sich durch echtes Fahren von selbst und sind bewusst
        nicht käuflich.
      </p>
    </>
  );
}
