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
import RadwetterLeiste, { isAvailable } from "../components/RadwetterLeiste";
import { useCurrentLocation } from "../hooks/useCurrentLocation";
import { ONBOARDING_RIDES, isOnboardingDone, isQualifyingRide, useDash } from "../hooks/useDash";
import { useT, type TFunc } from "../i18n";
import { useUnits } from "../units";
import { QUEST_ICONS, questText, campaignField, chapterField } from "../labels";
import type { DailyQuest, DoneBasis, ForecastDay, Quests as QuestsData, SwapKind } from "../types";
import DoneBasisHint from "../components/DoneBasisHint";
import WochenPlan from "../components/WochenPlan";
import WorkoutExport from "../components/WorkoutExport";
import ZielKarte from "../components/ZielKarte";
import { useAuth } from "../hooks/useAuth";
import { barColor, progressText, taskTitle } from "../lib/workshop";
import type { WorkshopDue } from "../types";

export default function Quests() {
  const { quests: dashQuests, status, rides, refresh: refreshDash } = useDash();
  const t = useT();
  const u = useUnits();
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
  if (!quests) return <p>{t("quests.loading")}</p>;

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

  // Aufnahmeprüfung (§7): läuft sie noch, führt von hier ein Band zur Prüfung —
  // die Quests SIND der Weg dorthin (die Karte zeigt bis dahin keine Punkte).
  const imOnboarding = isOnboardingDone(status) === false;
  const onbQualifiziert = rides.filter((r) => isQualifyingRide(r, status?.is_ebike ?? false)).length;
  const onbDone = Math.min(onbQualifiziert, ONBOARDING_RIDES);
  const onbPct = Math.round((onbDone / ONBOARDING_RIDES) * 100);

  return (
    <>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>{t("quests.title")}</div>
      </div>

      {imOnboarding && (
        <Link to="/onboarding" className="sq-camp-band" style={{ borderColor: "var(--color-accent)" }}>
          <div className="sq-camp-band-head">
            <span>
              🎯 <b>{t("nav.onboarding")}</b> ·{" "}
              {t("onboarding.progressCount", { done: onbDone, total: ONBOARDING_RIDES })}
            </span>
            <span style={{ color: "var(--color-neutral-600)", fontSize: 13 }}>→</span>
          </div>
          <div className="sq-bar-track" style={{ height: 7, marginTop: 8 }}>
            <div className="sq-bar-fill" style={{ width: `${onbPct}%`, background: "var(--color-accent)" }} />
          </div>
        </Link>
      )}

      <KampagnenBand campaign={quests.campaign} />

      <div className="sq-quest-context">
        <span className="sq-quest-context-info">
          {geländeLabel(t, ctx.terrain)}
          {ctx.terrain && (
            <span className="sq-quest-context-src">
              {ctx.location_source === "gps"
                ? ` · ${t("quests.ctx.currentLocation")}`
                : ctx.location_source === "last_ride"
                  ? ` · ${t("quests.ctx.lastRide")}`
                  : ""}
              {ctx.windy ? ` · ${t("quests.ctx.windy")} 💨` : ""}
            </span>
          )}
        </span>
        <button type="button" className="btn btn-ghost" onClick={refresh} disabled={locating}>
          {locating ? t("quests.ctx.locating") : `📍 ${t("quests.ctx.updateLocation")}`}
        </button>
      </div>
      {ortFehler && <p className="error">{ortFehler}</p>}
      {denied && (
        <p className="reason" style={{ marginTop: -4 }}>
          {t("quests.ctx.deniedHint")}
        </p>
      )}

      {forecast.length > 0 && (
        <div>
          <RadwetterLeiste
            days={forecast}
            highlightDate={bestDay?.date}
            availability={availability}
          />
        </div>
      )}

      {ruhetag ? (
        <RuheGebot quest={quests.daily} mana={mana} />
      ) : (
        <TagesQuest quest={quests.daily} done={quests.daily_done} basis={quests.daily_done_basis} />
      )}

      {quests.swap && (quests.swap.options.length > 0 || quests.swap.kind) && (
        <QuestTausch
          swap={quests.swap}
          onSwap={async (kind) => {
            const next = await api.swapQuest(kind, coords ?? undefined);
            setOrtQuests(next);
            void refreshDash();
          }}
        />
      )}

      {quests.workout_export && !ruhetag && (
        <WorkoutExport
          info={quests.workout_export}
          title={questText(t, quests.daily.title_key, quests.daily.params, quests.daily.title)}
        />
      )}

      {quests.week ? (
        <WochenPlan week={quests.week} />
      ) : quests.weekly && (
        <div>
          <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
            {t("quests.week.title")}
          </div>
          <div className="sq-quest-grid">
            <WochenKarte
              titel={t("quests.week.rides")}
              text={t("quests.week.ridesText")}
              done={quests.weekly.rides_done}
              target={quests.weekly.rides_target}
              farbe="var(--color-accent-2-500)"
            />
            {/* „Harte Einheit" nur zeigen, wenn diese Woche wirklich eine harte
                Fahrt verlangt ist. In Finale-/Erholungswochen (Kampagne) ist das
                Ziel bewusst 0 — dann wäre „0/0" nur verwirrend (§3, ehrlich). */}
            {quests.weekly.hard_rides_target > 0 && (
              <WochenKarte
                titel={t("quests.week.bosses")}
                text={t("quests.week.bossesText")}
                done={quests.weekly.hard_rides_done}
                target={quests.weekly.hard_rides_target}
                farbe="var(--color-accent)"
              />
            )}
          </div>
        </div>
      )}

      {quests.week && (
        <ZielKarte
          goal={quests.goal ?? null}
          weeklyHours={quests.weekly_hours ?? null}
          onChanged={async () => {
            setOrtQuests(await api.getQuests(coords ?? undefined));
            void refreshDash();
          }}
        />
      )}

      {quests.exploration && (
        <div>
          <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
            {t("quests.explore.title")}
          </div>
          <div className="sq-questcard">
            <div className="sq-questcard-head">
              <span className="sq-questcard-title">
                {QUEST_ICONS.exploration}{" "}
                {questText(
                  t,
                  quests.exploration.quest.title_key,
                  quests.exploration.quest.params,
                  quests.exploration.quest.title,
                )}
              </span>
              <span
                className="sq-questcard-status"
                style={{
                  color: quests.exploration.completed
                    ? "var(--color-accent-2-700)"
                    : "var(--color-neutral-500)",
                }}
              >
                {quests.exploration.completed ? `✓ ${t("quests.explore.found")}` : t("quests.explore.open")}
              </span>
            </div>
            <div style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: 6 }}>
              {questText(
                t,
                quests.exploration.quest.narrative_key,
                quests.exploration.quest.params,
                quests.exploration.quest.narrative,
              )}
            </div>
            <div style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: 8 }}>
              {t("quests.explore.discoveredSoFar")}{" "}
              <b>{quests.exploration.explored_cell_count}</b> {t("quests.explore.gravelFields")}
              {quests.exploration.last_new_gravel_m !== null && (
                <>
                  {" · "}
                  {t("quests.explore.lastly")}{" "}
                  <b>{u.elevation(quests.exploration.last_new_gravel_m)}</b>{" "}
                  {t("quests.explore.newTerrain")}
                </>
              )}
            </div>
          </div>
        </div>
      )}

      {quests.maintenance && (quests.maintenance.quests.length > 0 || quests.maintenance.inventory.length > 0) && (
        <WartungsQuests initial={quests.maintenance} />
      )}
    </>
  );
}

