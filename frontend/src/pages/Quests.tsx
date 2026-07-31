// Quest-Board (/quests) — uebernommen aus design/Quests.dc.html.
//
// Das Overtrain-Gate haengt NICHT an einer Mana-Schwelle im Frontend, sondern
// daran, dass die Engine eine Erholungs-Quest ausgibt (quest_type "recovery",
// core/quests.py Gate 1). Die Entscheidung gehoert dorthin, wo auch Verlauf und
// 80/20-Verteilung bekannt sind — eine zweite Schwelle hier waere eine zweite
// Wahrheit, die irgendwann auseinanderlaeuft.
//
// Drei Dinge aus dem Entwurf fehlen, weil das Backend sie nicht hat, und sie zu
// erfinden hiesse, Fortschritt zu behaupten (§3):
//  · XP-Belohnung und Mana-Kosten je Quest
//  · die Kampagne (Kapitel-Bogen samt Titel-Reward) — braucht ein eigenes Modell
//  · vier einzeln benannte Wochen-Quests; die API liefert Zaehler (Ausfahrten,
//    Bossfights), darauf bilde ich sie ehrlich ab

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import type { ActiveCampaign } from "../types";
import RadwetterLeiste, { RATING, dayLabel, isAvailable } from "../components/RadwetterLeiste";
import { useCurrentLocation } from "../hooks/useCurrentLocation";
import { useDash } from "../hooks/useDash";
import { QUEST_ICONS } from "../labels";
import type { DailyQuest, ForecastDay, Quests as QuestsData } from "../types";

