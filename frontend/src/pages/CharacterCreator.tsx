import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import {
  flatParams,
  randomizeCharacter,
  resetCharacter,
  setCharacterOption,
  validateCharacterConfig,
} from "../character";
import Avatar3D from "../components/Avatar3D";
import CharacterPreview from "../components/CharacterPreview";
import { showAvatar3D } from "../features";
import { useAvatarLook } from "../hooks/useAvatarLook";
import { REFERENCE_ASSET_URL, isReferenceDefault } from "../characterAssets";
import { V2_COMPOSITE_ENABLED } from "../characterAssetsV2";
import { buildCharacterRenderPlan } from "../characterRenderer";
import { decidePreviewMode, previewModeLabel } from "../characterPreviewMode";
import { useCharacterV2AssetStatus } from "../hooks/useCharacterV2AssetStatus";
import { useImageAvailable } from "../hooks/useImageAvailable";
import type { CharacterConfig, CharacterParam, CharacterRegistry } from "../types";

const CATEGORY_LABEL: Record<string, string> = {
  Character: "Charakter",
  Hair: "Haare",
  Eyes: "Augen",
  Nose: "Nase",
  Mouth: "Mund",
  Chin: "Kinn",
};

const DRAFT_STORAGE_KEY = "sq.character.draft.v2";

const CATEGORY_ICON: Record<string, string> = {
  Character: "◉",
  Hair: "✦",
  Eyes: "◌",
  Nose: "◇",
  Mouth: "—",
  Chin: "▽",
};

function optionLabel(param: CharacterParam, id: string): string {
  return param.options.find((o) => o.id === id)?.label ?? id;
}