// Wartungs-Quests aus der Werkstatt (Konzept 06.12.2026): additiv neben dem
// Trainingsplan wie die Erkundung, höchstens drei, Sicherheit zuerst. Eintragen
// geht direkt hier in zwei Taps; Gold gibt es nur, wenn die Aufgabe durch Fahren
// fällig wurde (Server entscheidet, core/maintenance.py).
function WartungsQuests({ initial }: { initial: WorkshopDue }) {
  const t = useT();
  const { reload } = useAuth();
  const [due, setDue] = useState<WorkshopDue>(initial);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; eventId?: number } | null>(null);

  useEffect(() => setDue(initial), [initial]);

  async function act(fn: () => Promise<string | { text: string; eventId?: number } | void>) {
    setBusy(true);
    try {
      const out = await fn();
      if (out) setMsg(typeof out === "string" ? { text: out } : out);
      setDue(await api.getWorkshopDue());
      void reload();
    } catch (err) {
      setMsg({ text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
      setOpenKey(null);
    }
  }

  return (
    <div>
      <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>🔧 {t("workshop.quests.title")}</div>
      <div className="sq-ws-questlist">
        {due.quests.map((q) => {
          const key = `${q.component_id}-${q.task}`;
          return (
            <div key={key} className="sq-questcard">
              <div className="sq-questcard-head">
                <span className="sq-questcard-title">
                  {q.safety ? "🛡️ " : ""}
                  {taskTitle(t, q.kind, q.task, q.position, q.chain_lube)}
                  {q.label ? ` (${q.label})` : ""}
                </span>
                <span className="sq-questcard-status" style={{ color: barColor(q.state) }}>
                  {t(`workshop.states.${q.state}`)}
                </span>
              </div>
              <div style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: 6 }}>
                {q.bike_name} · {progressText(t, q)}
                {q.rain_triggered ? ` · 🌧️ ${t("workshop.rainTriggered")}` : ""}
              </div>
              {q.safety && q.state === "overdue" && (
                <div className="sq-ws-hint">⚠️ {t("workshop.safetyHint")}</div>
              )}
              {openKey === key ? (
                <div className="sq-ws-sheet-buttons" style={{ marginTop: 10 }}>
                  {(["ok", "worn_soon", "replaced"] as const).map((r) => (
                    <button
                      key={r}
                      type="button"
                      className={r === "ok" ? "btn btn-primary" : "btn btn-secondary"}
                      disabled={busy}
                      onClick={() =>
                        void act(async () => {
                          const res = await api.logMaintenance(q.component_id, { task: q.task, result: r });
                          return {
                            text: res.gold > 0 ? t("workshop.log.gold", { gold: res.gold }) : t("workshop.log.noGold"),
                            eventId: res.event_id,
                          };
                        })
                      }
                    >
                      {t(`workshop.log.${r === "ok" ? "ok" : r === "worn_soon" ? "wornSoon" : "replaced"}`)}
                    </button>
                  ))}
                </div>
              ) : (
                <div className="sq-ws-actions" style={{ marginTop: 10 }}>
                  <button type="button" className="btn btn-primary" disabled={busy} onClick={() => setOpenKey(key)}>
                    {t("workshop.log.title")}
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    disabled={busy}
                    onClick={() => void act(() => api.updateComponent(q.component_id, { snooze_task: q.task }))}
                  >
                    {t("workshop.later")}
                  </button>
                </div>
              )}
            </div>
          );
        })}
        {due.inventory.map((inv) => (
          <Link key={inv.bike_id} to={`/werkstatt/${inv.bike_id}`} className="sq-questcard sq-ws-inventory">
            🔍 {t("workshop.quests.inventory", { bike: inv.bike_name, count: inv.parts })}
          </Link>
        ))}
      </div>
      {msg && (
        <div className="sq-ws-toast" role="status">
          <span>{msg.text}</span>
          {msg.eventId != null && (
            <button
              type="button"
              className="btn btn-secondary"
              disabled={busy}
              onClick={() =>
                void act(async () => {
                  await api.undoMaintenance(msg.eventId as number);
                  setMsg(null);
                })
              }
            >
              {t("workshop.log.undo")}
            </button>
          )}
        </div>
      )}
      {due.more > 0 && (
        <p className="reason" style={{ marginTop: 8 }}>
          {t("workshop.quests.more", { count: due.more })}
        </p>
      )}
    </div>
  );
}

