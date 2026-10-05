// Charakter-Editor (/charakter) — EIN mobiler Editor für Identität UND Ausrüstung
// (Entscheidung Nils, 05.10.2026; ersetzt Character Creator + Umkleide).
//
// Aufbau fürs Handy: oben steht die 3D-Figur fest (die Kamera fährt je Kategorie auf Kopf,
// Oberkörper, Beine oder Füße), darunter eine wischbare Kategorie-Leiste, Kacheln mit
// Vorschaubild (art/3d/thumbs.py) und feste Farbpaletten; unten fest Speichern, oben an der
// Figur Rückgängig/Zufall. Gezeigt wird nur, was man an der 3D-Figur sieht — die übrigen
// Identitäts-IDs (Gesichtsform, Nase …, character.py frozen) bleiben unverändert erhalten.
//
// Gespeichert wird in die bestehenden Quellen: Identität → /me/character, Figur + Outfit
// (+ Palettenfarbe als tint) → /me/appearance. Körperbau: vorerst nur lokal pro Gerät.

import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import {
  BODY_PRESET_LABEL,
  BODY_PRESETS,
  CLOTHING_PALETTE,
  DEFAULT_OUTFIT,
  EDITOR_TABS,
  LENS_LOOK,
  NULLABLE_OUTFIT,
  OUTFIT_SLOTS,
  loadBodyPreset,
  sameHex,
  saveBodyPreset,
  thumbs,
  type BodyPreset,
  type EditorTab,
  type Figure,
  type OutfitSlot,
} from "../avatar3d";
import { flatParams, randomizeCharacter, validateCharacterConfig } from "../character";
import Avatar3D from "../components/Avatar3D";
import { useAvatarLook } from "../hooks/useAvatarLook";
import type { CharacterConfig, CharacterParam, CharacterRegistry, CosmeticItem, Cosmetics, SlotValue } from "../types";

const TAB_ICON: Record<EditorTab["key"], string> = {
  body: "🧍",
  hair: "💇",
  beard: "🧔",
  top: "👕",
  bottom: "👖",
  shoes: "👟",
  helmet: "⛑️",
  glasses: "🕶️",
};

interface Snapshot {
  config: CharacterConfig;
  slots: Record<string, SlotValue>;
  body: BodyPreset;
}

interface Swatch {
  id: string;
  label: string;
  hex: string;
}

function initialSlots(app: { slots: Record<string, SlotValue>; resolved_figure_base: string }) {
  const next: Record<string, SlotValue> = {
    figure_base: { item_id: app.slots.figure_base?.item_id ?? app.resolved_figure_base, tint: null },
  };
  for (const s of OUTFIT_SLOTS) {
    const cur = app.slots[s];
    next[s] = cur !== undefined ? { item_id: cur.item_id ?? null, tint: cur.tint ?? null } : { item_id: DEFAULT_OUTFIT[s], tint: null };
  }
  // Glastönung: eigener Kosmetik-Slot, null = Originalglas des Brillenmodells
  next.lens = { item_id: app.slots.lens?.item_id ?? null, tint: null };
  return next;
}

function Swatches({ options, current, onPick, original }: {
  options: Swatch[];
  /** gewählte Options-ID oder Hex; null = Original */
  current: string | null;
  onPick: (id: string | null, hex: string | null) => void;
  original?: boolean;
}) {
  return (
    <div className="sq-ced-swatches" role="list">
      {original && (
        <button
          type="button"
          role="listitem"
          className={`sq-ced-swatch sq-ced-swatch-original${current === null ? " on" : ""}`}
          aria-label="Originalfarbe"
          aria-pressed={current === null}
          title="Original"
          onClick={() => onPick(null, null)}
        >
          ↺
        </button>
      )}
      {options.map((o) => {
        const on = current !== null && (current === o.id || sameHex(current, o.hex));
        return (
          <button
            key={o.id}
            type="button"
            role="listitem"
            className={`sq-ced-swatch${on ? " on" : ""}`}
            style={{ background: o.hex }}
            aria-label={o.label}
            aria-pressed={on}
            title={o.label}
            onClick={() => onPick(o.id, o.hex)}
          />
        );
      })}
    </div>
  );
}

