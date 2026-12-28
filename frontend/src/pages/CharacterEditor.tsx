// Charakter-Editor (/charakter) — EIN mobiler Editor für Identität UND Ausrüstung
// (Entscheidung Nils, 05.10.2026; ersetzt Character Creator + Umkleide).
//
// Aufbau fürs Handy: oben steht die 3D-Figur fest (ohne Rad, locker stehend — das Rad wird
// künftig im Stall bearbeitet; die Kamera fährt je Kategorie auf Kopf, Oberkörper, Beine
// oder Füße), darunter Kategorien, Kacheln mit Vorschaubild (art/3d/thumbs.py) und feste
// Farbpaletten. Gezeigt wird nur, was man an der 3D-Figur sieht — die übrigen
// Identitäts-IDs (Gesichtsform, Nase …, character.py frozen) bleiben unverändert erhalten.
//
// Entscheidungen Nils 06.10.2026:
// - Beim ERSTEN Gestalten (Figur nie gespeichert, /me/character → created=false) führt ein
//   Assistent in 4 Schritten durch (Figur → Kopf → Outfit → Zubehör); danach öffnet der
//   Editor mit Reitern.
// - Gespeichert wird AUTOMATISCH (kurz nach jeder Änderung), Rückgängig bleibt.
// - Gesperrte Teile (Gold/Level) darf man anprobieren; gespeichert wird nur Freigeschaltetes
//   (avatar3d.savableSlots), die Anprobe-Leiste bietet Kaufen bzw. Ablegen an.
//
// Gespeichert wird in die bestehenden Quellen: Identität → /me/character, Figur + Outfit
// (+ Palettenfarbe als tint) → /me/appearance. Körperbau: vorerst nur lokal pro Gerät.