export default function Quests() {
  const { quests: dashQuests, status } = useDash();
  // Aktueller Standort: automatisch beim Laden (gecacht + GPS), damit Vorhersage
  // UND Quests immer am Ort hängen, an dem man gerade ist — nicht am Zuhause.
  const { coords, locating, denied, refresh } = useCurrentLocation();
  const [forecast, setForecast] = useState<ForecastDay[]>([]);
  // Quests für den aktuellen Standort; null = noch keiner geladen, dann gelten
  // die des Dashboards (letzter Fahrort).
  const [ortQuests, setOrtQuests] = useState<QuestsData | null>(null);
  const [ortFehler, setOrtFehler] = useState<string | null>(null);

  // Vorhersage folgt dem Standort: mit coords am aktuellen Ort, ohne (GPS aus/
  // verweigert) am letzten Fahrort (Server-Fallback). Läuft bei jedem coords-
  // Wechsel neu.
  useEffect(() => {
    let active = true;
    api
      .getForecast(7, coords ?? undefined)
      .then((f) => active && setForecast(f))
      .catch(() => {
        /* Radwetter ist Beiwerk — ohne Fahrgebiet/Netz bleibt es einfach leer. */
      });
    return () => {
      active = false;
    };
  }, [coords]);

  // Quests ebenso an den Standort binden, sobald einer bekannt ist.
  useEffect(() => {
    if (!coords) return;
    let active = true;
    setOrtFehler(null);
    api
      .getQuests(coords)
      .then((q) => active && setOrtQuests(q))
      .catch((err) => active && setOrtFehler(err instanceof Error ? err.message : String(err)));
    return () => {
      active = false;
    };
  }, [coords]);

  const quests = ortQuests ?? dashQuests;
  if (!quests) return <p>Lade Quests…</p>;

  const ctx = quests.context;

  const ruhetag = quests.daily.quest_type === "recovery";
  const mana = status?.mana ?? null;
  const availability = status?.availability;
  // Bester Fahrtag der Vorhersage (höchste Fahrbarkeit) = Vorschlag, wann man die
  // Quest angeht. Alle heutigen Quests wollen dasselbe: einen gut fahrbaren Tag —
  // aber nur an Tagen, an denen der Nutzer laut Verfügbarkeit auch fahren kann.
  // Sind alle freien Tage schlecht (oder ist gar kein Tag frei), fällt der
  // Vorschlag auf die volle Woche zurück, statt gar nichts anzuzeigen.
  const freieTage = forecast.filter(
    (day) => isAvailable(day.date, availability) && !day.calendar_busy,
  );
  const kandidaten = freieTage.length ? freieTage : forecast;
  const bestDay = kandidaten.length
    ? kandidaten.reduce((best, day) => (day.score > best.score ? day : best))
    : null;
  const bestIndex = bestDay ? forecast.indexOf(bestDay) : -1;
  const nurUnfreieBrauchbar = freieTage.length === 0 && forecast.length > 0;

  return (
    <>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>Deine Quests</div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
          Getarnter Trainingsplan — angepasst an Revier, Form und Mana.
        </div>
      </div>

      {quests.campaign && <KampagnenBand campaign={quests.campaign} />}

      <div className="sq-quest-context">
        <span className="sq-quest-context-info">
          {geländeLabel(ctx.terrain)}
          {ctx.terrain && (
            <span className="sq-quest-context-src">
              {ctx.location_source === "gps"
                ? " · aktueller Standort"
                : ctx.location_source === "last_ride"
                  ? " · letzter Fahrort"
                  : ""}
              {ctx.windy ? " · windig 💨" : ""}
            </span>
          )}
        </span>
        <button type="button" className="btn btn-ghost" onClick={refresh} disabled={locating}>
          {locating ? "Suche…" : "📍 Standort aktualisieren"}
        </button>
      </div>
      {ortFehler && <p className="error">{ortFehler}</p>}
      {denied && (
        <p className="reason" style={{ marginTop: -4 }}>
          Standort ist blockiert — Vorhersage und Quests hängen darum am letzten Fahrort. Zum
          Freigeben: iPhone → Einstellungen → Safari → Standort → „Fragen".
        </p>
      )}

      {forecast.length > 0 && (
        <div>
          <RadwetterLeiste
            days={forecast}
            highlightDate={bestDay?.date}
            availability={availability}
          />
          {bestDay && (
            <p className="reason" style={{ marginTop: 8 }}>
              {(RATING[bestDay.rating] ?? RATING.ok).emoji}{" "}
              {nurUnfreieBrauchbar
                ? `An deinen freien Tagen passt es diese Woche nicht — am ehesten ${dayLabel(bestDay.date, bestIndex)} (Fahrbarkeit ${bestDay.score}/100), falls du es einrichten kannst.`
                : bestDay.rating === "bad"
                  ? `Deine freien Tage sind eher ungünstig — am ehesten ${dayLabel(bestDay.date, bestIndex)} (Fahrbarkeit ${bestDay.score}/100).`
                  : bestIndex === 0
                    ? `Heute ist ein guter Tag für deine Quest (Fahrbarkeit ${bestDay.score}/100).`
                    : `Bester Tag für deine Quest: ${dayLabel(bestDay.date, bestIndex)} (Fahrbarkeit ${bestDay.score}/100).`}
            </p>
          )}
        </div>
      )}

      {ruhetag ? (
        <RuheGebot quest={quests.daily} mana={mana} />
      ) : (
        <TagesQuest quest={quests.daily} />
      )}

      {quests.weekly && (
        <div>
          <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
            Diese Woche{" "}
            <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
              — {quests.weekly.title}
            </span>
          </div>
          <p style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: -6 }}>
            {quests.weekly.narrative}
          </p>
          <div className="sq-quest-grid">
            <WochenKarte
              titel="Ausfahrten"
              text="Regelmäßig im Sattel — Konsistenz schlägt Einzelleistung."
              done={quests.weekly.rides_done}
              target={quests.weekly.rides_target}
              farbe="var(--color-accent-2-500)"
            />
            <WochenKarte
              titel="Bossfights"
              text="Die harten Einheiten dieser Woche."
              done={quests.weekly.hard_rides_done}
              target={quests.weekly.hard_rides_target}
              farbe="var(--color-accent)"
            />
          </div>
        </div>
      )}

      {quests.exploration && (
        <div>
          <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
            Erkundung{" "}
            <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
              — läuft neben dem Training, nicht dagegen
            </span>
          </div>
          <div className="sq-questcard">
            <div className="sq-questcard-head">
              <span className="sq-questcard-title">
                {QUEST_ICONS.exploration} {quests.exploration.quest.title}
              </span>
              <span
                className="sq-questcard-status"
                style={{
                  color: quests.exploration.completed
                    ? "var(--color-accent-2-700)"
                    : "var(--color-neutral-500)",
                }}
              >
                {quests.exploration.completed ? "✓ entdeckt" : "offen"}
              </span>
            </div>
            <div style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: 6 }}>
              {quests.exploration.quest.narrative}
            </div>
            <div style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: 8 }}>
              Bisher erkundet: <b>{quests.exploration.explored_cell_count}</b> Schotter-Felder
              {quests.exploration.last_new_gravel_m !== null && (
                <>
                  {" · "}zuletzt{" "}
                  <b>{Math.round(quests.exploration.last_new_gravel_m)} m</b> Neuland
                </>
              )}
            </div>
          </div>
        </div>
      )}

      <div className="sq-note">
        <div style={{ fontWeight: 700, fontSize: 15, color: "var(--color-accent-2-800)" }}>
          ✦ Adaptiver Vorschlag
        </div>
        <div style={{ color: "var(--color-neutral-800)", fontSize: 14, marginTop: 6 }}>
          {quests.daily.reason}
        </div>
      </div>

      <p style={{ margin: 0, fontSize: 14, color: "var(--color-neutral-600)" }}>
        Eine Quest gilt als erledigt, sobald eine echte Fahrt sie erfüllt — lade sie unter{" "}
        <Link to="/rides">Fahrten</Link> hoch. Abhaken kann man hier nichts.
      </p>
    </>
  );
}

