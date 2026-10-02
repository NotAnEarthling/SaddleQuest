// Umkleide (/umkleide) — die GARDEROBE (§ docs/charakter.md, Schritt 3): echte
// Ausrüstung (Helm, Brille, Trikot, Hose, Schuhe), nie Identität. Hautton, Frisur
// + -farbe, Bart und Augenfarbe/-form gehören zum Character Creator (/charakter,
// character.py CharacterConfig) — die sind dort kostenlos und frei, eine zweite
// Quelle hier wäre genau die Dopplung, die wir vermeiden wollen.
//
// Man wählt je Slot aus den BESESSENEN Teilen (Farbe / An-Aus), mit Live-Vorschau
// derselben CharacterFigure, und speichert übers /me/appearance. Gesperrte Teile
// (kaufbar/erspielbar) erscheinen mit Schloss — das Freischalten/Kaufen kommt in
// Schritt 4. Bewusst vorerst deutsch (Werkzeug-Charakter); i18n folgt mit dem
// Design-Feinschliff.

import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import {
  BODY_PRESET_LABEL,
  BODY_PRESETS,
  loadBodyPreset,
  saveBodyPreset,
  type BodyPreset,
} from "../avatar3d";
import Avatar3D from "../components/Avatar3D";
import CharacterFigure from "../components/CharacterFigure";
import MirrorRing from "../components/MirrorRing";
import { showAvatar3D } from "../features";
import { useAvatarLook } from "../hooks/useAvatarLook";
import { useCurrentUser } from "../hooks/useAuth";
import { useDash } from "../hooks/useDash";
import type { Appearance, CosmeticItem, Cosmetics, SlotValue } from "../types";

interface SlotConf {
  key: string;
  label: string;
  nullable?: boolean; // darf „Aus" sein (item_id null)
  tint?: boolean; // hat eine Farbe
  colorOnly?: boolean; // nur Farbe, keine Teil-Auswahl (genau ein Teil)
}

const SLOTS: SlotConf[] = [
  { key: "figure_base", label: "Figur" },
  { key: "helmet", label: "Helm", nullable: true, tint: true },
  { key: "glasses", label: "Brille", nullable: true },
  { key: "top", label: "Oberteil", tint: true },
  { key: "bottom", label: "Unterteil", tint: true },
  { key: "shoes", label: "Schuhe", tint: true },
];

const DEFAULT_ITEM: Record<string, string> = {
  figure_base: "male",
  helmet: "helmet_aero",
  glasses: "glasses_sport",
  top: "top_jersey",
  bottom: "bottom_bibs",
  shoes: "shoes_cycling",
};
const DEFAULT_TINT: Record<string, string> = {
  helmet: "#efefef",
  top: "#f0f0f0",
  bottom: "#2b2b2b",
  shoes: "#1c1c1e",
};