import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import * as api from "../api";
import {
  BODY_PRESET_LABEL,
  BODY_PRESETS,
  CLOTHING_PALETTE,
  DEFAULT_OUTFIT,
  EDITOR_STEPS,
  EDITOR_TABS,
  LENS_LOOK,
  NULLABLE_OUTFIT,
  OUTFIT_SLOTS,
  loadBodyPreset,
  sameHex,
  savableSlots,
  saveBodyPreset,
  thumbs,
  tryOnSlots,
  type BodyPreset,
  type EditorFocus,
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

const SAVE_DELAY_MS = 600; // so lange nach der letzten Änderung, dann wird gespeichert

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

type SaveState = "idle" | "saving" | "saved" | "error";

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

const tabOf = (key: EditorTab["key"]) => EDITOR_TABS.find((t) => t.key === key) ?? EDITOR_TABS[0];

function Swatches({ options, current, onPick, original, originalLabel = "Originalfarbe" }: {
  options: Swatch[];
  /** gewählte Options-ID oder Hex; null = Original */
  current: string | null;
  onPick: (id: string | null, hex: string | null) => void;
  original?: boolean;
  /** Bedeutung des ↺-Felds (Kleidung: Originalfarbe; Bart/Brauen: wie Haarfarbe) */
  originalLabel?: string;
}) {
  return (
    <div className="sq-ced-swatches" role="list">
      {original && (
        <button
          type="button"
          role="listitem"
          className={`sq-ced-swatch sq-ced-swatch-original${current === null ? " on" : ""}`}
          aria-label={originalLabel}
          aria-pressed={current === null}
          title={originalLabel}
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
    <button type="button" className={`sq-ced-tile${on ? " on" : ""}${lock ? " locked" : ""}`} aria-pressed={on}
            disabled={disabled} onClick={onClick}>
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

const lockLabel = (it: CosmeticItem) =>
  it.owned ? undefined : it.locked_reason === "gold" ? `🪙 ${it.price}` : it.locked_reason === "level" ? `🔒 Lvl ${it.unlock_level}` : "🔒";

export default function CharacterEditor() {
  const navigate = useNavigate();
  const [search] = useSearchParams();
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
  const [saveState, setSaveState] = useState<SaveState>("idle");
  // Assistent (erstes Gestalten) — Schritt, und worauf die Kamera nach dem letzten Tippen zeigt
  const [wizard, setWizard] = useState(false);
  const [step, setStep] = useState(0);
  const [focusPick, setFocusPick] = useState<EditorFocus | null>(null);
  const createdRef = useRef(true);

  useEffect(() => {
    let alive = true;
    Promise.all([api.getCharacterRegistry(), api.getCharacter(), api.getCosmetics(), api.getAppearance()])
      .then(([reg, state, cos, app]) => {
        if (!alive) return;
        setRegistry(reg);
        setConfig(state.config);
        setSavedConfig(state.config);
        createdRef.current = state.created !== false;
        setWizard(state.created === false || search.get("neu") === "1");
        setCosmetics(cos);
        const s = initialSlots(app);
        setSlots(s);
        setSavedSlots(s);
      })
      .catch((e) => alive && setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
  const itemsById = useMemo(() => new Map((cosmetics?.items ?? []).map((it) => [it.id, it])), [cosmetics]);
  // Unbekannte IDs (nicht im Katalog) blockieren das Speichern nicht
  const owned = useCallback((id: string) => itemsById.get(id)?.owned ?? true, [itemsById]);

  // ---- automatisch speichern ------------------------------------------------------------
  const toSave = useMemo(() => savableSlots(slots, savedSlots, owned), [slots, savedSlots, owned]);
  const configKey = JSON.stringify(config);
  const toSaveKey = JSON.stringify(toSave);
  const dirty = config !== null && (configKey !== JSON.stringify(savedConfig) || toSaveKey !== JSON.stringify(savedSlots));
  const latest = useRef({ config, toSave, savedConfig, savedSlots, registry, dirty });
  latest.current = { config, toSave, savedConfig, savedSlots, registry, dirty };
  const inflight = useRef<Promise<void> | null>(null);
  const pending = useRef(false);

  // Speichert den NEUESTEN Stand (über latest, nicht den Stand beim Rendern); kommt während
  // eines Speicherns eine Änderung, läuft danach sofort noch eine Runde.
  const persist = useCallback((): Promise<void> => {
    if (inflight.current) {
      pending.current = true;
      return inflight.current;
    }
    const run = (async () => {
      setSaveState("saving");
      try {
        do {
          pending.current = false;
          const cur = latest.current;
          if (!cur.config || !cur.registry) break;
          const errors = validateCharacterConfig(cur.config, cur.registry);
          if (errors.length) throw new Error(`Ungültig: ${errors.join(", ")}`);
          if (JSON.stringify(cur.config) !== JSON.stringify(cur.savedConfig)) {
            const sent = cur.config;
            await api.setCharacter(sent);
            createdRef.current = true;
            latest.current.savedConfig = sent;
            setSavedConfig(sent);
          }
          if (JSON.stringify(cur.toSave) !== JSON.stringify(cur.savedSlots)) {
            const sent = cur.toSave;
            await api.setAppearance(sent);
            latest.current.savedSlots = sent;
            setSavedSlots(sent);
          }
        } while (pending.current);
        setSaveState("saved");
      } catch (e) {
        setSaveState("error");
        setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
      }
    })().finally(() => {
      inflight.current = null;
    });
    inflight.current = run;
    return run;
  }, []);

  useEffect(() => {
    if (!dirty) return;
    const t = window.setTimeout(() => void persist(), SAVE_DELAY_MS);
    return () => window.clearTimeout(t);
  }, [dirty, configKey, toSaveKey, persist]);

  // Seite verlassen, bevor die Wartezeit um ist → trotzdem speichern
  useEffect(
    () => () => {
      if (latest.current.dirty) void persist();
    },
    [persist],
  );

  if (!registry || !config || !cosmetics) {
    return <div className="sq-ced-loading">{msg ? msg.text : "Charakter wird geladen…"}</div>;
  }

  const activeTab = tabOf(tab);
  const currentStep = EDITOR_STEPS[step];
  const focus: EditorFocus = focusPick ?? (wizard ? currentStep.focus : activeTab.focus);
  const tryOn = tryOnSlots(slots, owned);
  const tryItem = tryOn.length ? itemsById.get(slots[tryOn[0]].item_id as string) ?? null : null;

  function remember() {
    if (!config) return;
    setHistory((h) => [...h.slice(-29), { config, slots, body }]);
    setMsg(null);
  }
  // Im Assistenten zeigt die Kamera auf das, was man gerade antippt (Schuhe → Füße)
  function touch(key: EditorTab["key"]) {
    if (wizard) setFocusPick(tabOf(key).focus);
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
  function takeOff(slot: string) {
    remember();
    setSlots((s) => ({ ...s, [slot]: savedSlots[slot] ?? { item_id: null, tint: null } }));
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
        const ownedIds: (string | null)[] = (itemsBySlot[slot] ?? []).filter((it) => it.owned).map((it) => it.id);
        if (NULLABLE_OUTFIT.has(slot)) ownedIds.push(null);
        if (ownedIds.length) next[slot] = { item_id: pick(ownedIds), tint: Math.random() < 0.5 ? null : pick(CLOTHING_PALETTE).hex };
      }
      const lenses: (string | null)[] = [null, ...(itemsBySlot.lens ?? []).filter((it) => it.owned).map((it) => it.id)];
      next.lens = { item_id: pick(lenses), tint: null };
      return next;
    });
  }

  async function buy(item: CosmeticItem) {
    if (!cosmetics) return;
    if (cosmetics.gold < item.price) {
      setMsg({ ok: false, text: `Zu wenig Gold: „${item.name}“ kostet ${item.price}, du hast ${cosmetics.gold}.` });
      return;
    }
    if (!window.confirm(`„${item.name}“ für ${item.price} Gold freischalten?`)) return;
    setBusy(true);
    try {
      await api.buyCosmetic(item.id);
      setCosmetics(await api.getCosmetics()); // jetzt freigeschaltet → das Anprobierte wird gespeichert
      setMsg({ ok: true, text: `„${item.name}“ freigeschaltet.` });
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }

  function goStep(i: number) {
    setStep(Math.max(0, Math.min(EDITOR_STEPS.length - 1, i)));
    setFocusPick(null);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  async function finishWizard() {
    setBusy(true);
    try {
      await persist();
      // Nichts geändert? Trotzdem einmal speichern — sonst käme der Assistent beim nächsten
      // Öffnen wieder (created hängt am ersten Speichern).
      if (!createdRef.current && latest.current.config) {
        await api.setCharacter(latest.current.config);
        createdRef.current = true;
      }
      navigate("/map");
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }

  const paletteOf = (key: string): Swatch[] =>
    (params[key]?.options ?? []).filter((o) => o.hex).map((o) => ({ id: o.id, label: o.label, hex: o.hex as string }));

  /** Bart-/Brauenfarbe: ↺ = „wie Haarfarbe“ (die Option ohne eigenes Hex, …00). */
  function followColor(key: "facial_hair_color" | "eyebrow_color", tabKey: EditorTab["key"]) {
    if (!config) return null;
    const follow = (params[key]?.options ?? []).find((o) => !o.hex)?.id;
    if (!follow) return null; // ältere Registry ohne eigenen Regler
    const cur = config[key] ?? follow;
    return (
      <Swatches options={paletteOf(key)} current={cur === follow ? null : cur} original originalLabel="Wie Haarfarbe"
                onPick={(id) => { touch(tabKey); setIdentity(key, id ?? follow); }} />
    );
  }

  function outfitPanel(slot: OutfitSlot) {
    const cur = slots[slot];
    const items = itemsBySlot[slot] ?? [];
    return (
      <>
        <section>
          <h3 className="sq-ced-h">{tabOf(slot).label}</h3>
          <div className="sq-ced-tiles">
            {NULLABLE_OUTFIT.has(slot) && (
              <Tile label="Ohne" on={cur?.item_id === null} onClick={() => { touch(slot); setSlot(slot, { item_id: null }); }} />
            )}
            {items.map((it) => (
              <Tile
                key={it.id}
                img={thumbs.item(it.id)}
                label={it.name}
                on={cur?.item_id === it.id}
                disabled={busy}
                lock={lockLabel(it)}
                onClick={() => { touch(slot); setSlot(slot, { item_id: it.id }); }}
              />
            ))}
          </div>
        </section>
        {cur?.item_id !== null && (
          <section>
            <h3 className="sq-ced-h">{slot === "glasses" ? "Gestell" : `Farbe ${tabOf(slot).label}`}</h3>
            <Swatches options={CLOTHING_PALETTE} current={cur?.tint ?? null} original
                      onPick={(_id, hex) => { touch(slot); setSlot(slot, { tint: hex }); }} />
          </section>
        )}
        {slot === "glasses" && cur?.item_id !== null && (
          <section>
            <h3 className="sq-ced-h">Gläser</h3>
            <div className="sq-ced-tiles">
              <Tile label="Original" on={!slots.lens?.item_id} onClick={() => { touch("glasses"); setSlot("lens", { item_id: null }); }} />
              {(itemsBySlot.lens ?? []).map((it) => (
                <Tile
                  key={it.id}
                  swatch={LENS_LOOK[it.id]?.swatch ?? "#555"}
                  label={it.name}
                  on={slots.lens?.item_id === it.id}
                  disabled={busy}
                  lock={lockLabel(it)}
                  onClick={() => { touch("glasses"); setSlot("lens", { item_id: it.id }); }}
                />
              ))}
            </div>
          </section>
        )}
      </>
    );
  }

  function panelFor(key: EditorTab["key"]) {
    if (!config) return null;
    switch (key) {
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
                    onClick={() => { touch("body"); setSlot("figure_base", { item_id: it.id }); }}
                  />
                ))}
              </div>
            </section>
            <section>
              <h3 className="sq-ced-h">Körperbau</h3>
              <div className="sq-ced-tiles">
                {(Object.keys(BODY_PRESETS) as BodyPreset[]).map((p) => (
                  <Tile key={p} img={thumbs.body(p, figure)} label={BODY_PRESET_LABEL[p]} on={body === p}
                        onClick={() => { touch("body"); chooseBody(p); }} />
                ))}
              </div>
              <p className="sq-ced-note">Der Körperbau wird vorerst nur auf diesem Gerät gemerkt.</p>
            </section>
            <section>
              <h3 className="sq-ced-h">Hautton</h3>
              <Swatches options={paletteOf("skin_tone")} current={config.skin_tone}
                        onPick={(id) => { touch("body"); if (id) setIdentity("skin_tone", id); }} />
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
                        onClick={() => { touch("hair"); setIdentity("hairstyle", o.id); }} />
                ))}
              </div>
            </section>
            <section>
              <h3 className="sq-ced-h">Haarfarbe</h3>
              <Swatches options={paletteOf("hair_color")} current={config.hair_color}
                        onPick={(id) => { touch("hair"); if (id) setIdentity("hair_color", id); }} />
            </section>
            {params.eyebrow_color && (
              <section>
                <h3 className="sq-ced-h">Augenbrauen</h3>
                {followColor("eyebrow_color", "hair")}
              </section>
            )}
          </>
        );
      case "beard":
        return (
          <>
            <section>
              <h3 className="sq-ced-h">Bart</h3>
              <div className="sq-ced-tiles">
                {(params.facial_hair?.options ?? []).map((o) => (
                  <Tile key={o.id} img={o.id === "FH01" ? undefined : thumbs.beard(o.id)}
                        label={o.id === "FH01" ? "Ohne" : o.label} on={config.facial_hair === o.id}
                        onClick={() => { touch("beard"); setIdentity("facial_hair", o.id); }} />
                ))}
              </div>
            </section>
            {config.facial_hair !== "FH01" && params.facial_hair_color && (
              <section>
                <h3 className="sq-ced-h">Bartfarbe</h3>
                {followColor("facial_hair_color", "beard")}
              </section>
            )}
          </>
        );
      default:
        return outfitPanel(key as OutfitSlot);
    }
  }

  const lastStep = step === EDITOR_STEPS.length - 1;
  const status = msg
    ? msg.text
    : saveState === "saving" || (dirty && saveState !== "error")
      ? "Speichert…"
      : saveState === "saved"
        ? "✓ Gespeichert"
        : "Änderungen werden automatisch gespeichert";

  return (
    <div className={`sq-ced${wizard ? " sq-ced-wizard" : ""}`}>
      <div className="sq-ced-stage">
        <Avatar3D look={look} focus={focus} />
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

      {wizard ? (
        <div className="sq-ced-steps">
          <div className="sq-ced-steps-head">
            <span>
              Schritt {step + 1} von {EDITOR_STEPS.length} · <b>{currentStep.label}</b>
            </span>
            <button type="button" className="sq-ced-skip" disabled={busy} onClick={() => void finishWizard()}>
              Überspringen
            </button>
          </div>
          <ol className="sq-ced-dots" aria-label="Schritte">
            {EDITOR_STEPS.map((s, i) => (
              <li key={s.key}>
                <button type="button" className={i === step ? "on" : i < step ? "done" : ""}
                        aria-current={i === step ? "step" : undefined} onClick={() => goStep(i)}>
                  {s.label}
                </button>
              </li>
            ))}
          </ol>
        </div>
      ) : (
        <nav className="sq-ced-tabs" aria-label="Kategorien">
          {EDITOR_TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              className={`sq-ced-tab${t.key === tab ? " on" : ""}`}
              aria-pressed={t.key === tab}
              onClick={() => {
                setTab(t.key);
                setFocusPick(null);
              }}
            >
              <span aria-hidden="true">{TAB_ICON[t.key]}</span>
              {t.label}
            </button>
          ))}
        </nav>
      )}

      {tryItem && (
        <div className="sq-ced-tryon" role="status">
          <span className="sq-ced-tryon-text">
            Anprobe: <b>{tryItem.name}</b> — wird nicht gespeichert
            {tryOn.length > 1 ? ` (+${tryOn.length - 1} weitere)` : ""}
          </span>
          {tryItem.locked_reason === "gold" ? (
            <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={() => void buy(tryItem)}>
              🪙 {tryItem.price} kaufen
            </button>
          ) : (
            <span className="sq-ced-tryon-lvl">🔒 ab Level {tryItem.unlock_level}</span>
          )}
          <button type="button" className="btn btn-sm" onClick={() => takeOff(tryOn[0])}>
            Ablegen
          </button>
        </div>
      )}

      <div className="sq-ced-panel">
        {wizard ? currentStep.tabs.map((k) => <Fragment key={k}>{panelFor(k)}</Fragment>) : panelFor(tab)}
      </div>

      <div className="sq-ced-bar">
        <span className={`sq-ced-msg${msg ? (msg.ok ? " ok" : " error") : saveState === "saved" && !dirty ? " ok" : ""}`}
              aria-live="polite">
          {status}
          {saveState === "error" && (
            <button type="button" className="sq-ced-retry" onClick={() => { setMsg(null); void persist(); }}>
              Erneut versuchen
            </button>
          )}
        </span>
        {wizard ? (
          <div className="sq-ced-nav">
            <button type="button" className="btn" disabled={step === 0 || busy} onClick={() => goStep(step - 1)}>
              Zurück
            </button>
            {lastStep ? (
              <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void finishWizard()}>
                Fertig
              </button>
            ) : (
              <button type="button" className="btn btn-primary" onClick={() => goStep(step + 1)}>
                Weiter
              </button>
            )}
          </div>
        ) : (
          <Link to="/shop" className="sq-ced-shop">🛒 Shop</Link>
        )}
      </div>
    </div>
  );
}