// Kurzband der aktiven Kampagne über den Tages-Quests: verweist mit einem
// Fortschrittsbalken aufs aktuelle Kapitel (§10 Typ 3). Voll auf der Kampagnen-Seite.
function KampagnenBand({ campaign }: { campaign: ActiveCampaign }) {
  const pct = Math.round(campaign.fraction * 100);
  return (
    <Link to="/kampagne" className="sq-camp-band">
      <div className="sq-camp-band-head">
        <span>
          🗺️ <b>{campaign.title}</b> · Kapitel {campaign.chapter_index + 1}/{campaign.chapter_count}:{" "}
          {campaign.chapter_title}
        </span>
        <span style={{ color: "var(--color-neutral-600)", fontSize: 13 }}>{pct} %</span>
      </div>
      <div className="sq-bar-track" style={{ height: 7, marginTop: 8 }}>
        <div className="sq-bar-fill" style={{ width: `${pct}%`, background: "var(--color-accent-500)" }} />
      </div>
    </Link>
  );
}

// Gelände-Etikett für die Kontext-Leiste. null (unbekannt) → neutraler Hinweis,
// statt etwas zu behaupten (§3).
function geländeLabel(terrain: string | null): string {
  if (terrain === "huegelig") return "🏔️ hügeliges Gelände";
  if (terrain === "flach") return "🌾 flaches Gelände";
  return "Gelände noch unbekannt";
}

function TagesQuest({ quest }: { quest: DailyQuest }) {
  return (
    <div className="sq-quest-hero">
      <div style={{ maxWidth: 640 }}>
        <span className="sq-quest-kicker">TAGES-QUEST</span>
        <div
          style={{
            fontFamily: "var(--font-heading)",
            fontSize: 24,
            color: "var(--color-accent-800)",
            marginTop: 10,
          }}
        >
          {QUEST_ICONS[quest.quest_type] ?? "📜"} {quest.title}
        </div>
        <div style={{ marginTop: 6, color: "var(--color-neutral-800)" }}>{quest.narrative}</div>
        <div className="sq-quest-meta">
          {quest.duration_min !== null && <span>⏱️ ~{quest.duration_min} Min</span>}
          {quest.intervals && (
            <span>
              🎯 {quest.intervals[0]}×{quest.intervals[1]} Min
            </span>
          )}
        </div>
        <details style={{ marginTop: 10 }}>
          <summary style={{ cursor: "pointer", color: "var(--color-accent-700)", fontSize: 14 }}>
            Was steckt dahinter?
          </summary>
          <div style={{ marginTop: 6, fontSize: 14, color: "var(--color-neutral-800)" }}>
            {quest.workout}
          </div>
        </details>
      </div>
      <Link className="btn btn-primary" to="/rides" style={{ whiteSpace: "nowrap" }}>
        Fahrt hochladen
      </Link>
    </div>
  );
}

// Gate 1 (§9): Bei zu niedriger Frische gibt die Engine eine Erholungs-Quest aus.
// Die Karte ist bewusst neutral gefaerbt und belohnt das Ausruhen, statt es als
// Ausfall zu rahmen — Ruhetage sind Teil des Spiels, kein Streak-Bruch.
function RuheGebot({ quest, mana }: { quest: DailyQuest; mana: number | null }) {
  return (
    <div className="sq-quest-hero ruhe">
      <div style={{ maxWidth: 640 }}>
        <span className="sq-quest-kicker ruhe">RUHE-GEBOT</span>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 24, marginTop: 10 }}>
          🛌️ {quest.title}
        </div>
        <div style={{ marginTop: 6, color: "var(--color-neutral-800)" }}>
          {mana !== null && (
            <>
              Dein Mana steht bei <b>{Math.round(mana * 100)} %</b> — zu wenig für harte
              Intervalle.{" "}
            </>
          )}
          {quest.narrative}
        </div>
        <div className="sq-quest-meta">
          <span>🔒 Boss gesperrt</span>
          {quest.duration_min !== null && <span>⏱️ ~{quest.duration_min} Min</span>}
          <span>Nur leichte Fahrten</span>
        </div>
        <div style={{ marginTop: 8, color: "var(--color-neutral-700)", fontSize: 14 }}>
          {quest.workout}
        </div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <Link className="btn btn-primary" to="/rides">
          Ruhefahrt hochladen
        </Link>
        <span style={{ textAlign: "center", fontSize: 13, color: "var(--color-neutral-500)" }}>
          oder heute ganz pausieren
        </span>
      </div>
    </div>
  );
}

function WochenKarte({
  titel,
  text,
  done,
  target,
  farbe,
}: {
  titel: string;
  text: string;
  done: number;
  target: number;
  farbe: string;
}) {
  const fertig = target > 0 && done >= target;
  const prozent = target > 0 ? Math.min(100, (done / target) * 100) : 0;
  return (
    <div className="sq-questcard">
      <div className="sq-questcard-head">
        <span className="sq-questcard-title">{titel}</span>
        <span
          className="sq-questcard-status"
          style={{
            color: fertig ? "var(--color-accent-2-700)" : "var(--color-neutral-500)",
          }}
        >
          {fertig ? "✓ erledigt" : `${done} / ${target}`}
        </span>
      </div>
      <div style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: 6 }}>{text}</div>
      <div className="sq-bar-track" style={{ height: 9, marginTop: 12 }}>
        <div className="sq-bar-fill" style={{ width: `${prozent}%`, background: farbe }} />
      </div>
    </div>
  );
}
