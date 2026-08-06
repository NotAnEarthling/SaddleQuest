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
import { localeTag, useI18n, useT, type TFunc } from "../i18n";
import { campaignField, chapterField, campaignGoalLabel } from "../labels";
import type { ActiveCampaign, CampaignsOverview } from "../types";

function focusLabel(t: TFunc, focus: string): string {
  return t(`campaignPage.focus.${focus}`);
}

// Ziel-Zahlen ehrlich anzeigen (§3): `current` wird NICHT aufgerundet — sonst
// läse sich ein Zwischenstand von 1,7 Grundlagen-Stunden als „2 / 2", also
// erfüllt, obwohl der Balken nicht voll ist und kein Haken steht. Darum
// abschneiden statt runden und Nachkommastelle nur zeigen, wenn nötig
// (Ausfahrten bleiben ganzzahlig „1 / 2", Stunden werden zu „1,7 / 2").
function goalNum(value: number, lang: string, floor: boolean): string {
  const v = floor ? Math.floor(value * 10) / 10 : value;
  const digits = Number.isInteger(v) ? 0 : 1;
  return new Intl.NumberFormat(localeTag(lang), {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(v);
}

// Backend-Ziel-Label des zeitbasierten Ziels: nur die Grundlagen-Stunden sind
// eine Dauer, die anderen Ziele (Ausfahrten, Bossfights, …) sind Zähler.
const TIME_GOAL_LABEL = "Grundlagen-Stunden";

// Dezimalstunden → „hh:mm" (z. B. 1,7 → „01:42", 2,4 → „02:24"). Auf die nächste
// Minute gerundet: Das Backend liefert die Stunden schon auf 0,1 h quantisiert,
// und ein Abschneiden würde an Fließkomma-Kanten (2,4·60 = 143,999…) eine Minute
// verschlucken. Nie negativ (defensiv gegen Datenausreißer).
function hoursToHM(hours: number): string {
  const totalMinutes = Math.max(0, Math.round(hours * 60));
  const h = Math.floor(totalMinutes / 60);
  const m = totalMinutes % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

const KIND_ICON: Record<string, string> = {
  build: "🌱",
  specific: "⚔️",
  recovery: "🏕️",
  finale: "👑",
};

export default function Kampagne() {
  const { refresh } = useDash();
  const t = useT();
  const { lang } = useI18n();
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
      const title = campaignField(t, active.campaign_id, "title", active.title);
      if (!window.confirm(t("campaignPage.confirmSwitch", { title }))) return;
    }
    void run(() => api.startCampaign(id));
  }

  function abandon() {
    if (!window.confirm(t("campaignPage.confirmAbandon"))) return;
    void run(() => api.abandonCampaign());
  }

  if (fehler) return <p className="error">{fehler}</p>;
  if (!ov) return <p>{t("campaignPage.loading")}</p>;

  return (
    <>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>
          {t("campaignPage.title")}
        </div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
          {t("campaignPage.subtitle")}
        </div>
      </div>

      {ov.active ? (
        <AktiveKampagne active={ov.active} busy={busy} onAbandon={abandon} />
      ) : (
        <p className="reason">{t("campaignPage.none")}</p>
      )}

      <div>
        <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
          {ov.active ? t("campaignPage.otherCampaigns") : t("campaignPage.chooseCampaign")}
        </div>
        <div className="sq-quest-grid">
          {ov.catalog.map((c) => {
            const aktiv = ov.active?.campaign_id === c.id;
            const empfohlen = ov.suggested_id === c.id;
            return (
              <div key={c.id} className={`sq-camp-card${aktiv ? " on" : ""}`}>
                <div className="sq-camp-card-head">
                  <span className="sq-camp-card-title">
                    {campaignField(t, c.id, "title", c.title)}
                  </span>
                  {empfohlen && !aktiv && (
                    <span className="sq-camp-badge">{t("campaignPage.suggested")}</span>
                  )}
                </div>
                <div className="sq-camp-card-sub">
                  {t("campaignPage.catalogSub", {
                    focus: focusLabel(t, c.focus),
                    count: c.chapter_count,
                    reward: campaignField(t, c.id, "reward", c.title_reward),
                  })}
                </div>
                <p style={{ color: "var(--color-neutral-700)", fontSize: 14, margin: "8px 0 12px" }}>
                  {campaignField(t, c.id, "narrative", c.narrative)}
                </p>
                <button
                  type="button"
                  className={`btn ${aktiv ? "btn-ghost" : "btn-primary"}`}
                  disabled={busy || aktiv}
                  onClick={() => start(c.id)}
                >
                  {aktiv
                    ? t("campaignPage.running")
                    : ov.active
                      ? t("campaignPage.switch")
                      : t("campaignPage.start")}
                </button>
              </div>
            );
          })}
        </div>
      </div>

      {ov.chronik.length > 0 && (
        <div>
          <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
            {t("campaignPage.chronikTitle")}{" "}
            <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
              {t("campaignPage.chronikSub")}
            </span>
          </div>
          <div className="sq-camp-chronik">
            {ov.chronik.map((r, i) => (
              <div key={`${r.campaign_id}-${i}`} className="sq-camp-chronik-row">
                <span>👑 {campaignField(t, r.campaign_id, "title", r.title)}</span>
                <span style={{ color: "var(--color-neutral-600)", fontSize: 13 }}>
                  {new Date(r.completed_at).toLocaleDateString(localeTag(lang))}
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
  const t = useT();
  const { lang } = useI18n();
  const cid = active.campaign_id;
  return (
    <div className="sq-quest-hero">
      <div style={{ width: "100%" }}>
        <span className="sq-quest-kicker">{t("campaignPage.kicker")}</span>
        <div
          style={{
            fontFamily: "var(--font-heading)",
            fontSize: 24,
            color: "var(--color-accent-800)",
            marginTop: 10,
          }}
        >
          {campaignField(t, cid, "title", active.title)}
        </div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 2, fontSize: 14 }}>
          {campaignField(t, cid, "subtitle", active.subtitle)} ·{" "}
          {t("campaignPage.goalReward", {
            reward: campaignField(t, cid, "reward", active.title_reward),
          })}
        </div>

        {/* Kartenpfad mit Etappen */}
        <div className="sq-camp-path">
          {active.chapters.map((ch, i) => {
            const state = i < active.chapter_index ? "done" : i === active.chapter_index ? "now" : "todo";
            return (
              <div key={i} className={`sq-camp-etappe ${state}`}>
                <div className="sq-camp-etappe-dot">{KIND_ICON[ch.kind] ?? "•"}</div>
                <div className="sq-camp-etappe-label">
                  {chapterField(t, cid, i, "title", ch.title)}
                </div>
              </div>
            );
          })}
        </div>

        {/* Aktuelles Kapitel */}
        <div className="sq-camp-current">
          <div style={{ fontWeight: 700 }}>
            {t("quests.chapterLabel", {
              index: active.chapter_index + 1,
              count: active.chapter_count,
            })}
            : {chapterField(t, cid, active.chapter_index, "title", active.chapter_title)}
          </div>
          <p style={{ color: "var(--color-neutral-800)", fontSize: 14, margin: "6px 0" }}>
            {chapterField(t, cid, active.chapter_index, "narrative", active.chapter_narrative)}
          </p>

          {active.goals.length > 0 ? (
            <div className="sq-camp-goals">
              {active.goals.map((g) => {
                const pct = g.target > 0 ? Math.min(100, (g.current / g.target) * 100) : 100;
                return (
                  <div key={g.label} className="sq-camp-goal">
                    <div className="sq-camp-goal-head">
                      <span>{g.done ? "✓ " : ""}{campaignGoalLabel(t, g.label)}</span>
                      <span style={{ color: "var(--color-neutral-600)" }}>
                        {g.label === TIME_GOAL_LABEL
                          ? `${hoursToHM(g.current)} / ${hoursToHM(g.target)}`
                          : `${goalNum(g.current, lang, true)} / ${goalNum(g.target, lang, false)}`}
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
            <p className="reason">{t("campaignPage.recoveryHint")}</p>
          )}

          <details style={{ marginTop: 10 }}>
            <summary style={{ cursor: "pointer", color: "var(--color-accent-700)", fontSize: 14 }}>
              {t("quests.whatBehind")}
            </summary>
            <div style={{ marginTop: 6, fontSize: 14, color: "var(--color-neutral-800)" }}>
              {chapterField(t, cid, active.chapter_index, "workout", active.chapter_workout)}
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
          {t("campaignPage.abandon")}
        </button>
      </div>
    </div>
  );
}