// Kurzband über den Tages-Quests: einziger Einstieg zur Kampagnen-Seite (§10 Typ
// 3) — bewusst nicht im Hauptmenü (CLAUDE.md/AppShell), darum MUSS es hier immer
// stehen. Läuft eine Kampagne, zeigt es Fortschritt zum aktuellen Kapitel; sonst
// ist es die Einladung, überhaupt erst eine zu starten — ohne diesen Zweig gäbe
// es nach Abschluss/ohne aktive Kampagne keinen Weg mehr zur Seite (Sackgasse).
function KampagnenBand({ campaign }: { campaign: ActiveCampaign | null }) {
  const t = useT();
  if (!campaign) {
    return (
      <Link to="/kampagne" className="sq-camp-band">
        <div className="sq-camp-band-head">
          <span>🗺️ {t("quests.noCampaign")}</span>
          <span style={{ color: "var(--color-neutral-600)", fontSize: 13 }}>→</span>
        </div>
      </Link>
    );
  }
  const pct = Math.round(campaign.fraction * 100);
  return (
    <Link to="/kampagne" className="sq-camp-band">
      <div className="sq-camp-band-head">
        <span>
          🗺️ <b>{campaignField(t, campaign.campaign_id, "title", campaign.title)}</b> ·{" "}
          {t("quests.chapterLabel", {
            index: campaign.chapter_index + 1,
            count: campaign.chapter_count,
          })}
          : {chapterField(t, campaign.campaign_id, campaign.chapter_index, "title", campaign.chapter_title)}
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
function geländeLabel(t: TFunc, terrain: string | null): string {
  if (terrain === "huegelig") return `🏔️ ${t("quests.terrain.hilly")}`;
  if (terrain === "flach") return `🌾 ${t("quests.terrain.flat")}`;
  return t("quests.terrain.unknown");
}

// `done` = die Tages-Quest ist heute durch echte Fahrten erfüllt (§10). Dann
// zeigt die Karte „erledigt ✓" und den Ruhe-Hinweis (§3.4 gesundes Coaching),
// statt weiter zum Hochladen zu drängen — eine zweite Einheit ist nicht das Ziel.
function TagesQuest({
  quest,
  done,
  basis,
}: {
  quest: DailyQuest;
  done: boolean;
  basis?: DoneBasis | null;
}) {
  const t = useT();
  return (
    <div className={`sq-quest-hero${done ? " erledigt" : ""}`}>
      <div style={{ maxWidth: 640 }}>
        <span className="sq-quest-kicker">
          {done ? `✓ ${t("quests.doneKicker")}` : t("quests.dailyKicker")}
        </span>
        <div
          style={{
            fontFamily: "var(--font-heading)",
            fontSize: 24,
            color: done ? "var(--color-accent-2-800)" : "var(--color-accent-800)",
            marginTop: 10,
          }}
        >
          {QUEST_ICONS[quest.quest_type] ?? "📜"}{" "}
          {questText(t, quest.title_key, quest.params, quest.title)}
        </div>
        <div style={{ marginTop: 6, color: "var(--color-neutral-800)" }}>
          {done
            ? t("quests.doneRestHint")
            : questText(t, quest.narrative_key, quest.params, quest.narrative)}
        </div>
        {done && <DoneBasisHint basis={basis} />}
        <div className="sq-quest-meta">
          {quest.duration_min !== null && (
            <span>⏱️ {t("quests.minutes", { min: quest.duration_min })}</span>
          )}
          {quest.intervals && (
            <span>🎯 {t("quests.intervals", { count: quest.intervals[0], min: quest.intervals[1] })}</span>
          )}
        </div>
        <details style={{ marginTop: 10 }}>
          <summary style={{ cursor: "pointer", color: "var(--color-accent-700)", fontSize: 14 }}>
            {t("quests.whatBehind")}
          </summary>
          <div style={{ marginTop: 6, fontSize: 14, color: "var(--color-neutral-800)" }}>
            {questText(t, quest.workout_key, quest.params, quest.workout)}
          </div>
          <TrainerTipp questType={quest.quest_type} />
        </details>
      </div>
      {done ? (
        <span className="sq-quest-doneflag" style={{ whiteSpace: "nowrap" }}>
          ✓ {t("quests.doneBadge")}
        </span>
      ) : (
        <Link className="btn btn-primary" to="/rides" style={{ whiteSpace: "nowrap" }}>
          {t("quests.uploadRide")}
        </Link>
      )}
    </div>
  );
}

// Trainer-Tipp je Trainingsart (Stamina-Vergleich): wie es sich anfühlen soll,
// der typische Fehler, warum es wirkt. Reiner Text je quest_type, keine Zahl
// wird behauptet (§3). Ohne Text für den Typ zeigt die Karte nichts.
function TrainerTipp({ questType }: { questType: string }) {
  const t = useT();
  const key = `quests.tips.${questType}`;
  const text = t(key);
  if (text === key) return null;
  return (
    <div className="sq-quest-tip">
      <b>💡 {t("quests.tips.label")}</b> {text}
    </div>
  );
}

// Quest-Tausch (Stamina-Vergleich): kürzer, leichter oder länger bei gleicher
// Intensität. Härter im Sinne von intensiver gibt es bewusst nicht — ob heute
// hart gefahren wird, entscheiden die Gates (§3.4). Varianten beziehen sich immer
// auf den Vorschlag; „Zurück zum Vorschlag" stellt ihn wieder her.
function QuestTausch({
  swap,
  onSwap,
}: {
  swap: { kind: SwapKind | null; options: SwapKind[] };
  onSwap: (kind: SwapKind | "reset") => Promise<void>;
}) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  async function run(kind: SwapKind | "reset") {
    setBusy(true);
    setErr(null);
    try {
      await onSwap(kind);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="sq-quest-swap">
      <span className="sq-quest-swap-label">{t("quests.swap.label")}</span>
      {swap.options.map((k) => (
        <button
          key={k}
          type="button"
          className={`btn ${swap.kind === k ? "btn-primary" : "btn-secondary"}`}
          disabled={busy || swap.kind === k}
          onClick={() => void run(k)}
        >
          {t(`quests.swap.${k}`)}
        </button>
      ))}
      {swap.kind && (
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void run("reset")}>
          ↩ {t("quests.swap.reset")}
        </button>
      )}
      <div className="sq-quest-swap-hint">{t("quests.swap.hint")}</div>
      {err && <p className="error">{err}</p>}
    </div>
  );
}

// Gate 1 (§9): Bei zu niedriger Frische gibt die Engine eine Erholungs-Quest aus.
// Die Karte ist bewusst neutral gefaerbt und belohnt das Ausruhen, statt es als
// Ausfall zu rahmen — Ruhetage sind Teil des Spiels, kein Streak-Bruch.
function RuheGebot({ quest, mana }: { quest: DailyQuest; mana: number | null }) {
  const t = useT();
  return (
    <div className="sq-quest-hero ruhe">
      <div style={{ maxWidth: 640 }}>
        <span className="sq-quest-kicker ruhe">{t("quests.restKicker")}</span>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 24, marginTop: 10 }}>
          🛌️ {questText(t, quest.title_key, quest.params, quest.title)}
        </div>
        <div style={{ marginTop: 6, color: "var(--color-neutral-800)" }}>
          {mana !== null && (
            <>
              {t("quests.manaLow", { pct: Math.round(mana * 100) })}{" "}
            </>
          )}
          {questText(t, quest.narrative_key, quest.params, quest.narrative)}
        </div>
        <div className="sq-quest-meta">
          <span>🔒 {t("quests.bossLocked")}</span>
          {quest.duration_min !== null && (
            <span>⏱️ {t("quests.minutes", { min: quest.duration_min })}</span>
          )}
          <span>{t("quests.lightOnly")}</span>
        </div>
        <div style={{ marginTop: 8, color: "var(--color-neutral-700)", fontSize: 14 }}>
          {questText(t, quest.workout_key, quest.params, quest.workout)}
        </div>
        <TrainerTipp questType={quest.quest_type} />
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <Link className="btn btn-primary" to="/rides">
          {t("quests.uploadRest")}
        </Link>
        <span style={{ textAlign: "center", fontSize: 13, color: "var(--color-neutral-500)" }}>
          {t("quests.orPause")}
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
  const t = useT();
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
          {fertig ? `✓ ${t("quests.week.done")}` : `${done} / ${target}`}
        </span>
      </div>
      <div style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: 6 }}>{text}</div>
      <div className="sq-bar-track" style={{ height: 9, marginTop: 12 }}>
        <div className="sq-bar-fill" style={{ width: `${prozent}%`, background: farbe }} />
      </div>
    </div>
  );
}
