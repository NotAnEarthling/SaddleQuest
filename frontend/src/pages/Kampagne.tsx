// Kampagnen-Seite (/kampagne, §10 Typ 3) — der mehrwöchige Story-Bogen.
//
// Höchstens EINE Kampagne ist aktiv. Sie gibt den Tages-Quests ein Warum, setzt
// für ihre Dauer den Fokus und liefert die Wochenziele. Diese Seite zeigt den
// Bogen als Kartenpfad mit Etappen, das aktuelle Kapitel samt nachprüfbarem
// Fortschritt (§3), den Katalog zum Starten/Wechseln (mit Warnung, dass ein
// Wechsel den Fortschritt verwirft) und die Chronik der bestandenen Kampagnen.

import { useEffect, useState } from "react";
import * as api from "../api";
import { useDash } from "../hooks/useDash";
import type { ActiveCampaign, CampaignsOverview } from "../types";

const FOCUS_LABEL: Record<string, string> = {
  climber: "Climbing",
  rouleur: "Ausdauer",
  sprinter: "Sprint",
};

const KIND_ICON: Record<string, string> = {
  build: "🌱",
  specific: "⚔️",
  recovery: "🏕️",
  finale: "👑",
};

export default function Kampagne() {
  const { refresh } = useDash();
  const [ov, setOv] = useState<CampaignsOverview | null>(null);
  const [busy, setBusy] = useState(false);
  const [fehler, setFehler] = useState<string | null>(null);

  useEffect(() => {
    api.getCampaigns().then(setOv).catch((e) => setFehler(String(e)));
  }, []);

  async function run(action: () => Promise<CampaignsOverview>) {
    setBusy(true);
    setFehler(null);
    try {
      setOv(await action());
      await refresh(); // Fokus/Wochenziele können sich verschoben haben → Spiegel/Quests neu
    } catch (e) {
      setFehler(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  function start(id: string) {
    const active = ov?.active;
    if (active && active.campaign_id !== id) {
      const ok = window.confirm(
        `Du hast „${active.title}" noch nicht abgeschlossen. Beim Wechsel geht dein ` +
          `Fortschritt in dieser Kampagne verloren. Trotzdem wechseln?`,
      );
      if (!ok) return;
    }
    void run(() => api.startCampaign(id));
  }

  function abandon() {
    if (!window.confirm("Kampagne abbrechen? Dein Fortschritt verfällt.")) return;
    void run(() => api.abandonCampaign());
  }

  if (fehler) return <p className="error">{fehler}</p>;
  if (!ov) return <p>Lade Kampagne…</p>;

  return (
    <>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>Kampagne</div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
          Ein mehrwöchiger Bogen, der deinen Quests ein Ziel gibt — echtes Training als Geschichte.
        </div>
      </div>

      {ov.active ? (
        <AktiveKampagne active={ov.active} busy={busy} onAbandon={abandon} />
      ) : (
        <p className="reason">
          Keine Kampagne aktiv. Wähle unten einen Bogen — der Vorschlag passt zu deinem Fokus und
          Revier.
        </p>
      )}

      <div>
        <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
          {ov.active ? "Andere Kampagnen" : "Kampagne wählen"}
        </div>
        <div className="sq-quest-grid">
          {ov.catalog.map((c) => {
            const aktiv = ov.active?.campaign_id === c.id;
            const empfohlen = ov.suggested_id === c.id;
            return (
              <div key={c.id} className={`sq-camp-card${aktiv ? " on" : ""}`}>
                <div className="sq-camp-card-head">
                  <span className="sq-camp-card-title">{c.title}</span>
                  {empfohlen && !aktiv && <span className="sq-camp-badge">Vorschlag</span>}
                </div>
                <div className="sq-camp-card-sub">
                  {FOCUS_LABEL[c.focus] ?? c.focus} · {c.chapter_count} Kapitel · Titel „{c.title_reward}"
                </div>
                <p style={{ color: "var(--color-neutral-700)", fontSize: 14, margin: "8px 0 12px" }}>
                  {c.narrative}
                </p>
                <button
                  type="button"
                  className={`btn ${aktiv ? "btn-ghost" : "btn-primary"}`}
                  disabled={busy || aktiv}
                  onClick={() => start(c.id)}
                >
                  {aktiv ? "Läuft" : ov.active ? "Wechseln" : "Starten"}
                </button>
              </div>
            );
          })}
        </div>
      </div>

      {ov.chronik.length > 0 && (
        <div>
          <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
            Chronik <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>— deine Titel</span>
          </div>
          <div className="sq-camp-chronik">
            {ov.chronik.map((r, i) => (
              <div key={`${r.campaign_id}-${i}`} className="sq-camp-chronik-row">
                <span>👑 {r.title}</span>
                <span style={{ color: "var(--color-neutral-600)", fontSize: 13 }}>
                  {new Date(r.completed_at).toLocaleDateString("de-DE")}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </>
  );
}

function AktiveKampagne({
  active,
  busy,
  onAbandon,
}: {
  active: ActiveCampaign;
  busy: boolean;
  onAbandon: () => void;
}) {
  return (
    <div className="sq-quest-hero">
      <div style={{ width: "100%" }}>
        <span className="sq-quest-kicker">KAMPAGNE</span>
        <div
          style={{
            fontFamily: "var(--font-heading)",
            fontSize: 24,
            color: "var(--color-accent-800)",
            marginTop: 10,
          }}
        >
          {active.title}
        </div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 2, fontSize: 14 }}>
          {active.subtitle} · Ziel: Titel „{active.title_reward}"
        </div>

        {/* Kartenpfad mit Etappen */}
        <div className="sq-camp-path">
          {active.chapters.map((ch, i) => {
            const state = i < active.chapter_index ? "done" : i === active.chapter_index ? "now" : "todo";
            return (
              <div key={i} className={`sq-camp-etappe ${state}`}>
                <div className="sq-camp-etappe-dot">{KIND_ICON[ch.kind] ?? "•"}</div>
                <div className="sq-camp-etappe-label">{ch.title}</div>
              </div>
            );
          })}
        </div>

        {/* Aktuelles Kapitel */}
        <div className="sq-camp-current">
          <div style={{ fontWeight: 700 }}>
            Kapitel {active.chapter_index + 1}/{active.chapter_count}: {active.chapter_title}
          </div>
          <p style={{ color: "var(--color-neutral-800)", fontSize: 14, margin: "6px 0" }}>
            {active.chapter_narrative}
          </p>

          {active.goals.length > 0 ? (
            <div className="sq-camp-goals">
              {active.goals.map((g) => {
                const pct = g.target > 0 ? Math.min(100, (g.current / g.target) * 100) : 100;
                return (
                  <div key={g.label} className="sq-camp-goal">
                    <div className="sq-camp-goal-head">
                      <span>{g.done ? "✓ " : ""}{g.label}</span>
                      <span style={{ color: "var(--color-neutral-600)" }}>
                        {Math.round(g.current)} / {Math.round(g.target)}
                      </span>
                    </div>
                    <div className="sq-bar-track" style={{ height: 8 }}>
                      <div
                        className="sq-bar-fill"
                        style={{
                          width: `${pct}%`,
                          background: g.done ? "var(--color-accent-2-500)" : "var(--color-accent-500)",
                        }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="reason">Diese Etappe schaltet mit der Zeit weiter — nutze sie zum Erholen.</p>
          )}

          <details style={{ marginTop: 10 }}>
            <summary style={{ cursor: "pointer", color: "var(--color-accent-700)", fontSize: 14 }}>
              Was steckt dahinter?
            </summary>
            <div style={{ marginTop: 6, fontSize: 14, color: "var(--color-neutral-800)" }}>
              {active.chapter_workout}
            </div>
          </details>
        </div>

        <button
          type="button"
          className="btn btn-ghost"
          style={{ marginTop: 12 }}
          disabled={busy}
          onClick={onAbandon}
        >
          Kampagne abbrechen
        </button>
      </div>
    </div>
  );
}