export default function Umkleide() {
  const user = useCurrentUser();
  const { status } = useDash();
  const [cosmetics, setCosmetics] = useState<Cosmetics | null>(null);
  const [slots, setSlots] = useState<Record<string, SlotValue>>({});
  const [resolvedBase, setResolvedBase] = useState("male");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  // Körperbau gibt es (noch) nicht im Konto — nur lokal pro Gerät (avatar3d.ts).
  const [body, setBody] = useState<BodyPreset>(() => loadBodyPreset());
  const look3d = useAvatarLook({
    slots,
    resolvedBase: slots.figure_base?.item_id ?? resolvedBase,
    body,
  });

  useEffect(() => {
    Promise.all([api.getCosmetics(), api.getAppearance()])
      .then(([cos, app]) => {
        setCosmetics(cos);
        setResolvedBase(app.resolved_figure_base);
        // Slots explizit vorbelegen: gesetzte Wahl, sonst der Standard-Look.
        const next: Record<string, SlotValue> = {};
        for (const s of SLOTS) {
          const cur = app.slots?.[s.key];
          if (cur !== undefined) {
            next[s.key] = { item_id: cur.item_id ?? null, tint: cur.tint ?? null };
          } else if (s.key === "figure_base") {
            next[s.key] = { item_id: app.resolved_figure_base, tint: null };
          } else if (s.nullable && s.key === "beard") {
            next[s.key] = { item_id: null, tint: null }; // Bart standardmäßig aus
          } else {
            next[s.key] = { item_id: DEFAULT_ITEM[s.key] ?? null, tint: DEFAULT_TINT[s.key] ?? null };
          }
        }
        setSlots(next);
      })
      .catch((e) => setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }));
  }, []);

  const bySlot = useMemo(() => {
    const m: Record<string, CosmeticItem[]> = {};
    for (const it of cosmetics?.items ?? []) (m[it.slot] ??= []).push(it);
    return m;
  }, [cosmetics]);

  if (!status || !cosmetics) return <p>Lade…</p>;

  const activeBikes = (user.bikes ?? []).filter((b) => !b.archived);
  const activeBike = activeBikes.find((b) => b.is_default) ?? activeBikes[0] ?? null;
  const base = slots.figure_base?.item_id ?? resolvedBase;
  const preview: Appearance = { slots, resolved_figure_base: base };
  const levelProzent =
    status.xp_for_next_level > 0 ? (status.xp_into_level / status.xp_for_next_level) * 100 : 0;

  function setItem(slot: string, itemId: string | null) {
    setMsg(null);
    setSlots((s) => ({ ...s, [slot]: { item_id: itemId, tint: s[slot]?.tint ?? DEFAULT_TINT[slot] ?? null } }));
  }
  function setTint(slot: string, tint: string) {
    setMsg(null);
    setSlots((s) => ({ ...s, [slot]: { item_id: s[slot]?.item_id ?? DEFAULT_ITEM[slot] ?? null, tint } }));
  }

  async function save() {
    setBusy(true);
    setMsg(null);
    try {
      const saved = await api.setAppearance(slots);
      setResolvedBase(saved.resolved_figure_base);
      setMsg({ ok: true, text: "Gespeichert." });
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }

  // Ein Gold-Teil freischalten (Shop). Erspielbare (level-basierte) Teile lösen
  // sich von allein beim Aufsteigen — die kann man nicht kaufen (Stolz, §11).
  async function buy(item: CosmeticItem, slot: string) {
    if (!cosmetics) return;
    if (cosmetics.gold < item.price) {
      setMsg({ ok: false, text: `Zu wenig Gold — „${item.name}" kostet ${item.price}, du hast ${cosmetics.gold}.` });
      return;
    }
    if (!window.confirm(`„${item.name}" für ${item.price} Gold freischalten? (Du hast ${cosmetics.gold}.)`)) return;
    setBusy(true);
    setMsg(null);
    try {
      await api.buyCosmetic(item.id);
      setCosmetics(await api.getCosmetics()); // Besitz + Gold-Stand neu ziehen
      setItem(slot, item.id); // gleich anlegen
      setMsg({ ok: true, text: `„${item.name}" freigeschaltet.` });
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>👕 Umkleide</div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
          Gestalte deinen Charakter. Gold: <b>🪙 {cosmetics.gold}</b> · Level {cosmetics.level}
        </div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 4, fontSize: 13 }}>
          Hautton, Frisur, Bart und Augen stellst du im <Link to="/charakter">🧬 Character Creator</Link> ein.
        </div>
      </div>

      <div className="sq-umkleide">
        {/* Live-Vorschau im Level-Ring */}
        <div className="sq-umkleide-preview">
          <MirrorRing percent={levelProzent} level={status.level}>
            <CharacterFigure status={status} bike={activeBike} appearance={preview} />
          </MirrorRing>
          <button
            type="button"
            className="btn btn-primary"
            style={{ marginTop: 16 }}
            disabled={busy}
            onClick={() => void save()}
          >
            {busy ? "Speichere…" : "Speichern"}
          </button>
          {msg && (
            <p className={msg.ok ? "sq-ok" : "error"} style={{ marginTop: 8 }}>
              {msg.text}
            </p>
          )}
          {showAvatar3D && (
            <div className="sq-umkleide-3d">
              <Avatar3D look={look3d} />
              <small>3D · so stehst du auf der Karte (Farben der Kleidung folgen mit den Paletten)</small>
            </div>
          )}
        </div>

        {/* Slot-Auswahl */}
        <div className="sq-umkleide-controls">
          {showAvatar3D && (
            <section className="card sq-settings" style={{ gap: 10 }}>
              <h3 style={{ margin: 0 }}>Körperbau (3D)</h3>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {(Object.keys(BODY_PRESETS) as BodyPreset[]).map((preset) => (
                  <OptionChip
                    key={preset}
                    label={BODY_PRESET_LABEL[preset]}
                    active={body === preset}
                    onClick={() => {
                      setBody(preset);
                      saveBodyPreset(preset);
                    }}
                  />
                ))}
              </div>
              <small style={{ color: "var(--color-neutral-700)" }}>
                Wird vorerst nur auf diesem Gerät gemerkt.
              </small>
            </section>
          )}
          {SLOTS.map((conf) => {
            const current = slots[conf.key];
            const items = bySlot[conf.key] ?? [];
            const tintDisabled = conf.tint && !conf.colorOnly && current?.item_id === null;
            return (
              <section key={conf.key} className="card sq-settings" style={{ gap: 10 }}>
                <h3 style={{ margin: 0 }}>{conf.label}</h3>
                {!conf.colorOnly && (
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                    {conf.nullable && (
                      <OptionChip
                        label="Aus"
                        active={current?.item_id === null}
                        onClick={() => setItem(conf.key, null)}
                      />
                    )}
                    {items.map((it) => {
                      const goldLocked = !it.owned && it.locked_reason === "gold";
                      const levelLocked = !it.owned && it.locked_reason === "level";
                      return (
                        <OptionChip
                          key={it.id}
                          label={it.name}
                          active={current?.item_id === it.id}
                          disabled={levelLocked || busy}
                          lockLabel={
                            goldLocked
                              ? `🔓 ${it.price}`
                              : levelLocked
                                ? `🔒 Lvl ${it.unlock_level}`
                                : undefined
                          }
                          onClick={() => {
                            if (it.owned) setItem(conf.key, it.id);
                            else if (goldLocked) void buy(it, conf.key);
                          }}
                        />
                      );
                    })}
                  </div>
                )}
                {conf.tint && (
                  <label style={{ display: "flex", alignItems: "center", gap: 10, opacity: tintDisabled ? 0.4 : 1 }}>
                    <span style={{ fontSize: 13, color: "var(--color-neutral-700)" }}>Farbe</span>
                    <input
                      type="color"
                      value={current?.tint ?? DEFAULT_TINT[conf.key] ?? "#888888"}
                      disabled={tintDisabled}
                      onChange={(e) => setTint(conf.key, e.target.value)}
                      style={{ width: 44, height: 30, border: "none", background: "none", cursor: "pointer" }}
                    />
                  </label>
                )}
              </section>
            );
          })}
          <p className="reason" style={{ marginTop: 4 }}>
            <b>🔓 {"{Preis}"}</b> = für Gold freischalten (antippen) · <b>🔒 Lvl N</b> = löst sich beim
            Erreichen des Levels von selbst (erspielbar, nicht käuflich). Mehr im{" "}
            <Link to="/shop">🛒 Shop</Link> · zurück zum <Link to="/profil">Profil</Link>.
          </p>
        </div>
      </div>
    </>
  );
}

function OptionChip({
  label,
  active,
  disabled,
  lockLabel,
  onClick,
}: {
  label: string;
  active?: boolean;
  disabled?: boolean;
  lockLabel?: string;
  onClick?: () => void;
}) {
  return (
    <button
      type="button"
      className={`sq-nav-pill${active ? " active" : ""}`}
      disabled={disabled}
      onClick={onClick}
      style={{ cursor: disabled ? "not-allowed" : "pointer", opacity: disabled ? 0.5 : 1 }}
    >
      {label}
      {lockLabel ? ` · ${lockLabel}` : ""}
    </button>
  );
}