function Tile({ img, swatch, label, on, onClick, lock, disabled }: {
  img?: string;
  /** statt Bild: CSS-Hintergrund (z. B. Glastönung) */
  swatch?: string;
  label: string;
  on: boolean;
  onClick: () => void;
  lock?: string;
  disabled?: boolean;
}) {
  return (
    <button type="button" className={`sq-ced-tile${on ? " on" : ""}`} aria-pressed={on} disabled={disabled} onClick={onClick}>
      {lock && <span className="sq-ced-lock">{lock}</span>}
      {img ? (
        <img src={img} alt="" loading="lazy" />
      ) : swatch ? (
        <span className="sq-ced-none" aria-hidden="true"><span className="sq-ced-lens" style={{ background: swatch }} /></span>
      ) : (
        <span className="sq-ced-none" aria-hidden="true">∅</span>
      )}
      <span className="sq-ced-tile-label">{label}</span>
    </button>
  );
}

export default function CharacterEditor() {
  const [registry, setRegistry] = useState<CharacterRegistry | null>(null);
  const [config, setConfig] = useState<CharacterConfig | null>(null);
  const [savedConfig, setSavedConfig] = useState<CharacterConfig | null>(null);
  const [cosmetics, setCosmetics] = useState<Cosmetics | null>(null);
  const [slots, setSlots] = useState<Record<string, SlotValue>>({});
  const [savedSlots, setSavedSlots] = useState<Record<string, SlotValue>>({});
  const [body, setBody] = useState<BodyPreset>(() => loadBodyPreset());
  const [tab, setTab] = useState<EditorTab["key"]>("body");
  const [history, setHistory] = useState<Snapshot[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    let alive = true;
    Promise.all([api.getCharacterRegistry(), api.getCharacter(), api.getCosmetics(), api.getAppearance()])
      .then(([reg, state, cos, app]) => {
        if (!alive) return;
        setRegistry(reg);
        setConfig(state.config);
        setSavedConfig(state.config);
        setCosmetics(cos);
        const s = initialSlots(app);
        setSlots(s);
        setSavedSlots(s);
      })
      .catch((e) => alive && setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }));
    return () => {
      alive = false;
    };
  }, []);

  const figure: Figure = slots.figure_base?.item_id === "female" ? "F" : "M";
  const look = useAvatarLook({ config, registry, slots, resolvedBase: slots.figure_base?.item_id ?? null, body });
  const params = useMemo(() => {
    const byKey: Record<string, CharacterParam> = {};
    for (const p of registry ? flatParams(registry) : []) byKey[p.key] = p;
    return byKey;
  }, [registry]);
  const itemsBySlot = useMemo(() => {
    const m: Record<string, CosmeticItem[]> = {};
    for (const it of cosmetics?.items ?? []) (m[it.slot] ??= []).push(it);
    return m;
  }, [cosmetics]);

  if (!registry || !config || !cosmetics) {
    return <div className="sq-ced-loading">{msg ? msg.text : "Charakter wird geladen…"}</div>;
  }

  const configDirty = JSON.stringify(config) !== JSON.stringify(savedConfig);
  const slotsDirty = JSON.stringify(slots) !== JSON.stringify(savedSlots);
  const dirty = configDirty || slotsDirty;
  const activeTab = EDITOR_TABS.find((t) => t.key === tab) ?? EDITOR_TABS[0];

  function remember() {
    if (!config) return;
    setHistory((h) => [...h.slice(-29), { config, slots, body }]);
    setMsg(null);
  }
  function setIdentity(key: string, id: string) {
    if (!config || config[key] === id) return;
    remember();
    setConfig({ ...config, [key]: id });
  }
  function setSlot(slot: string, patch: Partial<SlotValue>) {
    remember();
    setSlots((s) => ({ ...s, [slot]: { item_id: s[slot]?.item_id ?? null, tint: s[slot]?.tint ?? null, ...patch } }));
  }
  function chooseBody(preset: BodyPreset) {
    if (preset === body) return;
    remember();
    setBody(preset);
    saveBodyPreset(preset);
  }
  function undo() {
    const prev = history.at(-1);
    if (!prev) return;
    setHistory((h) => h.slice(0, -1));
    setConfig(prev.config);
    setSlots(prev.slots);
    setBody(prev.body);
    saveBodyPreset(prev.body);
  }
  function randomize() {
    if (!registry) return;
    remember();
    const pick = <T,>(xs: T[]) => xs[Math.floor(Math.random() * xs.length)];
    setConfig(randomizeCharacter(registry));
    const b = pick(Object.keys(BODY_PRESETS) as BodyPreset[]);
    setBody(b);
    saveBodyPreset(b);
    setSlots((s) => {
      const next = { ...s };
      for (const slot of OUTFIT_SLOTS) {
        const owned: (string | null)[] = (itemsBySlot[slot] ?? []).filter((it) => it.owned).map((it) => it.id);
        if (NULLABLE_OUTFIT.has(slot)) owned.push(null);
        if (owned.length) next[slot] = { item_id: pick(owned), tint: Math.random() < 0.5 ? null : pick(CLOTHING_PALETTE).hex };
      }
      const lenses: (string | null)[] = [null, ...(itemsBySlot.lens ?? []).filter((it) => it.owned).map((it) => it.id)];
      next.lens = { item_id: pick(lenses), tint: null };
      return next;
    });
  }

  async function buy(item: CosmeticItem, slot: string) {
    if (!cosmetics) return;
    if (cosmetics.gold < item.price) {
      setMsg({ ok: false, text: `Zu wenig Gold: „${item.name}“ kostet ${item.price}, du hast ${cosmetics.gold}.` });
      return;
    }
    if (!window.confirm(`„${item.name}“ für ${item.price} Gold freischalten?`)) return;
    setBusy(true);
    try {
      await api.buyCosmetic(item.id);
      setCosmetics(await api.getCosmetics());
      setSlot(slot, { item_id: item.id });
      setMsg({ ok: true, text: `„${item.name}“ freigeschaltet.` });
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    if (!config || !registry) return;
    const errors = validateCharacterConfig(config, registry);
    if (errors.length) {
      setMsg({ ok: false, text: `Ungültig: ${errors.join(", ")}` });
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      if (configDirty) {
        const state = await api.setCharacter(config);
        setConfig(state.config);
        setSavedConfig(state.config);
      }
      if (slotsDirty) {
        await api.setAppearance(slots);
        setSavedSlots(slots);
      }
      setHistory([]);
      setMsg({ ok: true, text: "Gespeichert" });
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }

  const paletteOf = (key: string): Swatch[] =>
    (params[key]?.options ?? []).map((o) => ({ id: o.id, label: o.label, hex: o.hex ?? "#888888" }));

  function outfitPanel(slot: OutfitSlot) {
    const cur = slots[slot];
    const items = itemsBySlot[slot] ?? [];
    return (
      <>
        <section>
          <h3 className="sq-ced-h">{activeTab.label}</h3>
          <div className="sq-ced-tiles">
            {NULLABLE_OUTFIT.has(slot) && (
              <Tile label="Ohne" on={cur?.item_id === null} onClick={() => setSlot(slot, { item_id: null })} />
            )}
            {items.map((it) => {
              const goldLocked = !it.owned && it.locked_reason === "gold";
              const levelLocked = !it.owned && it.locked_reason === "level";
              return (
                <Tile
                  key={it.id}
                  img={thumbs.item(it.id)}
                  label={it.name}
                  on={cur?.item_id === it.id}
                  disabled={levelLocked || busy}
                  lock={goldLocked ? `🪙 ${it.price}` : levelLocked ? `🔒 Lvl ${it.unlock_level}` : undefined}
                  onClick={() => {
                    if (it.owned) setSlot(slot, { item_id: it.id });
                    else if (goldLocked) void buy(it, slot);
                  }}
                />
              );
            })}
          </div>
        </section>
        {cur?.item_id !== null && (
          <section>
            <h3 className="sq-ced-h">{slot === "glasses" ? "Gestell" : "Farbe"}</h3>
            <Swatches options={CLOTHING_PALETTE} current={cur?.tint ?? null} original
                      onPick={(_id, hex) => setSlot(slot, { tint: hex })} />
          </section>
        )}
        {slot === "glasses" && cur?.item_id !== null && (
          <section>
            <h3 className="sq-ced-h">Gläser</h3>
            <div className="sq-ced-tiles">
              <Tile label="Original" on={!slots.lens?.item_id} onClick={() => setSlot("lens", { item_id: null })} />
              {(itemsBySlot.lens ?? []).map((it) => {
                const goldLocked = !it.owned && it.locked_reason === "gold";
                const levelLocked = !it.owned && it.locked_reason === "level";
                return (
                  <Tile
                    key={it.id}
                    swatch={LENS_LOOK[it.id]?.swatch ?? "#555"}
                    label={it.name}
                    on={slots.lens?.item_id === it.id}
                    disabled={levelLocked || busy}
                    lock={goldLocked ? `🪙 ${it.price}` : levelLocked ? `🔒 Lvl ${it.unlock_level}` : undefined}
                    onClick={() => {
                      if (it.owned) setSlot("lens", { item_id: it.id });
                      else if (goldLocked) void buy(it, "lens");
                    }}
                  />
                );
              })}
            </div>
          </section>
        )}
      </>
    );
  }

  function panel() {
    if (!config) return null;
    switch (tab) {
      case "body":
        return (
          <>
            <section>
              <h3 className="sq-ced-h">Figur</h3>
              <div className="sq-ced-tiles">
                {(itemsBySlot.figure_base ?? []).map((it) => (
                  <Tile
                    key={it.id}
                    img={thumbs.body("durchschnitt", it.id === "female" ? "F" : "M")}
                    label={it.name}
                    on={slots.figure_base?.item_id === it.id}
                    onClick={() => setSlot("figure_base", { item_id: it.id })}
                  />
                ))}
              </div>
            </section>
            <section>
              <h3 className="sq-ced-h">Körperbau</h3>
              <div className="sq-ced-tiles">
                {(Object.keys(BODY_PRESETS) as BodyPreset[]).map((p) => (
                  <Tile key={p} img={thumbs.body(p, figure)} label={BODY_PRESET_LABEL[p]} on={body === p} onClick={() => chooseBody(p)} />
                ))}
              </div>
              <p className="sq-ced-note">Der Körperbau wird vorerst nur auf diesem Gerät gemerkt.</p>
            </section>
            <section>
              <h3 className="sq-ced-h">Hautton</h3>
              <Swatches options={paletteOf("skin_tone")} current={config.skin_tone}
                        onPick={(id) => id && setIdentity("skin_tone", id)} />
            </section>
          </>
        );
      case "hair":
        return (
          <>
            <section>
              <h3 className="sq-ced-h">Frisur</h3>
              <div className="sq-ced-tiles">
                {(params.hairstyle?.options ?? []).map((o) => (
                  <Tile key={o.id} img={thumbs.hair(o.id, figure)} label={o.label} on={config.hairstyle === o.id}
                        onClick={() => setIdentity("hairstyle", o.id)} />
                ))}
              </div>
            </section>
            <section>
              <h3 className="sq-ced-h">Haarfarbe</h3>
              <Swatches options={paletteOf("hair_color")} current={config.hair_color}
                        onPick={(id) => id && setIdentity("hair_color", id)} />
            </section>
          </>
        );
      case "beard":
        return (
          <section>
            <h3 className="sq-ced-h">Bart</h3>
            <div className="sq-ced-tiles">
              {(params.facial_hair?.options ?? []).map((o) => (
                <Tile key={o.id} img={o.id === "FH01" ? undefined : thumbs.beard(o.id)}
                      label={o.id === "FH01" ? "Ohne" : o.label} on={config.facial_hair === o.id}
                      onClick={() => setIdentity("facial_hair", o.id)} />
              ))}
            </div>
            <p className="sq-ced-note">Die Bartfarbe folgt der Haarfarbe.</p>
          </section>
        );
      default:
        return outfitPanel(tab as OutfitSlot);
    }
  }

  return (
    <div className="sq-ced">
      <div className="sq-ced-stage">
        <Avatar3D look={look} focus={activeTab.focus} />
        <div className="sq-ced-hud">
          Level {cosmetics.level} · 🪙 {cosmetics.gold}
        </div>
        <div className="sq-ced-tools">
          <button type="button" className="sq-ced-tool" onClick={undo} disabled={history.length === 0}
                  aria-label="Rückgängig" title="Rückgängig">
            ↶
          </button>
          <button type="button" className="sq-ced-tool" onClick={randomize} aria-label="Zufällig" title="Zufällig">
            🎲
          </button>
        </div>
      </div>

      <nav className="sq-ced-tabs" aria-label="Kategorien">
        {EDITOR_TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            className={`sq-ced-tab${t.key === tab ? " on" : ""}`}
            aria-pressed={t.key === tab}
            onClick={() => setTab(t.key)}
          >
            <span aria-hidden="true">{TAB_ICON[t.key]}</span>
            {t.label}
          </button>
        ))}
      </nav>

      <div className="sq-ced-panel">{panel()}</div>

      <div className="sq-ced-bar">
        <span className={`sq-ced-msg${msg ? (msg.ok ? " ok" : " error") : ""}`} aria-live="polite">
          {msg ? msg.text : dirty ? "Nicht gespeichert" : <Link to="/shop">🛒 Shop</Link>}
        </span>
        <button type="button" className="btn btn-primary" disabled={busy || !dirty} onClick={() => void save()}>
          {busy ? "Speichere…" : dirty ? "Speichern" : "Gespeichert ✓"}
        </button>
      </div>
    </div>
  );
}
