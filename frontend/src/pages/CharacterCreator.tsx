// Charakter-Creator (/charakter) — der eingefrorene Identitäts-Editor (Creator
// 2D v1.0). KOSTENLOS (Identität ist Ausdruck, nie Vorteil, §11), getrennt von
// der Gold-Garderobe (/umkleide, /shop).
//
// Eine Source of Truth (`config`); die UI wird komplett aus der Server-Registry
// erzeugt (keine doppelte ID-Pflege). Vorschau über den austauschbaren
// CharacterPreview-Adapter. Bewusst vorerst deutsch (Werkzeug); i18n folgt.

import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import {
  randomizeCharacter,
  resetCharacter,
  setCharacterOption,
} from "../character";
import CharacterPreview from "../components/CharacterPreview";
import type { CharacterConfig, CharacterRegistry } from "../types";

export default function CharacterCreator() {
  const [registry, setRegistry] = useState<CharacterRegistry | null>(null);
  const [config, setConfig] = useState<CharacterConfig | null>(null);
  const [defaults, setDefaults] = useState<CharacterConfig>({});
  const [activeCat, setActiveCat] = useState("Character");
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    Promise.all([api.getCharacterRegistry(), api.getCharacter()])
      .then(([reg, state]) => {
        setRegistry(reg);
        setConfig(state.config);
        setDefaults(state.default);
      })
      .catch((e) => setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) }));
  }, []);

  const params = useMemo(
    () => registry?.find((c) => c.category === activeCat)?.params ?? [],
    [registry, activeCat],
  );

  if (!registry || !config) return <p>Lade…</p>;

  function choose(key: string, id: string) {
    if (!registry || !config) return;
    setMsg(null);
    setDirty(true);
    setConfig(setCharacterOption(config, registry, key, id));
  }

  async function save() {
    if (!config) return;
    setBusy(true);
    setMsg(null);
    try {
      const state = await api.setCharacter(config);
      setConfig(state.config);
      setDirty(false);
      setMsg({ ok: true, text: "Gespeichert." });
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : String(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>🧑 Charakter</div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
          Erstelle deinen Fahrer — <b>kostenlos</b>. Klamotten, Helm & Brille gibt&apos;s im{" "}
          <Link to="/umkleide">👕 Kleiderschrank</Link>.
        </div>
      </div>

      <div className="sq-umkleide">
        {/* Live-Vorschau + Aktionen */}
        <div className="sq-umkleide-preview">
          {/* Ganzkörper-Referenz (Character + Bike davor): voll sichtbar, nie
              beschnitten. Responsives Portrait; object-fit: contain im Preview
              hält jedes Seitenverhältnis ohne Verzerrung. */}
          <div
            className="card"
            style={{
              width: "100%",
              maxWidth: 340,
              aspectRatio: "3 / 4",
              display: "grid",
              placeItems: "center",
              padding: 8,
            }}
          >
            <CharacterPreview config={config} registry={registry} />
          </div>
          <div style={{ display: "flex", gap: 8, marginTop: 14, flexWrap: "wrap", justifyContent: "center" }}>
            <button type="button" className="btn btn-primary" disabled={busy || !dirty} onClick={() => void save()}>
              {busy ? "Speichere…" : "Speichern"}
            </button>
            <button
              type="button"
              className="sq-nav-pill"
              disabled={busy}
              onClick={() => {
                setConfig(randomizeCharacter(registry));
                setDirty(true);
                setMsg(null);
              }}
            >
              🎲 Zufällig
            </button>
            <button
              type="button"
              className="sq-nav-pill"
              disabled={busy}
              onClick={() => {
                setConfig(resetCharacter(defaults));
                setDirty(true);
                setMsg(null);
              }}
            >
              ↺ Zurücksetzen
            </button>
          </div>
          {msg && (
            <p className={msg.ok ? "sq-ok" : "error"} style={{ marginTop: 8 }}>
              {msg.text}
            </p>
          )}
        </div>

        {/* Kategorie-Reiter + Parameter der aktiven Kategorie */}
        <div className="sq-umkleide-controls">
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 4 }}>
            {registry.map((c) => (
              <button
                key={c.category}
                type="button"
                className={`sq-nav-pill${c.category === activeCat ? " active" : ""}`}
                onClick={() => setActiveCat(c.category)}
              >
                {CATEGORY_LABEL[c.category] ?? c.category}
              </button>
            ))}
          </div>

          {params.map((p) => (
            <section key={p.key} className="card sq-settings" style={{ gap: 10 }}>
              <h3 style={{ margin: 0 }}>{p.label}</h3>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {p.options.map((o) =>
                  p.is_color ? (
                    <button
                      key={o.id}
                      type="button"
                      title={o.label}
                      aria-label={o.label}
                      onClick={() => choose(p.key, o.id)}
                      style={{
                        width: 30,
                        height: 30,
                        borderRadius: "50%",
                        background: o.hex ?? "#888",
                        cursor: "pointer",
                        border: config[p.key] === o.id ? "3px solid var(--color-accent)" : "2px solid rgba(0,0,0,0.2)",
                      }}
                    />
                  ) : (
                    <button
                      key={o.id}
                      type="button"
                      className={`sq-nav-pill${config[p.key] === o.id ? " active" : ""}`}
                      onClick={() => choose(p.key, o.id)}
                    >
                      {o.label}
                    </button>
                  ),
                )}
              </div>
            </section>
          ))}

          <p className="reason" style={{ marginTop: 4 }}>
            Augenbrauen- und Bartfarbe folgen automatisch der Haarfarbe. Zurück zum{" "}
            <Link to="/profil">Profil</Link>.
          </p>
        </div>
      </div>
    </>
  );
}

const CATEGORY_LABEL: Record<string, string> = {
  Character: "Charakter",
  Hair: "Haare",
  Eyes: "Augen",
  Nose: "Nase",
  Mouth: "Mund",
  Chin: "Kinn",
};