export default function CharacterCreator() {
  const [registry, setRegistry] = useState<CharacterRegistry | null>(null);
  const [config, setConfig] = useState<CharacterConfig | null>(null);
  const [defaults, setDefaults] = useState<CharacterConfig>({});
  const [activeCat, setActiveCat] = useState("Character");
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [history, setHistory] = useState<CharacterConfig[]>([]);
  const [future, setFuture] = useState<CharacterConfig[]>([]);
  const initialLoad = useRef(true);

  useEffect(() => {
    let mounted = true;
    Promise.all([api.getCharacterRegistry(), api.getCharacter()])
      .then(([reg, state]) => {
        if (!mounted) return;
        setRegistry(reg);
        setDefaults(state.default);
        let next = state.config;
        try {
          const raw = localStorage.getItem(DRAFT_STORAGE_KEY);
          if (raw) {
            const draft = JSON.parse(raw) as CharacterConfig;
            const draftErrors = validateCharacterConfig(draft, reg);
            if (draftErrors.length === 0 && JSON.stringify(draft) !== JSON.stringify(state.config)) {
              next = draft;
              setDirty(true);
              setMsg({ ok: true, text: "Lokalen Entwurf wiederhergestellt." });
            }
          }
        } catch {
          localStorage.removeItem(DRAFT_STORAGE_KEY);
        }
        setConfig(next);
        initialLoad.current = false;
        if (!reg.some((c) => c.category === activeCat)) setActiveCat(reg[0]?.category ?? "Character");
      })
      .catch((e) => {
        if (mounted) setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
      });
    return () => {
      mounted = false;
    };
  }, []);


  useEffect(() => {
    if (!config || initialLoad.current) return;
    if (dirty) localStorage.setItem(DRAFT_STORAGE_KEY, JSON.stringify(config));
    else localStorage.removeItem(DRAFT_STORAGE_KEY);
  }, [config, dirty]);

  const params = useMemo(
    () => registry?.find((c) => c.category === activeCat)?.params ?? [],
    [registry, activeCat],
  );

  const totalParams = registry ? flatParams(registry).length : 0;
  const renderPlan = config ? buildCharacterRenderPlan(config) : null;
  const assetStatus = useCharacterV2AssetStatus(renderPlan);
  const fullBodyAvailable = useImageAvailable(REFERENCE_ASSET_URL);
  const errors = registry && config ? validateCharacterConfig(config, registry) : [];
  // 3D-Ansicht folgt dem UNGESPEICHERTEN Stand; Figur + Outfit kommen aus der Umkleide.
  const look3d = useAvatarLook({ config, registry });

  if (!registry || !config) {
    return <div className="sq-character-loading">Character Creator wird geladen…</div>;
  }

  // Vorschau-Modus zentral entscheiden (Source of Truth): Default+Full-Body →
  // Referenz; sonst v2 wenn alle Layer ready UND freigeschaltet; sonst prozedural.
  // Der graue v2-Composite ist bis zur Reife (Farben + Brauen/Nase/Mund) per Schalter
  // ausgeblendet — dann bleibt es hier bei der farbigen prozeduralen Vorschau.
  const v2Ready = V2_COMPOSITE_ENABLED && assetStatus.allReady && assetStatus.total > 0;
  const previewMode = decidePreviewMode({
    isDefault: isReferenceDefault(config),
    fullBodyAvailable,
    v2Ready,
  });

  function applyConfig(next: CharacterConfig) {
    if (!config || JSON.stringify(next) === JSON.stringify(config)) return;
    setHistory((items) => [...items.slice(-29), config]);
    setFuture([]);
    setConfig(next);
    setDirty(true);
    setMsg(null);
  }

  function choose(key: string, id: string) {
    // config/registry sind nach dem Guard oben gesetzt; TS verengt Closures nicht,
    // darum hier explizit — so landet auch nie null in der History.
    if (!config || !registry) return;
    applyConfig(setCharacterOption(config, registry, key, id));
  }

  function undo() {
    if (!config) return;
    const previous = history.at(-1);
    if (!previous) return;
    setFuture((items) => [config, ...items].slice(0, 30));
    setHistory((items) => items.slice(0, -1));
    setConfig(previous);
    setDirty(true);
    setMsg(null);
  }

  function redo() {
    if (!config) return;
    const next = future[0];
    if (!next) return;
    setHistory((items) => [...items.slice(-29), config]);
    setFuture((items) => items.slice(1));
    setConfig(next);
    setDirty(true);
    setMsg(null);
  }

  async function save() {
    if (!config) return;
    if (errors.length) {
      setMsg({ ok: false, text: `Konfiguration ungültig: ${errors.join(", ")}` });
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      const state = await api.setCharacter(config);
      setConfig(state.config);
      setDirty(false);
      setHistory([]);
      setFuture([]);
      localStorage.removeItem(DRAFT_STORAGE_KEY);
      setMsg({ ok: true, text: "Charakter gespeichert." });
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="sq-character-page">
      <header className="sq-character-header">
        <div>
          <div className="sq-character-kicker">SADDLEQUEST / CHARACTER CREATOR</div>
          <h1>Dein Fahrer. Deine Identität.</h1>
          <p>
            Alle {totalParams} Identitätsparameter sind kostenlos und bleiben unabhängig von Kleidung, Helm und Bike.
          </p>
        </div>
        <div className={`sq-character-state${dirty ? " dirty" : ""}`}>
          <span className="sq-character-state-dot" />
          {dirty ? "Ungespeicherte Änderungen" : "Gespeichert"}
        </div>
      </header>

      <div className="sq-character-shell">
        <aside className="sq-character-stage">
          <div className="sq-character-preview-card">
            <div className="sq-character-preview-grid" aria-hidden="true" />
            <div className="sq-character-preview-mark">SQ // IDENTITY</div>
            <CharacterPreview config={config} registry={registry} mode={previewMode} plan={renderPlan} />
            <div className="sq-character-preview-meta">
              <span>{config.base_face}</span>
              <span>{config.hairstyle}</span>
              <span>{config.eye_shape}</span>
            </div>
          </div>

          {showAvatar3D && (
            <div className="sq-character-preview-card sq-character-3d-card">
              <div className="sq-character-preview-mark">SQ // 3D · SO SIEHT MAN DICH AUF DER KARTE</div>
              <Avatar3D look={look3d} />
              <small className="sq-character-3d-hint">
                Ziehen zum Drehen. Frisur, Bart, Haar- und Hautfarbe kommen von hier, Figur und Outfit aus der{" "}
                <Link to="/umkleide">Umkleide</Link>.
              </small>
            </div>
          )}

          <div className="sq-character-render-status">
            <span>{previewModeLabel(previewMode)}</span>
            <strong>
              {totalParams}/17 Parameter aktiv
              {V2_COMPOSITE_ENABLED
                ? ` · v2-Layer ${assetStatus.pending ? "prüft…" : `${assetStatus.ready}/${assetStatus.total}`}`
                : ""}
            </strong>
            <small>
              {V2_COMPOSITE_ENABLED
                ? "Modus wird live gewählt: Full-Body-Referenz → v2-Compositor → prozedurale Vorschau."
                : "Vorschau: Full-Body-Referenz bei Default, sonst schnelle Live-Vorschau. Finale modulare Grafik folgt."}
            </small>
          </div>

          {V2_COMPOSITE_ENABLED &&
            !assetStatus.pending &&
            !assetStatus.allReady &&
            assetStatus.missing.length > 0 && (
              <details className="sq-character-asset-status">
                <summary>Fehlende v2 Raster-Assets ({assetStatus.missing.length})</summary>
                {assetStatus.missing.map((key) => <code key={key}>{key}</code>)}
              </details>
            )}

          <div className="sq-character-actions">
            <button type="button" className="btn btn-primary" disabled={busy || !dirty || errors.length > 0} onClick={() => void save()}>
              {busy ? "Speichere…" : "Änderungen speichern"}
            </button>
            <button type="button" className="sq-character-action" disabled={busy || history.length === 0} onClick={undo}>
              ← Rückgängig
            </button>
            <button type="button" className="sq-character-action" disabled={busy || future.length === 0} onClick={redo}>
              Wiederholen →
            </button>
            <button
              type="button"
              className="sq-character-action"
              disabled={busy}
              onClick={() => applyConfig(randomizeCharacter(registry))}
            >
              🎲 Zufällig
            </button>
            <button
              type="button"
              className="sq-character-action"
              disabled={busy}
              onClick={() => applyConfig(resetCharacter(defaults))}
            >
              ↺ Default
            </button>
          </div>

          {msg && <div className={`sq-character-message${msg.ok ? " ok" : " error"}`}>{msg.text}</div>}
          {errors.length > 0 && <div className="sq-character-message error">{errors.join(" · ")}</div>}

          {renderPlan && (
            <details className="sq-character-render-debug">
              <summary>Renderer-State</summary>
              <code>{renderPlan.headKey}</code>
              <code>{renderPlan.hairFrontKey}</code>
              <code>{renderPlan.eyesInkKey}</code>
              <code>{renderPlan.eyebrowsKey}</code>
              <code>{renderPlan.noseKey}</code>
              <code>{renderPlan.mouthKey}</code>
              <code>{renderPlan.facialHairKey ?? "facialHair: null (FH01)"}</code>
            </details>
          )}
        </aside>

        <main className="sq-character-editor">
          <nav className="sq-character-tabs" aria-label="Character Kategorien">
            {registry.map((c) => (
              <button
                key={c.category}
                type="button"
                className={c.category === activeCat ? "active" : ""}
                onClick={() => setActiveCat(c.category)}
              >
                <span aria-hidden="true">{CATEGORY_ICON[c.category] ?? "•"}</span>
                {CATEGORY_LABEL[c.category] ?? c.category}
                <small>{c.params.length}</small>
              </button>
            ))}
          </nav>

          <div className="sq-character-controls">
            <div className="sq-character-section-head">
              <div>
                <div className="sq-character-kicker">{CATEGORY_LABEL[activeCat] ?? activeCat}</div>
                <h2>{CATEGORY_LABEL[activeCat] ?? activeCat} anpassen</h2>
              </div>
              <span>{params.length} Parameter</span>
            </div>

            {params.map((p) => (
              <section key={p.key} className="sq-character-param">
                <div className="sq-character-param-head">
                  <div>
                    <h3>{p.label}</h3>
                    <div className="sq-character-selection-name">{optionLabel(p, config[p.key])}</div>
                  </div>
                  <code>{config[p.key]}</code>
                </div>

                {p.is_color ? (
                  <div className="sq-character-swatches" role="list" aria-label={p.label}>
                    {p.options.map((o) => {
                      const selected = config[p.key] === o.id;
                      return (
                        <button
                          key={o.id}
                          type="button"
                          role="listitem"
                          className={selected ? "selected" : ""}
                          title={`${o.label} (${o.id})`}
                          aria-label={`${p.label}: ${o.label}`}
                          aria-pressed={selected}
                          onClick={() => choose(p.key, o.id)}
                        >
                          <span className="sq-character-swatch" style={{ background: o.hex ?? "#888" }} />
                          <span>{o.id}</span>
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <div className="sq-character-options" role="list" aria-label={p.label}>
                    {p.options.map((o) => {
                      const selected = config[p.key] === o.id;
                      return (
                        <button
                          key={o.id}
                          type="button"
                          role="listitem"
                          className={selected ? "selected" : ""}
                          aria-pressed={selected}
                          onClick={() => choose(p.key, o.id)}
                        >
                          <strong>{o.id}</strong>
                          <span>{o.label}</span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </section>
            ))}
          </div>

          <footer className="sq-character-footer">
            <span>Augenbrauen- und Bartfarbe folgen automatisch der Haarfarbe.</span>
            <Link to="/umkleide">Kleidung & Ausrüstung →</Link>
          </footer>
        </main>
      </div>
    </div>
  );
}
