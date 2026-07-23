// Spiegel-Dashboard (/dashboard).
//
// Stand Etappe 1: inhaltlich die bisherige Spiegel-Seite, nur aus App.tsx
// herausgeloest und an die neuen Hooks gehaengt. Die Optik aus
// design/Spiegel Dashboard.dc.html (Zwei-Spalten-Cockpit, Level-Ring,
// getrennte Balken fuer Charakter-Level und Form-Stufe) kommt in Etappe 3 —
// erst muessen Struktur, Routing und Auth stehen.

import { useState } from "react";
import MirrorFigure from "../components/MirrorFigure";
import * as api from "../api";
import { useCurrentUser } from "../hooks/useAuth";
import { useDash } from "../hooks/useDash";
import { SKILL_TREES, formStufeLabel } from "../labels";
import type { Status } from "../types";

export default function Dashboard() {
  const user = useCurrentUser();
  const { status, refresh } = useDash();
  const [error, setError] = useState<string | null>(null);

  async function handleFocus(tree: string) {
    setError(null);
    try {
      await api.setFocus(status?.focus === tree ? null : tree);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  if (!status) return <p>Lade Spiegel…</p>;

  const stufe = formStufeLabel(status.form_stufe, status.form_division);

  return (
    <>
      {error && <p className="error">{error}</p>}
      <section className="card">
        <div className="hero">
          <span className="hero-name">{user.name}</span>
          <span className={`badge ${stufe ? "badge-stufe" : "badge-neu"}`}>
            {stufe ?? "Noch nicht eingestuft"}
          </span>
        </div>
        <h2>Dein Spiegel</h2>
        <div className="mirror-layout">
          <MirrorFigure status={status} />
          <div className="mirror-data">
            <div className="level-row">
              <span className="level-big">⭐ Level {status.level}</span>
              <span className="level-total">{Math.round(status.total_xp)} XP gesamt</span>
            </div>
            <div className="bar-row">
              <span className="bar-label">Nächstes Level</span>
              <div className="bar-track">
                <div
                  className="bar-fill bar-xp"
                  style={{
                    width: `${Math.max(
                      2,
                      Math.min(100, (status.xp_into_level / status.xp_for_next_level) * 100),
                    )}%`,
                  }}
                />
              </div>
              <span className="bar-value bar-value-wide">
                {Math.round(status.xp_into_level)}/{Math.round(status.xp_for_next_level)} XP
              </span>
            </div>
            <p className="reason">
              Woher deine Stärke kommt — gemessen aus jeder Fahrt, nicht gewählt: Berg zählt echte
              Hubarbeit, Antritt echte Spitzen, Ausdauer den Rest.
            </p>
            <div className="bars">
              {SKILL_TREES.map((tree) => {
                const value = status.skills[tree.key] ?? 0;
                const max = Math.max(1, ...SKILL_TREES.map((t) => status.skills[t.key] ?? 0));
                return (
                  <div className="bar-row" key={tree.key}>
                    <span className="bar-label">
                      {tree.icon} {tree.label}
                    </span>
                    <div className="bar-track">
                      <div
                        className="bar-fill bar-skill"
                        style={{ width: `${(value / max) * 100}%` }}
                      />
                    </div>
                    <span className="bar-value">{Math.round(value)}</span>
                  </div>
                );
              })}
            </div>
            <p className="revier">
              {status.terrain
                ? `Dein Revier: ${
                    status.terrain === "huegelig" ? "hügelig" : "flach"
                  } — im Schnitt ${status.terrain_median_m_per_km ?? 0} Höhenmeter je km über ${
                    status.terrain_sample_size
                  } ${status.terrain_sample_size === 1 ? "Fahrt" : "Fahrten"}. ${
                    status.terrain === "huegelig"
                      ? "Der Boss ruft dich an den Anstieg."
                      : "Der Boss schickt dich auf die lange Gerade, nicht an einen Berg, den es hier nicht gibt."
                  }`
                : "Dein Revier ist noch unbekannt — sobald eine Fahrt mit Höhendaten da ist, erkennt Saddlequest flaches von hügeligem Gelände und passt den harten Boss daran an."}
            </p>
            <div className="focus-row">
              <span className="bar-label">Ich will …</span>
              {SKILL_TREES.map((tree) => (
                <button
                  key={tree.key}
                  className={`focus-btn ${status.focus === tree.key ? "focus-active" : ""}`}
                  onClick={() => void handleFocus(tree.key)}
                  title={tree.goal}
                >
                  {tree.icon} {tree.goal}
                  {!status.focus && status.suggested_focus === tree.key ? " ·  Vorschlag" : ""}
                </button>
              ))}
            </div>
            <p className="reason">
              {status.focus
                ? status.form_stufe
                  ? "Dein Fokus lenkt die harten Quests — Punkte fließen weiter dorthin, wo du wirklich fährst."
                  : "Gemerkt. Er greift, sobald die Aufnahmeprüfung durch ist: Die ersten drei Fahrten sind für alle gleich, sonst wäre die Einstufung nicht vergleichbar."
                : status.suggested_focus
                  ? `Dein Fahren zeigt bisher vor allem ${
                      SKILL_TREES.find((t) => t.key === status.suggested_focus)?.label ?? ""
                    } — such dir aus, ob du das ausbauen oder etwas anderes werden willst.`
                  : "Optional: Sag, was du werden willst — es lenkt, welche Bosse dich finden. Ohne Fokus geht es auch."}
            </p>
          </div>
        </div>
        {status.ftp_w ? (
          <p>
            Schwelle <strong>{Math.round(status.ftp_w)} W</strong>
            {" · "}
            <strong>{status.wkg_age_graded?.toFixed(2)} W/kg</strong> (age-graded)
            {" · "}
            {status.ride_count} {status.ride_count === 1 ? "Fahrt" : "Fahrten"}
            {status.lthr_bpm ? (
              <>
                {" · "}
                <strong>❤️ {Math.round(status.lthr_bpm)} bpm</strong> Schwellen-HF
              </>
            ) : null}
          </p>
        ) : (
          <p>Noch keine Schwelle — fahre die Aufnahmeprüfung (mind. 20 Minuten am Stück).</p>
        )}
        {status.form_progress !== null && (
          <div className="bar-row">
            <span className="bar-label">Form-XP</span>
            <div className="bar-track">
              <div
                className="bar-fill bar-form"
                style={{ width: `${Math.max(2, status.form_progress * 100)}%` }}
              />
            </div>
            <span className="bar-value">{Math.round(status.form_progress * 100)} %</span>
          </div>
        )}
        {status.fitness !== null && status.fatigue !== null && status.freshness !== null && (
          <div className="bars">
            <Bar label="Form" value={status.fitness} max={barMax(status)} tone="form" />
            <Bar label="Ermüdung" value={status.fatigue} max={barMax(status)} tone="fatigue" />
            {status.mana !== null && (
              <>
                <div className="bar-row">
                  <span className="bar-label">Mana</span>
                  <div className="bar-track">
                    <div
                      className={`bar-fill ${status.mana >= 0.5 ? "bar-mana" : "bar-mana-low"}`}
                      style={{ width: `${Math.max(2, status.mana * 100)}%` }}
                    />
                  </div>
                  <span className="bar-value">{Math.round(status.mana * 100)} %</span>
                </div>
                <p className={status.mana >= 0.5 ? "mana mana-ok" : "mana mana-low"}>
                  {manaWort(status.mana)}
                </p>
                {status.form_ramp_up && (
                  <p className="mana-hinweis">
                    Deine Werte schwingen sich noch ein: Die Form baut sich über ~6 Wochen auf — so
                    lange liest sich das Mana etwas strenger, als dein Körper es ist.
                  </p>
                )}
              </>
            )}
          </div>
        )}
      </section>
    </>
  );
}

function manaWort(mana: number): string {
  if (mana >= 0.85) return "Mana voll — ein Boss wartet.";
  if (mana >= 0.5) return "Mana gefüllt — du bist bereit.";
  if (mana >= 0.25) return "Mana zehrt — halte es locker.";
  return "Mana leer — Zeit für die Rast am Lagerfeuer.";
}

function barMax(status: Status): number {
  return Math.max(20, status.fitness ?? 0, status.fatigue ?? 0);
}

function Bar({
  label,
  value,
  max,
  tone,
}: {
  label: string;
  value: number;
  max: number;
  tone: string;
}) {
  const percent = Math.max(2, Math.min(100, (value / max) * 100));
  return (
    <div className="bar-row">
      <span className="bar-label">{label}</span>
      <div className="bar-track">
        <div className={`bar-fill bar-${tone}`} style={{ width: `${percent}%` }} />
      </div>
      <span className="bar-value">{value.toFixed(1)}</span>
    </div>
  );
}
