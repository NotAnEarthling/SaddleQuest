// Spiegel-Dashboard (/dashboard) — uebernommen aus design/Spiegel Dashboard.dc.html.
//
// Das Cockpit zeigt die beiden Achsen (§5) bewusst als ZWEI getrennte Balken:
// Charakter-Level in Akzentfarbe (permanent, steigt nur), Form-Stufe in Gruen
// (lebendig, kann fallen). Sie zusammenzulegen waere die eine Vereinfachung,
// die das ganze Progressionsmodell kaputtmachen wuerde.
//
// Abweichungen vom Entwurf:
//  · Im Ring sitzt die echte MirrorFigure statt der Rad-Silhouette — sie traegt
//    Trikotfarbe (Form-Stufe), Groesse (Level), Aura (Mana) und Kulisse
//    (Skill-Anteile). Der Entwurf nennt seine Silhouette selbst „Platzhalter".
//  · Belohnungen, Kosmetik und Messstufe haengen an den Flags in features.ts
//    und sind derzeit aus.

import { useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import FocusPicker from "../components/FocusPicker";
import ManaBar from "../components/ManaBar";
import MirrorFigure from "../components/MirrorFigure";
import MirrorRing from "../components/MirrorRing";
import QuestHero from "../components/QuestHero";
import SkillTree from "../components/SkillTree";
import StatBar from "../components/StatBar";
import { useCurrentUser } from "../hooks/useAuth";
import { useDash } from "../hooks/useDash";
import { ROEMISCH, STUFEN_NAMEN, STUFEN_REIHE, formStufeLabel } from "../labels";
import type { Status } from "../types";

export default function Dashboard() {
  const user = useCurrentUser();
  const { status, quests, refresh } = useDash();
  const [error, setError] = useState<string | null>(null);

  async function handleFocus(tree: string) {
    setError(null);
    try {
      // Nochmal derselbe Knopf = Fokus wieder abwaehlen.
      await api.setFocus(status?.focus === tree ? null : tree);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  if (!status) return <p>Lade Spiegel…</p>;

  const stufe = formStufeLabel(status.form_stufe, status.form_division);
  const levelProzent =
    status.xp_for_next_level > 0 ? (status.xp_into_level / status.xp_for_next_level) * 100 : 0;

  return (
    <>
      {error && <p className="error">{error}</p>}

      <div className="sq-dash-head">
        <div>
          <div style={{ fontFamily: "var(--font-heading)", fontSize: 30, lineHeight: 1 }}>
            {user.name}
          </div>
          <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
            Willkommen zurück im Sattel.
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
          {stufe ?? "Noch nicht eingestuft"}
        </span>
      </div>

      <div className="sq-dash-grid">
        <div className="sq-dash-figure">
          <MirrorRing percent={levelProzent} level={status.level}>
            <MirrorFigure status={status} />
          </MirrorRing>
          <div
            style={{
              textAlign: "center",
              color: "var(--color-accent-800)",
              fontSize: 14,
              lineHeight: 1.4,
              maxWidth: 250,
            }}
          >
            Dein Spiegel wird mit jeder echten Fahrt kräftiger. Trikot zeigt die Form-Stufe, Größe
            das Level, die Aura dein Mana.
          </div>
        </div>

        <div className="sq-dash-values">
          <StatBar
            label={
              <>
                ⭐ Charakter-Level{" "}
                <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
                  · bleibt für immer
                </span>
              </>
            }
            meta={`${Math.round(status.xp_into_level)} / ${Math.round(
              status.xp_for_next_level,
            )} XP`}
            percent={levelProzent}
          />

          <StatBar
            label={
              <>
                🌡️ Form-Stufe{" "}
                <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
                  · lebt mit deiner Fitness
                </span>
              </>
            }
            meta={formMeta(status)}
            percent={(status.form_progress ?? 0) * 100}
            color="var(--color-accent-2-500)"
          />

          <div className="sq-kennzahlen">
            {status.ftp_w ? (
              <>
                <span>
                  Schwelle <b>{Math.round(status.ftp_w)} W</b>
                </span>
                <span className="sep">·</span>
                <span>
                  <b>{status.wkg_age_graded?.toFixed(2).replace(".", ",")} W/kg</b>{" "}
                  <span style={{ color: "var(--color-neutral-600)" }}>(age-graded)</span>
                </span>
                <span className="sep">·</span>
              </>
            ) : (
              <>
                <span style={{ color: "var(--color-neutral-700)" }}>
                  Noch keine Schwelle — dafür braucht es eine Fahrt mit mindestens 20 Minuten am
                  Stück.
                </span>
                <span className="sep">·</span>
              </>
            )}
            {status.lthr_bpm && (
              <>
                <span>
                  ❤️ <b>{Math.round(status.lthr_bpm)} bpm</b> Schwelle
                </span>
                <span className="sep">·</span>
              </>
            )}
            <span>
              <b>{status.ride_count}</b> {status.ride_count === 1 ? "Fahrt" : "Fahrten"}
            </span>
          </div>

          <ManaBar status={status} />

          <SkillTree skills={status.skills} />

          <p style={{ margin: 0, fontSize: 14, color: "var(--color-neutral-700)" }}>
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
        </div>
      </div>

      <div className="sq-cardrow">
        <FocusPicker
          focus={status.focus}
          suggested={status.suggested_focus}
          eingestuft={status.form_stufe !== null}
          onPick={(tree) => void handleFocus(tree)}
        />
      </div>

      {quests ? (
        <QuestHero quest={quests.daily} action={{ label: "Zu den Quests", to: "/quests" }} />
      ) : (
        <p>Lade deine heutige Quest…</p>
      )}

      <p style={{ margin: 0, fontSize: 14, color: "var(--color-neutral-600)" }}>
        Deine Fahrten fütterst du unter <Link to="/rides">Fahrten</Link> ein; wie sich Form und
        Schwelle über die Monate entwickeln, steht in der <Link to="/progression">Analyse</Link>.
      </p>
    </>
  );
}

// „Wanderer II → I · 53 %": das nahe naechste Ziel (§6, 18 sichtbare Schritte).
// Bei Unterstufe I geht es in die naechste Hauptstufe, bei Legende I ist Schluss.
function formMeta(status: Status): string | undefined {
  if (!status.form_stufe || status.form_division === null) return undefined;
  const name = STUFEN_NAMEN[status.form_stufe] ?? status.form_stufe;
  const prozent =
    status.form_progress !== null ? ` · ${Math.round(status.form_progress * 100)} %` : "";

  if (status.form_division > 1) {
    return `${name} ${ROEMISCH[status.form_division]} → ${
      ROEMISCH[status.form_division - 1]
    }${prozent}`;
  }
  const index = STUFEN_REIHE.indexOf(status.form_stufe as (typeof STUFEN_REIHE)[number]);
  const naechste = index >= 0 && index < STUFEN_REIHE.length - 1 ? STUFEN_REIHE[index + 1] : null;
  if (!naechste) return `${name} I — Spitze erreicht${prozent}`;
  return `${name} I → ${STUFEN_NAMEN[naechste]}${prozent}`;
}
